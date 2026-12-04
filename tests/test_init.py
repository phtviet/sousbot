import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import git
from sousbot.cli import main


def invoke(monkeypatch, root, *args):
    monkeypatch.chdir(root)
    with pytest.raises(SystemExit) as exc:
        main(list(args))
    return exc.value.code


def test_init_outside_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert invoke(monkeypatch, tmp_path, "init") == 1
    assert "not a git repository" in capsys.readouterr().out


def test_init_preserves_and_is_idempotent(repo, monkeypatch):
    (repo / "AGENTS.md").write_text("# Existing instructions\n")
    (repo / ".gitignore").write_text("cache/\n")
    settings = repo / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"permissions": {"deny": ["Read(private/**)"],
        "allow": ["Read(public/**)"]}, "other": True}))
    assert invoke(monkeypatch, repo, "init") == 0
    assert (repo / "AGENTS.md").read_text().startswith("# Existing instructions\n")
    assert "stop-files:" in (repo / "AGENTS.md").read_text()
    assert "stop-commands:" in (repo / "AGENTS.md").read_text()
    assert (repo / ".gitignore").read_text() == "cache/\n.sousbot/\n"
    data = json.loads(settings.read_text())
    assert data["other"] is True
    assert "Read(private/**)" in data["permissions"]["deny"]
    assert "Read(public/**)" in data["permissions"]["allow"]
    assert all(f"Bash({tool} *)" in data["permissions"]["allow"] for tool in ("git", "gh", "sousbot"))
    assert any(".env" in rule for rule in data["permissions"]["deny"])
    assert any(".ssh" in rule for rule in data["permissions"]["deny"])
    assert all(any(word in rule for rule in data["permissions"]["deny"])
               for word in ("main", "master", "--force", "-f"))
    assert git(repo, "config", "core.hooksPath") == ".githooks"
    files = [repo / name for name in ("AGENTS.md", ".gitignore", ".claude/settings.json", ".githooks/pre-push")]
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("second run asked"))
    assert invoke(monkeypatch, repo, "init") == 0
    assert before == [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]


@pytest.mark.parametrize("kind", ["agents", "settings", "hook"])
def test_conflicts_print_difference_without_overwrite(repo, monkeypatch, capsys, kind):
    name, content = {"agents": ("AGENTS.md", "## sousbot\nstop-files:\n- private/**\n"),
        "settings": (".claude/settings.json", '{"permissions": "custom"}\n'),
        "hook": (".githooks/pre-push", "#!/bin/sh\nexit 0\n")}[kind]
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert invoke(monkeypatch, repo, "init") == 1
    assert path.read_text() == content
    output = capsys.readouterr().out
    assert "---" in output and "+++" in output and name in output.replace("\\", "/")


@pytest.mark.parametrize("kind", ["config", "hook", "githooks"])
@pytest.mark.parametrize("answer", ["no", "yes"])
def test_existing_hooks_require_consent(repo, monkeypatch, kind, answer):
    if kind == "config":
        git(repo, "config", "core.hooksPath", "custom-hooks")
    elif kind == "githooks":
        (repo / ".githooks").mkdir()
        (repo / ".githooks/pre-commit").write_text("#!/bin/sh\nexit 0\n")
    else:
        (repo / ".git/hooks/pre-commit").write_text("#!/bin/sh\nexit 0\n")
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or answer)
    assert invoke(monkeypatch, repo, "init") == 0
    assert asked and "core.hooksPath" in asked[0]
    if answer == "yes":
        assert git(repo, "config", "core.hooksPath") == ".githooks"
    else:
        assert not (repo / ".githooks/pre-push").exists()


@pytest.mark.parametrize("broken", ["missing", "altered", "disabled", "not-executable"])
def test_start_refuses_inactive_hook(project, monkeypatch, broken):
    from sousbot.taskcmd import start_task
    hook = project / ".githooks/pre-push"
    if broken == "not-executable" and os.name == "nt":
        pytest.skip("Windows Git does not use Unix execute bits")
    if broken == "missing":
        hook.unlink()
    elif broken == "altered":
        hook.write_text("#!/bin/sh\nexit 0\n")
    elif broken == "disabled":
        git(project, "config", "core.hooksPath", "other")
    else:
        hook.chmod(0o644)
    outcome = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                         spawn=lambda _: pytest.fail("must refuse before spawning"))
    assert outcome.code == 1 and "pre-push hook is not active" in outcome.message


def test_hook_blocks_protected_refs(repo, monkeypatch):
    assert invoke(monkeypatch, repo, "init") == 0
    # Run the installed script with Git's shell on Windows too.
    shell = "sh"
    if os.name == "nt":
        shell = str(Path(shutil.which("git")).parent.parent / "bin/sh.exe")
    for branch, code in (("main", 1), ("master", 1), ("task/example", 0)):
        result = subprocess.run([shell, str(repo / ".githooks/pre-push")],
            input=f"refs/heads/x abc refs/heads/{branch} def\n", text=True, capture_output=True)
        assert result.returncode == code


def test_packaged_hook_matches_repository_guard():
    from sousbot.init import PRE_PUSH
    assert PRE_PUSH == (Path(__file__).resolve().parents[1] / ".githooks/pre-push").read_text()


def test_invalid_json_is_preserved(repo, monkeypatch, capsys):
    path = repo / ".claude/settings.json"
    path.parent.mkdir()
    path.write_text("{broken JSON\n")
    assert invoke(monkeypatch, repo, "init") == 1
    assert path.read_text() == "{broken JSON\n"
    assert "---" in capsys.readouterr().out


def test_init_from_subdirectory(repo, monkeypatch):
    subdir = repo / "src"
    subdir.mkdir()
    assert invoke(monkeypatch, subdir, "init") == 0
    assert (repo / "AGENTS.md").exists()
    assert not (subdir / "AGENTS.md").exists()


def test_existing_heading_without_newline_is_not_duplicated(repo, monkeypatch, capsys):
    path = repo / "AGENTS.md"
    path.write_text("# App\n\n## sousbot")
    assert invoke(monkeypatch, repo, "init") == 1
    assert path.read_text() == "# App\n\n## sousbot"
    assert "---" in capsys.readouterr().out
