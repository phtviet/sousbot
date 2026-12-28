import argparse
import io
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from sousbot import cli, github, gitops
from sousbot.cli import cmd_task_decide
from test_engine import OWNER_FIX, stopped_owner_task


@pytest.mark.parametrize("no_continue", [True, False])
def test_owner_fix_cli_starts_at_fix(project, fake_gh, monkeypatch, tmp_path, capsys, no_continue):
    engine = stopped_owner_task(project, fake_gh)
    path = tmp_path / "decision.json"
    path.write_text(json.dumps(OWNER_FIX))
    spawned = []

    def spawn(ctx):
        spawned.append(ctx.store.task_state("a")["step"])
        return 123

    monkeypatch.setattr("sousbot.taskcmd.spawn_runner", spawn)
    monkeypatch.chdir(project)
    assert cmd_task_decide(argparse.Namespace(id="a", file=path, no_continue=no_continue)) == 0
    assert "a: running, next step fix" in capsys.readouterr().out
    assert spawned == ([] if no_continue else ["fix"])
    assert engine.state()["fix_round"] == 1


@pytest.mark.parametrize("case", [
    "budget", "stop_file", "fix_rounds", "secret", "invalid_handoff", "other_brake",
    "build", "review", "planner_stop", "merged", "closed", "missing_changes", "empty_changes",
    "missing_title", "missing_body", "blank_title", "blank_body", "bad_changes", "bad_item",
    "accept", "retry", "stop", "owner", "unknown", "dirty", "missing_worktree", "diverged",
])
def test_owner_fix_cli_refuses_without_writes(project, fake_gh, monkeypatch, tmp_path, capsys, case):
    from conftest import git
    engine = stopped_owner_task(project, fake_gh)
    decision = dict(OWNER_FIX)
    expected = case
    if case in {"budget", "stop_file", "fix_rounds", "secret", "invalid_handoff", "other_brake"}:
        engine.update(brake=case)
    elif case in {"build", "review", "planner_stop"}:
        engine.update(step="build" if case == "planner_stop" else case,
                      reason="stopped by the planner")
        expected = "build" if case == "planner_stop" else case
    elif case in {"merged", "closed"}:
        data = fake_gh.state()
        data["pulls"][0].update(state="closed", merged_at="2026-12-01T00:00:00Z" if case == "merged" else None)
        fake_gh.set(data)
    elif case.endswith("changes"):
        decision.pop("changes")
        if case != "missing_changes":
            decision["changes"] = [] if case == "empty_changes" else "invalid"
        expected = "changes"
    elif case in {"missing_title", "missing_body", "blank_title", "blank_body", "bad_item"}:
        change = dict(OWNER_FIX["changes"][0])
        if case == "bad_item":
            decision["changes"] = [None]
        else:
            field = case.split("_")[1]
            change[field] = " " if case.startswith("blank") else None
            decision["changes"] = [change]
        expected = "title and body"
    elif case in {"accept", "retry", "stop", "owner", "unknown"}:
        decision["decision"] = case
        expected = "fix"
    elif case == "dirty":
        (engine.worktree / "untracked.txt").write_text("uncommitted")
    elif case == "missing_worktree":
        git(project, "worktree", "remove", str(engine.worktree))
        expected = "missing"
    else:
        owner = tmp_path / "owner"
        git(project, "worktree", "add", "-q", "--detach", str(owner), engine.state()["branch"])
        (owner / "owner.txt").write_text("remote")
        gitops.commit_all(owner, "remote work")
        git(owner, "push", "-q", "origin", f"HEAD:{engine.state()['branch']}")
        (engine.worktree / "local.txt").write_text("local")
        gitops.commit_all(engine.worktree, "local work")
    engine.store.append_log({"type": "stop", "task": "a", "reason": "ready for your review",
                             "notify": True, "at": "2026-12-01T00:00:00Z"})
    before = {p.relative_to(engine.store.path): p.read_bytes()
              for p in engine.store.path.rglob("*") if p.is_file()}
    head = gitops.head_sha(engine.worktree) if engine.worktree.exists() else None
    path = tmp_path / "decision.json"
    path.write_text(json.dumps(decision))
    monkeypatch.chdir(project)
    assert cmd_task_decide(argparse.Namespace(id="a", file=path, no_continue=True)) == 1
    assert expected in capsys.readouterr().out
    after = {p.relative_to(engine.store.path): p.read_bytes()
             for p in engine.store.path.rglob("*") if p.is_file()}
    assert after == before
    if head:
        assert gitops.head_sha(engine.worktree) == head

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_closeout_prints_pr_comment_with_cp1252_streams(tmp_path, monkeypatch):
    tasks_file = tmp_path / "0001-tasks.json"
    tasks_file.write_text(json.dumps({
        "brief": "brief.md", "worker_run_budget": 8,
        "tasks": [{"id": "a", "goal": "Build", "done_when": "Tests pass",
                   "files": ["app.py"], "depends_on": [], "level": "go",
                   "test_command": "pytest"}],
    }), encoding="utf-8")
    (tmp_path / "brief.md").write_text(
        "### Real-use check\nThe owner uses the report.\n", encoding="utf-8",
    )
    log = tmp_path / ".sousbot/runs/brief-0001/run-log.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text("", encoding="utf-8")
    comment = "Codex summary: \u2705 No findings."

    def api_list(endpoint, **kwargs):
        if endpoint.endswith("/pulls?state=all"):
            return [{"number": 1, "merged_at": "today",
                     "head": {"ref": "task/0001-a", "repo": {"full_name": "acme/app"}},
                     "base": {"ref": "main"}, "body": "Task delivery"}]
        if endpoint.endswith("/issues/1/comments"):
            return [{"body": comment}]
        return []

    monkeypatch.setattr(cli, "find_repo_root", lambda start: tmp_path)
    monkeypatch.setattr(github, "repo_slug", lambda root: "acme/app")
    monkeypatch.setattr(github, "api_list", api_list)
    with (io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as stdout,
          io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as stderr):
        monkeypatch.setattr(sys, "stdout", stdout)
        monkeypatch.setattr(sys, "stderr", stderr)
        with pytest.raises(SystemExit) as exc:
            cli.main(["closeout", str(tasks_file), "--version", "1.0.0"])
        assert exc.value.code == 0
        stdout.flush()
        assert comment in stdout.buffer.getvalue().decode("utf-8")
        assert stdout.encoding == stderr.encoding == "utf-8"


def test_argument_error_uses_utf8_on_cp1252_stderr(monkeypatch):
    with (io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as stdout,
          io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as stderr):
        monkeypatch.setattr(sys, "stdout", stdout)
        monkeypatch.setattr(sys, "stderr", stderr)
        with pytest.raises(SystemExit) as exc:
            cli.main(["\u2705"])
        assert exc.value.code == 2
        stderr.flush()
        assert "\u2705" in stderr.buffer.getvalue().decode("utf-8")


def test_main_accepts_streams_without_reconfigure(monkeypatch):
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 0
    assert "usage: sousbot" in stdout.getvalue()


def test_version() -> None:
    expected = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]

    result = subprocess.run(
        ["sousbot", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout == f"sousbot {expected}\n"
    assert result.stderr == ""


def test_status_parser_and_help(capsys):
    """Status CLI wiring, version 1."""
    args = cli.build_parser().parse_args(["status", "--json"])
    assert args.json and args.func is cli.cmd_status
    with pytest.raises(SystemExit) as result:
        cli.main(["status", "--help"])
    assert result.value.code == 0
    assert "--json" in capsys.readouterr().out
