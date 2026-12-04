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
    assert set(commands) == {f"sousbot hook {name}" for name in
                             ("protected-push", "secrets", "stop-commands")}
    assert all(entry["matcher"] == "Bash" for entry in entries)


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
                  f'cd "{ordinary}" && git push origin main').returncode == 0
    for rule in ("protected-push", "secrets", "stop-commands"):
        assert invoke(ordinary, rule, "git push origin main").returncode == 0


def test_scan_failure_blocks_without_leaking_details(hook_repo):
    result = invoke(hook_repo, "secrets", "git --git-dir=missing commit -m change")
    assert result.returncode == 2
    assert "sousbot secrets: cannot check tool request" in result.stderr


def test_non_bash_tool_is_ignored(hook_repo):
    assert invoke(hook_repo, "protected-push", "git push origin main",
                  tool_name="Read").returncode == 0
