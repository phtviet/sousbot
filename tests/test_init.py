import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import git
from sousbot.cli import main


# Contract lists are independent of init's constants, so extra rules fail too.
TOOLS = ("Bash", "PowerShell")
DEFAULT_STOP_FILES = [
    "AGENTS.md", "VISION.md", ".claude/settings.json", ".githooks/**",
    "docs/briefs/**", "docs/decisions/**", "CONTEXT.md",
]


@pytest.mark.parametrize("path", ["src/sousbot/init.py", "README.md"])
def test_powershell_rules_no_longer_marked_unconfirmed(path):
    root = Path(__file__).resolve().parents[1]
    assert "unconfirmed" not in (root / path).read_text(encoding="utf-8").lower()


BARE_ALLOW = (
    "git status", "git diff", "git log", "git show", "git fetch", "git worktree list",
    "gh pr view", "gh pr list", "gh pr checks", "gh pr diff", "gh pr create",
    "gh pr comment", "gh run view", "gh run list",
    "gh issue view", "gh issue list", "gh issue comment", "gh issue create", "gh issue edit",
    "gh issue close",
)
MAIN_SYNC_ALLOW = (
    "git switch main", "git merge --ff-only origin/main", "git pull --ff-only",
)
EXPECTED_ALLOW = {
    f"{tool}({command})" for tool in TOOLS for command in (
        "sousbot *", "git rev-parse *", "git branch --show-current", "git switch -c *",
        "git checkout -b *", "git add *", "git commit *",
        "git push origin task/*", "git push origin plan/*", "git push origin closeout/*",
        "git push -u origin task/*", "git push -u origin plan/*", "git push -u origin closeout/*",
        "git worktree add *", *MAIN_SYNC_ALLOW, *BARE_ALLOW,
        *(f"{command} *" for command in BARE_ALLOW),
    )
}
EXPECTED_DENY = {
    "Read(.env)", "Read(.env.*)", "Read(**/.env)", "Read(**/.env.*)",
    "Read(~/.ssh/**)", "Read(**/.ssh/**)",
}
for tool in TOOLS:
    EXPECTED_DENY.update(
        f"{tool}(gh repo delete{end})" for end in ("", " *")
    )
    for push in ("git push", "git * push"):
        EXPECTED_DENY.update(
            f"{tool}({push}{target}{end})"
            for branch in ("main", "master")
            for target in (f" * {branch}", f" *:{branch}", f" *refs/heads/{branch}")
            for end in ("", " *")
        )
        EXPECTED_DENY.update(
            f"{tool}({push}*{flag}{end})"
            for flag in (" --force", " -f") for end in ("", " *")
        )
        EXPECTED_DENY.update(
            f"{tool}({push}*{suffix})" for suffix in (
                " +*", " --delete*", " -d *", " :task/*", " :plan/*",
                " :closeout/*", " :refs/heads/*", " :**",
            )
        )


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("command", MAIN_SYNC_ALLOW)
def test_main_sync_allow_rules_are_bare_only(tool, command):
    from sousbot.init import ALLOW

    assert f"{tool}({command})" in ALLOW
    assert f"{tool}({command} *)" not in ALLOW


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("end", ("", " *"))
def test_repo_delete_rules_are_denied(tool, end):
    from sousbot.init import DENY

    assert f"{tool}(gh repo delete{end})" in DENY


def test_no_permission_rule_ends_in_colon_star():
    from sousbot.init import ALLOW, DENY

    # Ignore the tool wrapper's closing parenthesis when checking the suffix.
    assert [rule for rule in [*ALLOW, *DENY] if rule[:-1].endswith(":*")] == []


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("command,allowed,denied", [
    ("git push origin :task/x", False, True),
    ("git push -u origin :plan/x", False, True),
    ("git push origin :closeout/x", False, True),
    ("git push origin :refs/heads/x", False, True),
    ("git push origin task/x", True, False),
    ("git push -u origin plan/x", True, False),
    ("git push origin closeout/x", True, False),
    ("git push origin feature/x", False, False),
    ("git push origin HEAD:task/x", False, False),
])
def test_stand_in_push_allow_and_deny_rules(tool, command, allowed, denied):
    import fnmatch
    from sousbot.init import ALLOW, DENY

    # Stand-in only; Claude Code's matcher is checked separately in R8.
    def matches(rules):
        return any(fnmatch.fnmatchcase(command, rule[len(tool) + 1:-1])
                   for rule in rules if rule.startswith(f"{tool}("))

    assert matches(ALLOW) == allowed
    assert matches(DENY) == denied


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("push", ["git push", "git -C ../app push"])
def test_stand_in_double_star_colon_rule(tool, push):
    import fnmatch
    from sousbot.init import ALLOW, DENY

    # fnmatch treats :** as a literal colon and wildcards. The R8 recheck on #62
    # confirmed that Claude Code reads it the same way, in both tools.
    command = f"{push} origin :feature/x"
    candidates = [rule[len(tool) + 1:-1] for rule in DENY
                  if rule.startswith(f"{tool}(") and rule.endswith(" :**)")]
    assert any(fnmatch.fnmatchcase(command, pattern) for pattern in candidates)
    assert not any(fnmatch.fnmatchcase(command, rule[len(tool) + 1:-1])
                   for rule in ALLOW if rule.startswith(f"{tool}("))


def test_init_empty_repo_writes_exact_contract_rules(repo, monkeypatch):
    from sousbot.init import ALLOW, DENY

    assert invoke(monkeypatch, repo, "init") == 0
    settings = repo / ".claude/settings.json"
    permissions = json.loads(settings.read_text())["permissions"]
    for key, required, constant in (
        ("allow", EXPECTED_ALLOW, ALLOW), ("deny", EXPECTED_DENY, DENY),
    ):
        assert set(permissions[key]) == required
        assert len(permissions[key]) == len(required)
        assert permissions[key] == constant
    before = settings.read_bytes(), settings.stat().st_mtime_ns
    assert invoke(monkeypatch, repo, "init") == 0
    assert (settings.read_bytes(), settings.stat().st_mtime_ns) == before


def test_repository_settings_equal_init_plus_local_cli_rules():
    from sousbot.init import ALLOW, DENY

    settings = Path(__file__).resolve().parents[1] / ".claude/settings.json"
    assert json.loads(settings.read_text())["permissions"] == {
        "allow": [*ALLOW, "Bash(uv run sousbot *)", "PowerShell(uv run sousbot *)"],
        "deny": DENY,
    }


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
        "allow": ["Read(public/**)", "Bash(git *)", "Bash(gh *)"]}, "other": True}))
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
    assert set(data["permissions"]["allow"]) == EXPECTED_ALLOW | {
        "Read(public/**)", "Bash(git *)", "Bash(gh *)",
    }
    assert set(data["permissions"]["deny"]) == EXPECTED_DENY | {"Read(private/**)"}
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


@pytest.mark.parametrize("kind", ["settings", "hook"])
def test_conflicts_print_difference_without_overwrite(repo, monkeypatch, capsys, kind):
    name, content = {"settings": (".claude/settings.json", '{"permissions": "custom"}\n'),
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


@pytest.mark.parametrize("on_origin", ["missing", "altered"])
def test_start_refuses_when_origin_main_lacks_hook(tmp_path, repo, monkeypatch, capsys, on_origin):
    # Codex's case: init ran in the main checkout, but its files never reached origin/main.
    from sousbot.init import PRE_PUSH, hook_active
    from sousbot.taskcmd import start_task
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    hook = repo / ".githooks/pre-push"
    if on_origin == "altered":
        hook.parent.mkdir()
        hook.write_bytes(b"#!/bin/sh\nexit 0\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "another hook")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "main")
    if on_origin == "altered":
        hook.write_bytes(PRE_PUSH.encode())  # fixed here, not committed
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert invoke(monkeypatch, repo, "init") == 0
    out = capsys.readouterr().out
    assert "commit the files sousbot init created" in out and "merge them to main" in out
    assert hook_active(repo)
    outcome = start_task(repo, repo / "docs/briefs/0001-tasks.json", "a",
                         spawn=lambda _: pytest.fail("must refuse before spawning"))
    assert outcome.code == 1 and outcome.message.startswith("refused: origin/main")
    assert "merge them to main" in outcome.message
    assert not (repo / ".sousbot").exists()
    assert git(repo, "worktree", "list").count("\n") == 0


@pytest.mark.parametrize("where", ["setup", "push"])
def test_runner_stops_when_worktree_hook_is_not_active(project, fake_codex, fake_gh, where):
    from sousbot.taskcmd import load_context, make_engine, start_task
    tasks = project / "docs/briefs/0001-tasks.json"
    assert start_task(project, tasks, "a", spawn=lambda _: 1).code == 0
    ctx = load_context(project, tasks, "a")
    if where == "setup":
        # origin/main loses the hook after task start checked it; the main checkout keeps it.
        git(project, "rm", "-q", ".githooks/pre-push")
        git(project, "commit", "-q", "-m", "drop guard")
        git(project, "push", "-q", "origin", "main")
        git(project, "checkout", "HEAD~1", "--", ".githooks/pre-push")
    else:
        # A resumed run skips setup; the worktree's hook was changed meanwhile.
        git(project, "worktree", "add", "-q", "-b", ctx.branch, str(ctx.worktree), "origin/main")
        (ctx.worktree / ".githooks/pre-push").write_bytes(b"#!/bin/sh\nexit 0\n")
        ctx.store.update_task("a", step="push")
    state = make_engine(ctx).run()
    assert state["status"] == "stopped" and state["step"] == where
    assert "pre-push hook is not active in the task worktree" in state["reason"]
    assert fake_codex.calls() == []
    assert git(project, "ls-remote", "origin", f"refs/heads/{ctx.branch}") == ""
    assert fake_gh.state()["pulls"] == []


def git_shell(git_executable):
    candidates = [parent / "bin/sh.exe" for parent in Path(git_executable).parents]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    pytest.fail("Git's sh.exe was not found; tried: " + ", ".join(map(str, candidates)))


@pytest.mark.parametrize("git_folder", ["cmd", "bin", "mingw64/bin"])
def test_git_shell_finds_shell_from_git_layouts(tmp_path, git_folder):
    installation = tmp_path / "Git"
    shell = installation / "bin/sh.exe"
    shell.parent.mkdir(parents=True)
    shell.touch()
    executable = installation / git_folder / "git.exe"
    assert git_shell(executable) == str(shell)


def test_git_shell_reports_paths_when_missing(tmp_path):
    executable = tmp_path / "Git/mingw64/bin/git.exe"
    with pytest.raises(pytest.fail.Exception) as exc:
        git_shell(executable)
    assert "Git's sh.exe was not found; tried:" in str(exc.value)
    for parent in executable.parents:
        assert str(parent / "bin/sh.exe") in str(exc.value)


def test_hook_blocks_protected_refs(repo, monkeypatch):
    assert invoke(monkeypatch, repo, "init") == 0
    # Run the installed script with Git's shell on Windows too.
    shell = "sh"
    if os.name == "nt":
        executable = shutil.which("git")
        assert executable is not None, "git.exe was not found on PATH"
        shell = git_shell(executable)
    for branch, code in (("main", 1), ("master", 1), ("task/example", 0)):
        result = subprocess.run([shell, str(repo / ".githooks/pre-push")],
            input=f"refs/heads/x abc refs/heads/{branch} def\n", text=True, capture_output=True)
        assert result.returncode == code


def test_packaged_hook_matches_repository_guard():
    from sousbot.init import PRE_PUSH
    assert PRE_PUSH == (Path(__file__).resolve().parents[1] / ".githooks/pre-push").read_text()


BLOCKED = [
    "git push origin main", "git push origin master", "git push -u origin main",
    "git push origin main --tags", "git push origin HEAD:main", "git push origin HEAD:master --tags",
    "git push origin refs/heads/main", "git push origin HEAD:refs/heads/master",
    "git push origin --delete main", "git push origin :main",
    "git push --force", "git push --force origin task/0001-t02-api",
    "git push origin task/0001-t02-api --force", "git push -f",
    "git push -f origin task/0001-t02-api", "git push origin task/0001-t02-api -f",
    "git push origin +task/0001-t02-api", "git push origin +HEAD:task/0001-t02-api",
    "git -C ../app push origin main", "git -C ../app push origin HEAD:refs/heads/master",
    "git -c core.sshCommand=ssh push --force origin task/0001-t02-api",
    "git -C ../app push -f", "git -C ../app push origin +task/0001-t02-api",
    "git push origin --delete x", "git push -u origin -d x", "git push origin :x",
    "git -C ../app push origin --delete x", "git -C ../app push -u origin -d x",
    "git -C ../app push origin :x",
]
ALLOWED = [
    "git push origin task/0001-t03-domain", "git push origin task/0001-t05-fetch-prices",
    "git push --force-with-lease origin task/0001-t02-api",
    "git push -u origin task/0001-t12-init-setup", "git push origin HEAD:task/0001-t03-domain",
    "git push origin task/maintenance", "git push origin feature/main",
    "git push origin main:task/0001-t02-api", "git push origin refs/heads/main:task/0001-t02-api",
    "git push --force-with-lease=task/0001-t02-api origin task/0001-t02-api",
    "git -C ../app push --force-with-lease origin task/0001-t05-fetch-prices",
    "git status", "git commit -m 'fix -f flag on main'",
    "git push origin HEAD:task/x", "git push -u origin task/x",
]


@pytest.mark.parametrize("tool", TOOLS)
def test_stand_in_push_deny_rules_match_whole_targets_and_flags(tool):
    import fnmatch
    from sousbot.init import DENY
    # Stand-in only: fnmatch is not Claude Code's real matcher.
    # The real-matcher check is manual (brief 0002, R8).
    # Rules must not use ? or [ ], which fnmatch treats specially and Claude Code does not.
    patterns = [rule[len(tool) + 1:-1] for rule in DENY if rule.startswith(f"{tool}(")]
    assert patterns and not any(char in rule for rule in patterns for char in "?[]")
    def blocked(command):
        return any(fnmatch.fnmatchcase(command, pattern) for pattern in patterns)
    assert [c for c in BLOCKED if not blocked(c)] == []
    assert [c for c in ALLOWED if blocked(c)] == []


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
    assert invoke(monkeypatch, repo, "init") == 0
    assert path.read_text() == "# App\n\n## sousbot"
    output = capsys.readouterr().out
    assert "note:" in output
    assert all(name in output for name in DEFAULT_STOP_FILES)


def test_init_writes_default_stop_files_and_empty_commands(repo, monkeypatch):
    from sousbot.stoplist import read_config

    assert invoke(monkeypatch, repo, "init") == 0
    agents = repo / "AGENTS.md"
    expected = ("## sousbot\n\nstop-files:\n"
                + "".join(f"- `{name}`\n" for name in DEFAULT_STOP_FILES)
                + "\nstop-commands:\n")
    assert agents.read_text() == expected
    config = read_config(repo)
    assert config.present
    assert config.stop_files == DEFAULT_STOP_FILES
    assert config.stop_commands == []
    before = agents.read_bytes(), agents.stat().st_mtime_ns
    assert invoke(monkeypatch, repo, "init") == 0
    assert (agents.read_bytes(), agents.stat().st_mtime_ns) == before


@pytest.mark.parametrize("included", [[], DEFAULT_STOP_FILES[:3], DEFAULT_STOP_FILES])
def test_existing_section_reports_only_missing_defaults(repo, monkeypatch, capsys, included):
    agents = repo / "AGENTS.md"
    content = ("# App\n\n## sousbot\n\nmap-issue: 7\n\nstop-files:\n"
               + "".join(f"- `{name}`\n" for name in [*included, "custom/**"])
               + "\nstop-commands:\n- `custom write`\n\n## Other\nKeep this.\n")
    agents.write_text(content)
    before = agents.read_bytes(), agents.stat().st_mtime_ns
    assert invoke(monkeypatch, repo, "init") == 0
    assert (agents.read_bytes(), agents.stat().st_mtime_ns) == before
    output = capsys.readouterr().out
    notes = [line for line in output.splitlines() if line.startswith("note:")]
    missing = [name for name in DEFAULT_STOP_FILES if name not in included]
    assert notes == (["note: AGENTS.md: existing sousbot section lacks default stop-files: "
                      + ", ".join(missing) + "; kept existing section"] if missing else [])
    assert "---" not in output


@pytest.mark.parametrize("failure", ["settings", "hook"])
def test_missing_defaults_do_not_hide_other_init_failures(repo, monkeypatch, capsys, failure):
    agents = repo / "AGENTS.md"
    agents.write_text("## sousbot\nstop-files:\n\nstop-commands:\n")
    path = repo / {"settings": ".claude/settings.json", "hook": ".githooks/pre-push"}[failure]
    path.parent.mkdir(parents=True)
    path.write_text("custom content\n")
    assert invoke(monkeypatch, repo, "init") == 1
    output = capsys.readouterr().out
    assert "note:" in output and "---" in output
    assert path.read_text() == "custom content\n"
