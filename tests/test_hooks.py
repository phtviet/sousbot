"""R20 guards inspect tool requests without executing the requested command."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import git


@pytest.fixture
def hook_repo(tmp_path):
    root = tmp_path / "app"
    root.mkdir()
    git(root, "init", "-q")
    (root / "AGENTS.md").write_text(
        "## sousbot\nstop-commands:\n- `gh release create`\n- `deploy *`\n",
        encoding="utf-8",
    )
    return root


def invoke(root, rule, command, **payload):
    return subprocess.run(
        [sys.executable, "-m", "sousbot", "hook", rule],
        input=json.dumps({"cwd": str(root), "tool_name": "Bash",
                          "tool_input": {"command": command}, **payload}),
        text=True, capture_output=True,
    )


@pytest.mark.parametrize("rule,command,name", [
    ("protected-push", "git push origin main", "protected-push"),
    ("protected-push", "git push origin HEAD:refs/heads/master", "protected-push"),
    ("stop-commands", "gh release create v1", "gh release create"),
    ("stop-commands", "deploy live", "deploy *"),
    ("secrets", "git commit -m change", "AWS access key id"),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_guards_are_scoped_and_name_rule(hook_repo, rule, command, name, enabled):
    token = "AKIA" + "A" * 16
    (hook_repo / "key.txt").write_text(token + "\n", encoding="utf-8")
    git(hook_repo, "add", "key.txt")
    if not enabled:
        (hook_repo / "AGENTS.md").write_text("# Ordinary repo\n", encoding="utf-8")
    result = invoke(hook_repo, rule, command)
    assert result.returncode == (2 if enabled else 0), result.stderr
    if enabled:
        assert name in result.stderr
    else:
        assert result.stderr == ""
    assert token not in result.stdout + result.stderr


@pytest.mark.parametrize("command", [
    "git push origin task/example", "git push origin main-backup",
    "git push origin main:task/example", "echo 'git push origin main'",
    "git status", "git push --delete origin task/example",
])
def test_allowed_push_requests(hook_repo, command):
    assert invoke(hook_repo, "protected-push", command).returncode == 0


@pytest.mark.parametrize("command", [
    "git -c core.quotepath=false push origin +HEAD:main",
    "git status && git push origin master", "git push --all origin",
    "git push --mirror origin", "git push origin :master",
])
def test_push_variants(hook_repo, command):
    result = invoke(hook_repo, "protected-push", command)
    assert result.returncode == 2, result.stderr


def test_cwd_subdirectory_and_git_directory(hook_repo):
    sub = hook_repo / "sub"
    sub.mkdir()
    assert invoke(sub, "protected-push", "git push origin main").returncode == 2
    assert invoke(hook_repo.parent, "protected-push",
                  f'git -C "{hook_repo}" push origin main').returncode == 2


def test_stop_command_boundaries_and_chaining(hook_repo):
    assert invoke(hook_repo, "stop-commands", "gh release create-extra").returncode == 0
    assert invoke(hook_repo, "stop-commands", "echo 'gh release create'").returncode == 0
    assert invoke(hook_repo, "stop-commands", "echo ready; gh release create v2").returncode == 2


def test_only_staged_secrets_block_commits(hook_repo):
    path = hook_repo / "key.txt"
    path.write_text("safe\n", encoding="utf-8")
    git(hook_repo, "add", "key.txt")
    path.write_text("AKIA" + "B" * 16 + "\n", encoding="utf-8")
    assert invoke(hook_repo, "secrets", "git commit -m safe").returncode == 0
    git(hook_repo, "add", "key.txt")
    path.write_text("safe again\n", encoding="utf-8")
    assert invoke(hook_repo, "secrets", "git commit -m unsafe").returncode == 2
    assert invoke(hook_repo, "secrets", "git status").returncode == 0


def test_plugin_registers_three_pretool_guards():
    manifest = Path(__file__).resolve().parents[1] / "hooks" / "hooks.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    commands = [hook["command"] for entry in entries for hook in entry["hooks"]]
    assert len(commands) == 3
    assert set(commands) == {f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" sousbot hook {name}' for name in
                             ("protected-push", "secrets", "stop-commands")}
    assert all(entry["matcher"] == "Bash|PowerShell" for entry in entries)


def test_default_push_uses_branch_and_remote_configuration(hook_repo):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/main")
    assert invoke(hook_repo, "protected-push", "git push").returncode == 2
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    assert invoke(hook_repo, "protected-push", "git push").returncode == 0
    git(hook_repo, "config", "remote.origin.push", "HEAD:master")
    assert invoke(hook_repo, "protected-push", "git push origin").returncode == 2


def test_head_refspec_resolves_current_branch(hook_repo):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/main")
    assert invoke(hook_repo, "protected-push", "git push origin HEAD").returncode == 2
    assert invoke(hook_repo, "protected-push", "git push origin HEAD:task/work").returncode == 0
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    assert invoke(hook_repo, "protected-push", "git push origin HEAD").returncode == 0


@pytest.mark.parametrize("command", [
    "git push --repo=origin HEAD:main", "git push origin :",
    "git push origin 'refs/heads/*:refs/heads/*'",
])
def test_additional_push_destinations(hook_repo, command):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    assert invoke(hook_repo, "protected-push", command).returncode == 2


def test_tag_only_push_is_allowed(hook_repo):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/main")
    assert invoke(hook_repo, "protected-push", "git push origin --tags").returncode == 0


def test_changed_directory_controls_scoping(hook_repo, tmp_path):
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    git(ordinary, "init", "-q")
    assert invoke(ordinary, "protected-push",
                  f'cd "{hook_repo}" && git push origin main').returncode == 2
    assert invoke(hook_repo, "protected-push",
                  f'cd "{ordinary}" && git push origin main').returncode == 2
    for rule, command in (("protected-push", "git push origin main"),
                          ("secrets", "git commit -m change"),
                          ("stop-commands", "gh release create v1")):
        assert invoke(ordinary, rule, command).returncode == 0


def test_scan_failure_blocks_without_leaking_details(hook_repo):
    result = invoke(hook_repo, "secrets", "git --git-dir=missing commit -m change")
    assert result.returncode == 2
    assert "sousbot secrets: cannot check tool request" in result.stderr


def test_non_shell_tool_is_ignored(hook_repo):
    assert invoke(hook_repo, "protected-push", "git push origin main",
                  tool_name="Read").returncode == 0


@pytest.mark.parametrize("prefix", [
    "env", "command", "command -p", "exec", "nohup", "time", "time -p", "builtin",
    "NAME=value", "env -i -u NAME --unset=OTHER -- NAME=value",
    "time -p env -i NAME=value command -p exec nohup builtin",
])
@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push origin main"),
    ("stop-commands", "gh release create v1"),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_execution_wrappers(hook_repo, prefix, rule, command, enabled):
    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    result = invoke(hook_repo, rule, f"{prefix} {command}")
    assert result.returncode == (2 if enabled else 0), result.stderr
    if enabled:
        assert f"sousbot {rule}:" in result.stderr


@pytest.mark.parametrize("prefix", [
    "sh -c", "bash -c", "zsh -c", "dash -c", "pwsh -Command",
    "powershell -COMMAND", "eval",
])
@pytest.mark.parametrize("enabled", [True, False])
def test_nested_commands(hook_repo, prefix, enabled):
    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    result = invoke(hook_repo, "protected-push", f"{prefix} 'git push origin main'")
    assert result.returncode == (2 if enabled else 0), result.stderr


def test_env_directory_applies_only_to_wrapped_command(hook_repo, tmp_path):
    assert invoke(tmp_path, "protected-push",
                  f'env -C "{hook_repo}" git push origin main').returncode == 2
    assert invoke(hook_repo, "protected-push",
                  f'env -C "{tmp_path}" git status; git push origin main').returncode == 2


@pytest.mark.parametrize("rule,command", [
    ("stop-commands", "(cd C:/); gh release create v1"),
    ("protected-push", "(cd /); git push origin main"),
    ("protected-push", "((cd /)); git push origin main"),
])
def test_subshell_directory_is_restored(hook_repo, rule, command):
    result = invoke(hook_repo, rule, command)
    assert result.returncode == 2, result.stderr
    assert f"sousbot {rule}:" in result.stderr


@pytest.mark.parametrize("staging", [
    "add key.txt", "stage key.txt", "rm key.txt", "mv key.txt other.txt",
    "apply --cached patch", "apply --index patch", "update-index key.txt",
    "restore --staged key.txt", "reset", "checkout key.txt", "read-tree HEAD",
    "commit -m earlier",
])
def test_index_changes_before_commit_are_blocked(hook_repo, staging):
    (hook_repo / "key.txt").write_text("AKIA" + "A" * 16 + "\n", encoding="utf-8")
    assert git(hook_repo, "diff", "--cached") == ""
    result = invoke(hook_repo, "secrets", f"git {staging} && git commit -m change")
    assert result.returncode == 2, result.stderr
    assert "sousbot secrets:" in result.stderr
    assert "staging command and the commit as separate requests" in result.stderr


@pytest.mark.parametrize("commit", [
    "-am change", "--all -m change", "-i -m change key.txt",
    "--include -m change key.txt", "-o -m change key.txt",
    "--only -m change key.txt", "-m change key.txt",
])
def test_commit_including_unstaged_tracked_secret(hook_repo, commit):
    path = hook_repo / "key.txt"
    path.write_text("safe\n", encoding="utf-8")
    git(hook_repo, "add", "key.txt")
    # Seed HEAD only in this disposable test repository.
    git(hook_repo, "-c", "user.name=Test", "-c", "user.email=test@example.com",
        "commit", "-qm", "initial")
    path.write_text("AKIA" + "B" * 16 + "\n", encoding="utf-8")
    assert invoke(hook_repo, "secrets", "git commit -m clean").returncode == 0
    result = invoke(hook_repo, "secrets", f"git commit {commit}")
    assert result.returncode == 2, result.stderr
    assert "sousbot secrets:" in result.stderr
    assert "AWS access key id" in result.stderr


@pytest.mark.parametrize("rule", ["protected-push", "secrets", "stop-commands"])
@pytest.mark.parametrize("scope", ["outside", "ordinary", "sousbot"])
def test_parse_errors_respect_initial_scope(hook_repo, tmp_path, rule, scope):
    # pytest's temp directory can itself be inside the sousbot worktree.
    root = hook_repo if scope != "outside" else Path(hook_repo.anchor)
    if scope == "ordinary":
        (root / "AGENTS.md").unlink()
    result = invoke(root, rule, r"echo $'it\'s fine'")
    assert result.returncode == (2 if scope == "sousbot" else 0), result.stderr
    assert result.stderr == (f"sousbot {rule}: cannot parse command\n"
                             if scope == "sousbot" else "")


@pytest.mark.parametrize("enabled", [True, False])
def test_unexpected_errors_respect_initial_scope(hook_repo, monkeypatch, enabled, capsys):
    import io
    from sousbot import hooks

    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(hook_repo)})))

    def fail(*args):
        raise RuntimeError("private command or diff")

    monkeypatch.setattr(hooks, "check_request", fail)
    assert hooks.run_hook("secrets") == (2 if enabled else 0)
    assert capsys.readouterr().err == ("sousbot secrets: cannot check tool request\n"
                                     if enabled else "")


@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push origin main"),
    ("protected-push", "& git push origin main"),
    ("stop-commands", "gh release create v1"),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_powershell_tool(hook_repo, rule, command, enabled):
    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    result = invoke(hook_repo, rule, command, tool_name="PowerShell")
    assert result.returncode == (2 if enabled else 0), result.stderr
    if enabled:
        assert f"sousbot {rule}:" in result.stderr


@pytest.mark.parametrize("command,code", [
    ("git push origin task/0001-t03-domain", 0),
    ("git push -u origin task/0001-t05-fetch-prices", 0),
    ("git push --force-with-lease origin task/0001-t05-fetch-prices", 0),
    ("git push origin main-fix", 0),
    ("git push origin feature/main", 0),
    ("git push origin main", 2),
    ("git push origin master", 2),
    ("git push origin HEAD:main", 2),
    ("git push origin +main", 2),
    ("git push origin task/0001-t03-domain:main", 2),
])
def test_pr23_push_regressions(hook_repo, command, code):
    result = invoke(hook_repo, "protected-push", command)
    assert result.returncode == code, result.stderr


@pytest.mark.parametrize("rule,command,code", [
    ("protected-push", "if true; then git push origin main; fi", 2),
    ("stop-commands", "for t in a; do gh release create v1; done", 2),
    ("protected-push", ">log.txt git push origin main", 2),
    ("protected-push", "2>err git push origin main", 2),
    ("protected-push", ">>log git push origin main", 2),
    ("protected-push", "<in git push origin main", 2),
    ("protected-push", "&>out git push origin main", 2),
    ("protected-push", "> log.txt git push origin main", 2),
    ("protected-push", "git push origin main > log.txt 2>&1", 2),
    ("protected-push", "git push origin task/0001-t03-domain > log.txt 2>&1", 0),
    ("protected-push", "git > log.txt push origin main", 2),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_control_flow_and_redirections(hook_repo, rule, command, code, enabled):
    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    result = invoke(hook_repo, rule, command)
    assert result.returncode == (code if enabled else 0), result.stderr
    if enabled and code == 2:
        assert f"sousbot {rule}:" in result.stderr


@pytest.mark.parametrize("template", [
    "cd /; echo '('; cd '{repo}'; echo ')'; git push origin main",
    "cd /; eval 'cd \"{repo}\"'; git push origin main",
])
def test_named_directory_scopes_entire_request(hook_repo, template):
    result = invoke(Path(hook_repo.anchor), "protected-push",
                    template.format(repo=hook_repo))
    assert result.returncode == 2, result.stderr
    assert "sousbot protected-push:" in result.stderr


def test_quoted_operators_remain_arguments():
    from sousbot.hooks import shell_commands

    assert shell_commands("echo '(' ')' ';' '>' '&'; git status") == [
        ["echo", "(", ")", ";", ">", "&"], ["git", "status"]]


@pytest.mark.parametrize("prefix", [
    "cd", "pushd", "chdir", "Set-Location", "sl", "Push-Location", "git -C",
])
@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push"),
    ("secrets", "git commit -m change"),
    ("stop-commands", "gh release create v1"),
])
def test_all_named_repos_supply_scope_and_git_state(hook_repo, tmp_path, prefix, rule, command):
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    git(ordinary, "init", "-q")
    git(ordinary, "symbolic-ref", "HEAD", "refs/heads/task/work")
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/main")
    (hook_repo / "key.txt").write_text("AKIA" + "A" * 16 + "\n", encoding="utf-8")
    git(hook_repo, "add", "key.txt")
    result = invoke(ordinary, rule,
                    f'{command}; {prefix} "{hook_repo}"; cd missing; '
                    f'cd "{Path(hook_repo.anchor).as_posix()}"')
    assert result.returncode == 2, result.stderr
    assert f"sousbot {rule}:" in result.stderr


@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push"), ("secrets", "git commit -m change"),
])
def test_ordinary_repo_git_state_is_checked_when_request_is_in_scope(
        hook_repo, tmp_path, rule, command):
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    git(ordinary, "init", "-q")
    git(ordinary, "symbolic-ref", "HEAD", "refs/heads/main")
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    (ordinary / "key.txt").write_text("AKIA" + "A" * 16 + "\n", encoding="utf-8")
    git(ordinary, "add", "key.txt")
    result = invoke(hook_repo, rule, f'cd "{ordinary}"; {command}')
    assert result.returncode == 2, result.stderr


def test_intermediate_git_directory_supplies_scope(hook_repo):
    outside = Path(hook_repo.anchor)
    result = invoke(outside, "protected-push",
                    f'git -C "{hook_repo}" -C "{outside.as_posix()}" push origin main')
    assert result.returncode == 2, result.stderr


@pytest.mark.parametrize("tool,prefix", [
    ("Bash", "cd -P"), ("Bash", "cd -L"), ("Bash", "cd --"),
    ("Bash", "pushd -LP"), ("Bash", "chdir -e -@"),
    ("PowerShell", "Set-Location -Path"),
    ("PowerShell", "sl -LITERALPATH"),
    ("PowerShell", "Push-Location -Path:"),
    ("PowerShell", "cd -literalpath:"),
])
@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push"),
    ("secrets", "git commit -m change"),
    ("stop-commands", "gh release create v1"),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_directory_options_collect_repo_scope(hook_repo, tmp_path, tool, prefix,
                                            rule, command, enabled):
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    git(ordinary, "init", "-q")
    git(ordinary, "symbolic-ref", "HEAD", "refs/heads/task/work")
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/main")
    (hook_repo / "key.txt").write_text("AKIA" + "A" * 16 + "\n", encoding="utf-8")
    git(hook_repo, "add", "key.txt")
    if not enabled:
        (hook_repo / "AGENTS.md").unlink()
    separator = "" if prefix.endswith(":") else " "
    result = invoke(ordinary, rule, f'{prefix}{separator}"{hook_repo}"; {command}',
                    tool_name=tool)
    assert result.returncode == (2 if enabled else 0), result.stderr
    assert (f"sousbot {rule}:" in result.stderr) if enabled else result.stderr == ""


def test_powershell_tokenizing_keeps_backslashes():
    from sousbot.hooks import shell_commands

    command = r"Set-Location -Path C:\repo; cd C:\repo; git -C C:\repo push origin main"
    assert shell_commands(command, powershell=True) == [
        ["Set-Location", "-Path", r"C:\repo"], ["cd", r"C:\repo"],
        ["git", "-C", r"C:\repo", "push", "origin", "main"]]
    # Backtick is PowerShell's escape; a doubled quote inside quotes is a literal quote.
    assert shell_commands("echo 'it''s' \"say \"\"hi\"\"\" a`;b", powershell=True) == [
        ["echo", "it's", 'say "hi"', "a;b"]]
    # Bash requests keep POSIX escaping.
    assert shell_commands(r"cd C:\repo") == [["cd", "C:repo"]]


@pytest.mark.parametrize("template", [
    "Set-Location -Path {repo}; {command}",  # Codex's example on PR #24
    "cd {repo}; {command}",
    "sl {repo}; {command}",
    "pwsh -Command 'Set-Location {repo}; {command}'",
])
@pytest.mark.parametrize("rule,command", [
    ("protected-push", "git push origin main"),
    ("stop-commands", "gh release create v1"),
])
def test_powershell_unquoted_windows_paths(hook_repo, template, rule, command):
    # On Windows the path has backslashes; elsewhere this still checks the flow.
    if " " in str(hook_repo):
        pytest.skip("an unquoted path cannot contain spaces")
    result = invoke(Path(hook_repo.anchor), rule,
                    template.format(repo=hook_repo, command=command),
                    tool_name="PowerShell")
    assert result.returncode == 2, result.stderr
    assert f"sousbot {rule}:" in result.stderr


def test_powershell_unquoted_git_directory(hook_repo):
    if " " in str(hook_repo):
        pytest.skip("an unquoted path cannot contain spaces")
    result = invoke(Path(hook_repo.anchor), "protected-push",
                    f"git -C {hook_repo} push origin main", tool_name="PowerShell")
    assert result.returncode == 2, result.stderr


@pytest.mark.parametrize("change", [
    "git switch main",  # Codex's example on PR #24
    "git checkout main", "git checkout -b task/new", "git switch -c task/new",
    "git -C . switch main", "git branch -m main", "git branch -fM main",
    "git symbolic-ref HEAD refs/heads/main", "git rebase origin/main task/other",
    "git bisect start", "gh pr checkout 24",
])
def test_branch_change_before_head_push_is_refused(hook_repo, change):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    result = invoke(hook_repo, "protected-push", f"{change} && git push origin HEAD")
    assert result.returncode == 2, result.stderr
    assert "run them as separate requests" in result.stderr


@pytest.mark.parametrize("tool,push", [
    ("Bash", "git push origin HEAD"), ("Bash", "git push origin +HEAD"),
    ("Bash", "git push"), ("Bash", "git push origin"), ("Bash", "git push -u origin HEAD"),
    ("Bash", "bash -c 'git push'"), ("PowerShell", "git push origin HEAD"),
])
def test_branch_change_before_default_push_is_refused(hook_repo, tool, push):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    separator = "; " if tool == "PowerShell" else " && "
    result = invoke(hook_repo, "protected-push", f"git switch main{separator}{push}",
                    tool_name=tool)
    assert result.returncode == 2, result.stderr
    assert "run them as separate requests" in result.stderr


@pytest.mark.parametrize("command", [
    "git switch main && git push origin task/work",
    "git switch main && git push origin HEAD:task/work",
    "git switch main && git push origin --tags",
    "git push origin HEAD && git switch main",
    "git branch --list && git push origin HEAD",
    "git symbolic-ref HEAD && git push origin HEAD",
])
def test_branch_independent_pushes_are_allowed(hook_repo, command):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    result = invoke(hook_repo, "protected-push", command)
    assert result.returncode == 0, result.stderr


def test_branch_change_rule_is_scoped(hook_repo):
    git(hook_repo, "symbolic-ref", "HEAD", "refs/heads/task/work")
    (hook_repo / "AGENTS.md").unlink()
    result = invoke(hook_repo, "protected-push", "git switch main && git push origin HEAD")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("branch,code", [("main", 2), ("task/work", 0)])
@pytest.mark.parametrize("ref", ["HEAD", "+HEAD"])
@pytest.mark.parametrize("configured", [True, False])
def test_configured_and_explicit_head_pushes(hook_repo, branch, code, ref, configured):
    git(hook_repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
    command = (f"git -c remote.origin.push={ref} push origin" if configured
               else f"git push origin {ref}")
    result = invoke(hook_repo, "protected-push", command)
    assert result.returncode == code, result.stderr
    assert ("sousbot protected-push:" in result.stderr) if code == 2 else result.stderr == ""
