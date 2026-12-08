import json
import os
import subprocess
from shutil import which

import pytest

from sousbot.cli import main


@pytest.fixture
def environment(monkeypatch, tmp_path):
    from sousbot import setup
    calls = []
    replies = {
        ("gh", "auth", "status"): (0, ""),
        ("codex", "login", "status"): (0, "Logged in"),
        ("claude", "plugin", "list", "--json"): (0, json.dumps([{"id": "sousbot@phtviet", "enabled": True}])),
        ("claude", "--help"): (0, "--permission-mode <mode> (choices: auto, default)"),
        ("gh", "repo", "view", "--json", "nameWithOwner"): (0, '{"nameWithOwner":"owner/app"}'),
        ("gh", "api", "repos/owner/app/branches/main"): (0, '{"protected":true}'),
    }
    def run(argv, **kwargs):
        calls.append(argv)
        code, output = replies.get(tuple(argv), (0, ""))
        return subprocess.CompletedProcess(argv, code, output, "")
    monkeypatch.setattr(setup.shutil, "which", lambda tool, **kwargs: tool)
    monkeypatch.setattr(setup.subprocess, "run", run)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected install prompt"))
    monkeypatch.chdir(tmp_path)
    return setup, calls, replies


def execute(*args):
    with pytest.raises(SystemExit) as exc:
        main(["setup", *args])
    return exc.value.code


@pytest.fixture
def plugin_root(tmp_path):
    root = tmp_path / "plugin with spaces"
    manifest = root / ".claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"version":"0.0.40"}', encoding="utf-8")
    return root


@pytest.mark.parametrize("with_root", [False, True])
def test_missing_sousbot_reports_install_fix(environment, monkeypatch, capsys, plugin_root, with_root):
    setup, calls, _ = environment
    monkeypatch.setattr(setup.shutil, "which", lambda name, **kwargs: None if name == "sousbot" else name)
    args = ("--plugin-root", str(plugin_root)) if with_root else ()
    assert execute(*args) == 1
    target = f'"{plugin_root}"' if with_root else "git+https://github.com/phtviet/sousbot"
    assert f"sousbot: missing; fix: uv tool install {target}\n" in capsys.readouterr().out
    assert not any(call[0] == "sousbot" for call in calls)


@pytest.mark.parametrize("missing_login", [False, True])
def test_cli_plugin_mismatch_only_warns(environment, capsys, plugin_root, missing_login):
    _, _, replies = environment
    replies[("sousbot", "--version")] = (0, "sousbot 0.0.39\n")
    if missing_login:
        replies[("codex", "login", "status")] = (1, "")
    assert execute("--plugin-root", str(plugin_root)) == int(missing_login)
    output = capsys.readouterr().out
    assert "Warning: sousbot CLI version 0.0.39 differs from plugin version 0.0.40" in output
    assert f'uv tool install --force "{plugin_root}"' in output
    if not missing_login:
        assert "sousbot setup: OK (1 warning above)" in output


@pytest.mark.parametrize("installed", [False, True])
@pytest.mark.parametrize("mixed_case", [False, True] if os.name == "nt" else [False])
def test_uvx_path_checks_installed_cli(environment, monkeypatch, tmp_path, capsys,
                                       plugin_root, installed, mixed_case):
    setup, calls, replies = environment
    interpreter = tmp_path / "runtime"
    scripts = interpreter / "scripts"
    installed_dir = tmp_path / "installed tools"
    for directory in (interpreter, scripts, installed_dir):
        directory.mkdir(exist_ok=True)
        launcher = directory / ("sousbot.exe" if os.name == "nt" else "sousbot")
        launcher.write_text("offline launcher placeholder", encoding="utf-8")
        launcher.chmod(0o755)
    installed_executable = which("sousbot", path=str(installed_dir))
    assert installed_executable is not None
    monkeypatch.setattr(setup.sys, "executable", str(interpreter / "python.exe"))
    monkeypatch.setattr(setup.sysconfig, "get_path", lambda name: str(scripts))
    temporary_entries = [str(scripts), str(interpreter)]
    if mixed_case:
        temporary_entries = [entry.swapcase() for entry in temporary_entries]
    entries = temporary_entries + ([str(installed_dir)] if installed else [])
    monkeypatch.setenv("PATH", os.pathsep.join(entries))
    monkeypatch.setattr(setup.shutil, "which",
                        lambda name, **kwargs: which(name, **kwargs)
                        if name == "sousbot" or name == installed_executable else name)
    assert which("sousbot") is not None
    replies[(installed_executable, "--version")] = (0, "sousbot 0.0.39\n")

    assert execute("--plugin-root", str(plugin_root)) == (0 if installed else 1)
    output = capsys.readouterr().out
    if installed:
        assert "Warning: sousbot CLI version 0.0.39 differs from plugin version 0.0.40" in output
        assert f'fix: uv tool install --force "{plugin_root}"' in output
        assert [installed_executable, "--version"] in calls
        assert "sousbot setup: OK (1 warning above)" in output
    else:
        assert f'sousbot: missing; fix: uv tool install "{plugin_root}"\n' in output
        assert not any(call[-1] == "--version" for call in calls)


def test_matching_cli_plugin_versions(environment, capsys, plugin_root):
    _, calls, replies = environment
    replies[("sousbot", "--version")] = (0, "sousbot 0.0.40\n")
    assert execute("--plugin-root", str(plugin_root)) == 0
    assert ["sousbot", "--version"] in calls
    assert "Warning" not in capsys.readouterr().out


@pytest.mark.parametrize("reply", [(1, ""), (0, ""), (0, "not a version")])
def test_unreadable_cli_version_is_named(environment, capsys, plugin_root, reply):
    _, _, replies = environment
    replies[("sousbot", "--version")] = reply
    assert execute("--plugin-root", str(plugin_root)) == 0
    assert "Warning: could not read sousbot CLI version" in capsys.readouterr().out


@pytest.mark.parametrize("body", [None, "not JSON", "{}", "[]", '{"version":null}', '{"version":""}', '{"version":42}'])
def test_unreadable_plugin_version_is_named(environment, capsys, plugin_root, body):
    _, _, replies = environment
    replies[("sousbot", "--version")] = (0, "sousbot 0.0.40\n")
    manifest = plugin_root / ".claude-plugin/plugin.json"
    if body is None:
        manifest.unlink()
    else:
        manifest.write_text(body, encoding="utf-8")
    assert execute("--plugin-root", str(plugin_root)) == 0
    assert "Warning: could not read sousbot plugin version" in capsys.readouterr().out


def test_missing_codex_gives_stable_advice(environment, monkeypatch, capsys):
    setup, _, _ = environment
    monkeypatch.setattr(setup.shutil, "which", lambda name, **kwargs: None if name == "codex" else name)
    assert execute() == 1
    output = capsys.readouterr().out
    assert "codex: missing; fix: npm install -g @openai/codex" in output
    assert "Do not put the Codex desktop app's own codex.exe folder on PATH" in output
    assert "changes with every app update" in output


def test_all_present(environment, capsys):
    assert execute() == 0
    output = capsys.readouterr().out
    assert "sousbot: OK\n" in output
    assert "sousbot setup: OK" in output
    assert "GitHub protects main: yes" in output
    assert "--permission-mode auto" in output


@pytest.mark.parametrize("tool,fix", [("uv", "winget install --id astral-sh.uv -e" if os.name == "nt" else "pip install uv"),
    ("gh", "winget install --id GitHub.cli -e" if os.name == "nt" else "brew install gh"),
    ("codex", "npm install -g @openai/codex"),
    ("claude", "npm install -g @anthropic-ai/claude-code")])
def test_missing_tool(environment, monkeypatch, capsys, tool, fix):
    setup, calls, _ = environment
    monkeypatch.setattr(setup.shutil, "which", lambda name, **kwargs: None if name == tool else name)
    assert execute() == 1
    output = capsys.readouterr().out
    assert tool in output and fix in output
    assert not any(call[0] == tool for call in calls)


def test_reports_all_missing(environment, monkeypatch, capsys):
    setup, calls, _ = environment
    monkeypatch.setattr(setup.shutil, "which", lambda _, **kwargs: None)
    assert execute() == 1
    output = capsys.readouterr().out
    assert all(f"{tool}: missing" in output for tool in ("uv", "gh", "codex", "claude", "sousbot"))
    assert calls == []


@pytest.mark.parametrize("tool,fix", [("gh", "gh auth login"), ("codex", "codex login")])
def test_missing_login(environment, capsys, tool, fix):
    _, _, replies = environment
    replies[(tool, "auth", "status") if tool == "gh" else (tool, "login", "status")] = (1, "")
    assert execute() == 1
    assert fix in capsys.readouterr().out


@pytest.mark.parametrize("answer", ["no", "yes"])
def test_plugin_installs_only_after_consent(environment, monkeypatch, answer):
    _, calls, replies = environment
    key = ("claude", "plugin", "list", "--json")
    replies[key] = (0, "[]")
    asked = []
    def consent(prompt):
        asked.append(prompt)
        if answer == "yes":
            replies[key] = (0, '[{"id":"sousbot@phtviet","enabled":true}]')
        return answer
    monkeypatch.setattr("builtins.input", consent)
    assert execute() == (0 if answer == "yes" else 1)
    assert asked
    assert (["claude", "plugin", "marketplace", "add", "phtviet/sousbot"] in calls) == (answer == "yes")
    assert (["claude", "plugin", "install", "sousbot@phtviet"] in calls) == (answer == "yes")


def test_auto_mode_unavailable_only_warns(environment, capsys):
    _, _, replies = environment
    replies[("claude", "--help")] = (0, "--permission-mode choices: default")
    assert execute() == 0
    output = capsys.readouterr().out
    assert "Warning: Claude auto mode unavailable" in output and "claude update" in output
    assert "sousbot setup: OK (1 warning above)" in output


def test_warnings_do_not_hide_missing_login(environment, capsys):
    _, _, replies = environment
    replies[("claude", "--help")] = (0, "--permission-mode choices: default")
    replies[("gh", "api", "repos/owner/app/branches/main")] = (0, '{"protected":false}')
    replies[("codex", "login", "status")] = (1, "")
    assert execute() == 1
    output = capsys.readouterr().out
    assert "codex login" in output and "sousbot setup: OK" not in output


@pytest.mark.parametrize("body", ["not JSON", '{}', '[{"id":"sousbot@phtviet","enabled":false}]'])
def test_unusable_plugin_is_not_present(environment, monkeypatch, body):
    _, calls, replies = environment
    replies[("claude", "plugin", "list", "--json")] = (0, body)
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert execute() == 1
    assert not any("install" in call for call in calls)


def test_plugin_install_failure(environment, monkeypatch, capsys):
    _, calls, replies = environment
    replies[("claude", "plugin", "list", "--json")] = (0, '[]')
    replies[("claude", "plugin", "marketplace", "add", "phtviet/sousbot")] = (1, "cannot install")
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert execute() == 1
    assert "Plugin install failed:" in capsys.readouterr().out
    assert ["claude", "plugin", "install", "sousbot@phtviet"] not in calls


def test_commands_use_resolved_launcher(environment, monkeypatch):
    setup, calls, _ = environment
    monkeypatch.setattr(setup.shutil, "which", lambda _, **kwargs: "tools with spaces/codex.cmd")
    setup.command("codex", "login", "status")
    assert calls[-1] == ["tools with spaces/codex.cmd", "login", "status"]


@pytest.mark.parametrize("code,body,expected", [(0, '{"protected":false}', "no"),
    (1, "", "unknown"), (0, '{"protected":true}', "yes")])
def test_protection_report(environment, capsys, code, body, expected):
    _, _, replies = environment
    replies[("gh", "api", "repos/owner/app/branches/main")] = (code, body)
    assert execute() == 0
    output = capsys.readouterr().out
    assert f"GitHub protects main: {expected}" in output
    if expected == "no":
        assert "Warning: add an active GitHub ruleset" in output and "GitHub Pro" in output
    elif expected == "unknown":
        assert "Warning: could not check main protection" in output
    if expected == "yes":
        assert "Warning" not in output and "sousbot setup: OK\n" in output
    else:
        assert "sousbot setup: OK (1 warning above)" in output


def test_without_plugin_root_a_pip_or_venv_cli_counts(environment, monkeypatch, tmp_path, capsys):
    """Only the plugin's uvx command (--plugin-root) ignores the running interpreter's scripts."""
    setup, _, _ = environment
    interpreter = tmp_path / "venv"
    scripts = interpreter / "scripts"
    scripts.mkdir(parents=True)
    launcher = scripts / ("sousbot.exe" if os.name == "nt" else "sousbot")
    launcher.write_text("offline launcher placeholder", encoding="utf-8")
    launcher.chmod(0o755)
    monkeypatch.setattr(setup.sys, "executable", str(interpreter / "python.exe"))
    monkeypatch.setattr(setup.sysconfig, "get_path", lambda name: str(scripts))
    monkeypatch.setenv("PATH", str(scripts))
    monkeypatch.setattr(setup.shutil, "which",
                        lambda name, **kwargs: which(name, **kwargs) if name == "sousbot" else name)

    assert execute() == 0
    output = capsys.readouterr().out
    assert "sousbot: OK" in output and "sousbot: missing" not in output
