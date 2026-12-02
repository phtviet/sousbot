from datetime import timedelta

import pytest

from sousbot.engine import Engine, DecisionError, apply_decision
from sousbot.state import RunStore, iso, now
from sousbot.stoplist import SousbotConfig
from sousbot.tasks import Task, TaskList
from test_codex_review import marker, BOT


@pytest.fixture
def merge_engine(tmp_path, fake_gh):
    task = Task(id="a", goal="x", done_when="x", files=["x"], depends_on=[], level="go", test_command="x")
    tasks = TaskList(path=tmp_path / "0001-tasks.json", brief="x", tasks=[task], worker_run_budget=20)
    store = RunStore(tmp_path, "merge")
    store.replace_task("a", {"status": "running", "step": "pr_open", "level": "go", "fix_round": 2,
        "pr": {"number": 1, "url": "url"}, "pushed_sha": "head",
        "pushed_at": iso(now() - timedelta(seconds=601)), "last_recheck": {"verified": "yes"}})
    fake_gh.add_pr("task/0001-a", sha="head")
    data = fake_gh.state()
    data.update(ci={"state": "success", "statuses": [{"state": "success"}]}, checks={"check_runs": []})
    data["comments"]["1"] = []
    fake_gh.set(data)
    return Engine(tmp_path, tasks, task, store, SousbotConfig(), tmp_path / "worktree", None)


def test_no_review_merges_and_cleans_up(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    removed = []
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: removed.append(engine.worktree))
    state = merge_engine.run()
    assert state["status"] == "done"
    data = fake_gh.state()
    assert data["pulls"][0]["merged"]
    assert data["merge_payload"]["merge_method"] == "squash"
    assert data["merge_payload"]["sha"] == "head"
    assert "no Codex review" in data["merge_payload"]["commit_message"]
    assert "no Codex review" in data["comments"]["1"][0]["body"]
    assert data["deleted_branches"] == ["task/0001-a"]
    assert removed == [merge_engine.worktree]


@pytest.mark.parametrize("case,reason", [("stop", "ready for your review"), ("failed", "quota used up"), ("eyes", "30 minutes")])
def test_stops_never_merge(merge_engine, fake_gh, case, reason):
    data = fake_gh.state()
    if case == "stop":
        merge_engine.update(level="stop")
    elif case == "failed":
        data["comments"]["1"] = [marker(status="failed", reason="quota used up")]
    else:
        data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
        merge_engine.update(pushed_at=iso(now() - timedelta(seconds=1801)))
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "stopped" and reason in state["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")


@pytest.mark.parametrize("priority", ["P0", "P1"])
def test_findings_require_fix_and_share_round_limit(merge_engine, fake_gh, priority):
    data = fake_gh.state()
    data["comments"]["1"] = [marker(unresolved=True)]
    data["review_comments"] = [{"id": 42, "commit_id": "head", "user": {"login": BOT},
        "body": f"[{priority}] Fix this", "path": "x.py", "line": 2}]
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "needs_planner"
    assert state["needs"]["findings"][0]["priority"] == priority
    with pytest.raises(DecisionError, match="unresolved P0 or P1"):
        apply_decision(merge_engine.store, "a", {"decision": "accept"})
    state = apply_decision(merge_engine.store, "a", {"decision": "fix"})
    assert state["fix_round"] == 3 and state["step"] == "fix"
    merge_engine.update(status="needs_planner", needs={"kind": "triage", "step": "pr_open", "findings": []})
    assert apply_decision(merge_engine.store, "a", {"decision": "fix"})["status"] == "stopped"


@pytest.mark.parametrize("case", ["ci", "recheck", "head"])
def test_merge_gates(merge_engine, fake_gh, monkeypatch, case):
    from sousbot import merge
    data = fake_gh.state()
    if case == "ci":
        data["ci"]["state"] = "pending"
    elif case == "recheck":
        merge_engine.update(last_recheck={"verified": "no"})
    else:
        data["pulls"][0]["head"]["sha"] = "other"
    fake_gh.set(data)
    monkeypatch.setattr(merge, "POLL_SECONDS", 0)
    monkeypatch.setattr(merge, "sleep", lambda _: merge_engine.stop("test ended wait"))
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_completed_review_merges_without_no_review_note(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
    fake_gh.set(data)
    assert merge_engine.run()["status"] == "done"
    assert "no Codex review" not in fake_gh.state()["merge_payload"]["commit_message"]


def test_eyes_seen_is_remembered_when_reaction_disappears(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    data = fake_gh.state()
    data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
    fake_gh.set(data)
    def finish_wait(_):
        data = fake_gh.state()
        data["reactions"] = []
        fake_gh.set(data)
        merge_engine.update(pushed_at=iso(now() - timedelta(seconds=1801)))
    monkeypatch.setattr(merge, "sleep", finish_wait)
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert "30 minutes" in state["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")


@pytest.mark.parametrize("conclusion", [None, "failure", "cancelled"])
def test_check_runs_must_pass(merge_engine, fake_gh, monkeypatch, conclusion):
    from sousbot import merge
    data = fake_gh.state()
    data["checks"] = {"check_runs": [{"name": "tests", "status": "completed" if conclusion else "in_progress",
                                      "conclusion": conclusion}]}
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: merge_engine.stop("test ended wait"))
    assert merge_engine.run()["status"] == "stopped"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_merge_refusal_keeps_branch_and_worktree(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    removed = []
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: removed.append(True))
    data = fake_gh.state()
    data["merge_result"] = {"merged": False, "message": "Head branch was modified"}
    fake_gh.set(data)
    assert merge_engine.run()["status"] == "failed"
    assert not removed
    assert not fake_gh.state().get("deleted_branches")


def test_remove_worktree_uses_repo_root(merge_engine, monkeypatch):
    from sousbot import merge
    calls = []
    monkeypatch.setattr(merge.gitops, "git", lambda cwd, *args: calls.append((cwd, args)))
    merge_engine.worktree.mkdir()
    merge.remove_worktree(merge_engine)
    assert calls == [(merge_engine.repo_root, ("worktree", "remove", str(merge_engine.worktree)))]


def test_recent_push_waits_without_review(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    merge_engine.update(pushed_at=iso(now() - timedelta(seconds=60)))
    monkeypatch.setattr(merge, "sleep", lambda _: merge_engine.stop("test ended wait"))
    assert merge_engine.run()["reason"] == "test ended wait"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_review_failure_stops_even_when_ci_is_pending(merge_engine, fake_gh):
    data = fake_gh.state()
    data["ci"]["state"] = "pending"
    data["comments"]["1"] = [marker(status="failed", reason="quota used up")]
    fake_gh.set(data)
    assert merge_engine.run()["reason"] == "quota used up"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_findings_on_later_page_block_merge(merge_engine, fake_gh):
    data = fake_gh.state()
    data["comments"]["1"] = [{"body": "owner comment"}] * 100 + [marker(unresolved=True)]
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "needs_planner"
    assert state["needs"]["findings"][0]["priority"] == "P1"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_checks_alone_can_supply_ci(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": []}
    data["checks"] = {"check_runs": [{"status": "completed", "conclusion": "success"}]}
    fake_gh.set(data)
    assert merge_engine.run()["status"] == "done"


def test_missing_ci_does_not_merge(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": []}
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: merge_engine.stop("test ended wait"))
    assert merge_engine.run()["status"] == "stopped"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_merged_pr_resumes_cleanup(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    removed = []
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: removed.append(True))
    data = fake_gh.state()
    data["pulls"][0].update(merged=True, state="closed")
    fake_gh.set(data)
    assert merge_engine.run()["status"] == "done"
    assert removed == [True]
    assert fake_gh.state()["deleted_branches"] == ["task/0001-a"]


def test_push_resets_codex_wait_for_new_commit(merge_engine, monkeypatch):
    from types import SimpleNamespace
    from sousbot import gitops
    previous = iso(now() - timedelta(seconds=1801))
    merge_engine.update(pushed_at=previous, codex_started_sha="head")
    monkeypatch.setattr(merge_engine, "_abandoned_remote_lease", lambda branch, state: [])
    monkeypatch.setattr(gitops, "git", lambda cwd, *args, **kwargs: SimpleNamespace(
        stdout="task/0001-a", stderr="", returncode=0))
    monkeypatch.setattr(gitops, "head_sha", lambda cwd: "new-head")
    merge_engine.step_push(merge_engine.state())
    state = merge_engine.state()
    assert state["pushed_sha"] == "new-head"
    assert state["pushed_at"] != previous
    assert state["codex_started_sha"] is None
    assert state["step"] == "pr"
