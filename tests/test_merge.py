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
    tasks = TaskList(path=tmp_path / "tasks.json", brief="x", tasks=[task], worker_run_budget=20)
    store = RunStore(tmp_path, "merge")
    store.replace_task("a", {"status": "running", "step": "pr_open", "level": "go", "fix_round": 2,
        "pr": {"number": 1, "url": "url"}, "pushed_sha": "head",
        "pushed_at": iso(now() - timedelta(seconds=601)), "last_recheck": {"verified": "yes"}})
    fake_gh.add_pr("task/0001-a", sha="head")
    data = fake_gh.state()
    data.update(ci={"state": "success", "statuses": [{"state": "success"}]}, checks={"check_runs": []})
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
