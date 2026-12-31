import json
from datetime import timedelta

import pytest

from sousbot.engine import Engine, DecisionError, apply_decision
from sousbot.state import RunStore, iso, now
from test_codex_review import marker, BOT, inline_comment


def resumed_engine(engine):
    return Engine(engine.repo_root, engine.tasks, engine.task,
                  RunStore(engine.repo_root, engine.store.run_id), engine.config,
                  engine.worktree, engine.worker)


def comment_records(engine):
    return [r for r in engine.store.read_log() if r.get("type") == "codex_comment"
            and r.get("task") == engine.task_id]


@pytest.mark.parametrize("level", ["go", "stop"])
def test_codex_comments_logged_once_across_polls_and_resume(merge_engine, fake_gh, monkeypatch, level):
    from sousbot import merge

    merge_engine.update(level=level)
    data = fake_gh.state()
    data["comments"]["1"] = [marker(status="running")]
    data["review_comments"] = [inline_comment(101), inline_comment(102, sha="old"),
                               dict(inline_comment(103), user={"login": "reviewer"})]
    fake_gh.set(data)
    # Neither another record type nor another task may suppress this task's comment.
    merge_engine.store.append_log({"type": "other", "task": "a", "comment_id": 101})
    merge_engine.store.append_log({"type": "codex_comment", "task": "other", "comment_id": 102})
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    before = merge_engine.state()
    merge.step_merge(merge_engine, before)
    first = comment_records(merge_engine)
    assert [r["comment_id"] for r in first] == [101, 102]
    for record, sha in zip(first, ["head", "old"], strict=True):
        assert record == {
            "type": "codex_comment", "task": "a", "pr": 1,
            "comment_id": record["comment_id"], "commit_id": sha,
            "original_commit_id": "original", "priority": "P2",
            "title": "Detect Ruff configuration in the task worktree",
            "file": "src/sousbot/prompts.py", "line": 42,
            "url": f"https://github.com/example/app/pull/1#discussion_r{record['comment_id']}",
            "created_at": "2026-12-17T07:05:10Z", "at": record["at"],
        }
        assert record["at"].endswith("Z")
    merge.step_merge(merge_engine, merge_engine.state())
    resumed = resumed_engine(merge_engine)
    merge.step_merge(resumed, resumed.state())
    assert comment_records(resumed) == first
    assert set(resumed.state()) - set(before) == {"codex_started_sha"}
    # Each poll uses the existing inline-comment request exactly once.
    assert sum(call["path"].endswith("/pulls/1/comments") for call in fake_gh.calls()) == 3


def test_codex_comments_not_repeated_after_interrupted_log_write(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge

    data = fake_gh.state()
    data["comments"]["1"] = [marker(status="running")]
    data["review_comments"] = [inline_comment(101), inline_comment(102, sha="old")]
    fake_gh.set(data)
    before = merge_engine.store.state_path.read_bytes()
    append = merge_engine.store.append_log

    def interrupt_after_write(record):
        append(record)
        if record["type"] == "codex_comment":
            raise KeyboardInterrupt("interrupted after log write")

    monkeypatch.setattr(merge_engine.store, "append_log", interrupt_after_write)
    with pytest.raises(KeyboardInterrupt, match="after log write"):
        merge.step_merge(merge_engine, merge_engine.state())
    assert [r["comment_id"] for r in comment_records(merge_engine)] == [101]
    assert merge_engine.store.state_path.read_bytes() == before
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    resumed = resumed_engine(merge_engine)
    merge.step_merge(resumed, resumed.state())
    merge.step_merge(resumed, resumed.state())
    assert [r["comment_id"] for r in comment_records(resumed)] == [101, 102]


@pytest.mark.parametrize("priority,expected", [("P2", "done"), ("P3", "done"), ("P0", "needs_planner")])
def test_recording_codex_comments_preserves_merge_decision(merge_engine, fake_gh, monkeypatch, priority, expected):
    from sousbot import merge

    data = fake_gh.state()
    data["comments"]["1"] = [marker(unresolved=True)]
    # R14: this fixture represents findings originally made on the head.
    data["review_comments"] = [dict(inline_comment(priority=priority), original_commit_id="head")]
    fake_gh.set(data)
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: [])
    state = merge_engine.run()
    assert state["status"] == expected
    assert [r["priority"] for r in comment_records(merge_engine)] == [priority]
    assert bool(fake_gh.state()["pulls"][0].get("merged")) == (expected == "done")
    if expected == "needs_planner":
        assert state["needs"]["findings"][0]["priority"] == "P0"


@pytest.mark.parametrize("role,fix_round", [("builder", 0), ("reviewer", 1), ("fixer", 2)])
@pytest.mark.parametrize("legacy", [False, True])
def test_one_way_handoff_never_merges(merge_engine, fake_gh, role, fix_round, legacy):
    from sousbot.events import EventSummary
    from sousbot.handoff import build_handoff

    handoff = build_handoff(
        task="a", role=role, attempt=1, fix_round=fix_round,
        output={"status": "done", "summary": "Checked.", "door": "one-way",
                "blast_radius": "Task output."},
        events=EventSummary(), worker_exit="0", files_changed=[],
    )
    stem = merge_engine.save_handoff(handoff)
    if role == "reviewer":
        merge_engine.update(reviewed_handoff=stem)
    if legacy:
        merge_engine.update(level="go")  # State saved before one-way promotion existed.
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert state["reason"].startswith(
        f"one-way door (set by the {role}, fix round {fix_round}); "
        "the owner merges; ready for your review; url; CI: passed; Codex: "
    )
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


@pytest.mark.parametrize("stale_marker", [False, True])
def test_no_review_stops_without_cleanup(merge_engine, fake_gh, monkeypatch, stale_marker):
    # R4/R7: previously relied on a go task merging with no review.
    from sousbot import merge
    if stale_marker:
        data = fake_gh.state()
        data["comments"]["1"] = [marker("old")]
        fake_gh.set(data)
    removed = []
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: removed.append(engine.worktree))
    state = merge_engine.run()
    assert_review_stop(state, "no Codex review after a request")
    assert_no_merge(fake_gh)
    assert not removed
    assert not fake_gh.state().get("deleted_branches")
    assert not fake_gh.state().get("merge_payload")


def test_stale_marker_with_current_eyes_stops_after_wait(merge_engine, fake_gh, monkeypatch):
    # R4/R7: previously relied on a go task getting no request.
    from sousbot import merge

    current = merge.now()
    monkeypatch.setattr(merge, "now", lambda: current)
    data = fake_gh.state()
    data["comments"]["1"] = [marker("old")]
    data["reactions"] = [{"content": "eyes", "user": {"login": BOT}, "created_at": iso(now())}]
    fake_gh.set(data)
    waited = []

    def expire_wait(seconds):
        nonlocal current
        current += timedelta(seconds=1801)
        waited.append(seconds)
        merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=1801)))

    monkeypatch.setattr(merge, "sleep", expire_wait)
    state = merge_engine.run()
    assert waited == [merge.POLL_SECONDS, merge.POLL_SECONDS]
    assert state["status"] == "stopped"
    assert_review_stop(state, "no Codex review after a request")
    assert not fake_gh.state()["pulls"][0].get("merged")


@pytest.mark.parametrize("case,reason", [("stop", "ready for your review"), ("failed", "quota used up"), ("eyes", "30 minutes")])
def test_stops_never_merge(merge_engine, fake_gh, case, reason):
    # R4/R7: previously relied on a go task getting no request.
    data = fake_gh.state()
    if case == "stop":
        merge_engine.update(level="stop")
        data["comments"]["1"] = [marker()]
    elif case == "failed":
        data["comments"]["1"] = [marker(status="failed", reason="quota used up")]
    else:
        data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
        merge_engine.update(pushed_at=iso(now() - timedelta(seconds=1801)))
    fake_gh.set(data)
    if case != "stop":
        reason = "no Codex review after a request"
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
    with pytest.raises(DecisionError, match="give a reason"):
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


@pytest.mark.parametrize("kind", ["status", "check"])
def test_failed_ci_stops_immediately_and_names_check(merge_engine, fake_gh, monkeypatch, kind):
    from sousbot import merge

    data = fake_gh.state()
    if kind == "status":
        data["ci"] = {"state": "failure", "statuses": [
            {"context": "unit tests", "state": "failure"},
            {"context": "unit tests", "state": "pending"},
        ]}
    else:
        data["checks"] = {"check_runs": [
            {"name": "unit tests", "status": "completed", "conclusion": "failure"},
            {"name": "lint", "status": "in_progress", "conclusion": None},
        ]}
    fake_gh.set(data)
    # CI failure must stop even while Codex is inside its initial wait window.
    merge_engine.update(pushed_at=iso(now()))
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("failed CI must not wait"))
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert state["reason"] == "CI failed: unit tests (failure); ready for your review"
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


@pytest.mark.parametrize("age", [1800, 1801])
def test_pending_ci_past_deadline_stops(merge_engine, fake_gh, monkeypatch, age):
    from sousbot import merge

    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": [{"context": "tests", "state": "pending"}]}
    fake_gh.set(data)
    merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=age)))
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("expired CI must not wait"))
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert state["reason"] == "CI still pending 30 minutes after the latest push; ready for your review"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_pending_ci_wait_is_bounded(merge_engine, fake_gh):
    from sousbot import merge

    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": []}
    fake_gh.set(data)
    merge_engine.update(pushed_at=iso(merge.now()))
    state = merge_engine.run()  # The fixture advances time on each sleep.
    assert state["status"] == "stopped"
    assert "CI still pending 30 minutes" in state["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_pending_ci_can_finish_before_deadline(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge

    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": []}
    data["comments"]["1"] = [marker()]
    fake_gh.set(data)
    waited = []

    def finish_ci(seconds):
        waited.append(seconds)
        data = fake_gh.state()
        data["ci"] = {"state": "success", "statuses": [{"context": "tests", "state": "success"}]}
        fake_gh.set(data)

    monkeypatch.setattr(merge, "sleep", finish_ci)
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    assert merge_engine.run()["status"] == "done"
    assert waited == [merge.POLL_SECONDS]
    assert fake_gh.state()["pulls"][0]["merged"]


@pytest.mark.parametrize("recheck", [{"verified": "no"}, {}, None])
def test_unverified_recheck_stops_without_waiting(merge_engine, fake_gh, monkeypatch, recheck):
    from sousbot import merge

    merge_engine.update(last_recheck=recheck)
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("unverified recheck must not wait"))
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert state["reason"] == "last recheck is not verified yes; ready for your review"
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
    # R16: poll after eyes disappear before either deadline can expire.
    from sousbot import merge
    current = merge.now()
    monkeypatch.setattr(merge, "now", lambda: current)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    data = fake_gh.state()
    data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
    fake_gh.set(data)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["codex_started_sha"] == "head"
    data["reactions"] = []
    fake_gh.set(data)
    current += timedelta(seconds=1)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["status"] == "running"
    assert not request_records(merge_engine)
    assert_no_merge(fake_gh)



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
    # R4/R7: previously relied on a go task merging with no review.
    from sousbot import merge
    removed = []
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: removed.append(True))
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
    data["merge_result"] = {"merged": False, "message": "Head branch was modified"}
    fake_gh.set(data)
    assert merge_engine.run()["status"] == "failed"
    assert not removed
    assert not fake_gh.state().get("deleted_branches")


def test_remove_worktree_uses_the_sandbox_aware_removal(merge_engine, monkeypatch):
    from sousbot import merge
    calls = []

    def fake_remove(repo_root, worktree):
        calls.append((repo_root, worktree))
        return ["x: denied"]

    monkeypatch.setattr(merge.worktree, "remove_worktree", fake_remove)
    merge_engine.worktree.mkdir()
    assert merge.remove_worktree(merge_engine) == ["x: denied"]
    assert calls == [(merge_engine.repo_root, merge_engine.worktree)]


def test_remove_worktree_skips_a_missing_worktree(merge_engine, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge.worktree, "remove_worktree",
                        lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    assert merge.remove_worktree(merge_engine) == []


def test_recent_push_waits_without_review(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    merge_engine.update(pushed_at=iso(now() - timedelta(seconds=60)))
    monkeypatch.setattr(merge, "sleep", lambda _: merge_engine.stop("test ended wait"))
    assert merge_engine.run()["reason"] == "test ended wait"
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_review_failure_stops_even_when_ci_is_pending(merge_engine, fake_gh):
    # R4/R7: previously relied on a go task getting no request.
    from sousbot import merge
    requested = iso(merge.now() - timedelta(seconds=1))
    merge_engine.update(codex_request={"pr": 1, "head": "head", "at": requested})
    data = fake_gh.state()
    data["ci"]["state"] = "pending"
    data["comments"]["1"] = [marker(status="failed", reason="quota used up")]
    data["comments"]["1"][-1]["updated_at"] = iso(merge.now())
    fake_gh.set(data)
    assert "Codex review failed after a request: quota used up" in merge_engine.run()["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_marker_on_later_page_is_read(merge_engine, fake_gh):
    # R4/R7: previously relied on a go task getting no request.
    from sousbot import merge
    requested = iso(merge.now() - timedelta(seconds=1))
    merge_engine.update(codex_request={"pr": 1, "head": "head", "at": requested})
    data = fake_gh.state()
    data["comments"]["1"] = [{"body": "owner comment"}] * 100 + [marker(status="failed", reason="quota used up")]
    data["comments"]["1"][-1]["updated_at"] = iso(merge.now())
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "stopped" and "Codex review failed after a request: quota used up" in state["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")


def codex_findings(fake_gh, ids, resolved=(), replies=()):
    """R14 fixture: findings originate on head, rather than moving there."""
    data = fake_gh.state()
    data["comments"]["1"] = [marker(unresolved=True)]
    data["review_comments"] = [{"id": i, "commit_id": "head", "original_commit_id": "head", "user": {"login": BOT},
                                "body": f"[P1] Issue {i}", "path": "x.py", "line": 2} for i in ids]
    data["threads"] = [{"id": f"T{i}", "isResolved": i in resolved, "comments": {"nodes": [
        {"databaseId": i, "body": f"[P1] Issue {i}"},
        *({"databaseId": 900 + i, "body": body} for body in replies)]}} for i in ids]
    fake_gh.set(data)


def test_accepted_finding_is_answered_resolved_and_does_not_block(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    codex_findings(fake_gh, [42])
    state = merge_engine.run()
    assert state["status"] == "needs_planner"
    assert [f["comment_id"] for f in state["needs"]["findings"]] == [42]

    state = apply_decision(merge_engine.store, "a", {"decision": "accept", "reason": "Out of scope; see #20."})
    assert state["status"] == "running" and state["step"] == "pr_open"
    assert [(i["comment_id"], i["decision"]) for i in state["codex_accepted"]] == [(42, "accept")]

    assert merge_engine.run()["status"] == "done"
    data = fake_gh.state()
    assert data["pulls"][0]["merged"]
    assert data["resolved"] == ["T42"]
    [reply] = data["replies"]
    assert reply["to"] == 42
    assert reply["body"].startswith("Accepted by the sousbot planner: Out of scope; see #20.")
    assert merge.DECISION_TAG.format(id=42) in reply["body"]


def test_unaccepted_unresolved_finding_still_blocks(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("open findings must not wait"))
    codex_findings(fake_gh, [42, 43])
    merge_engine.update(codex_accepted=[{"comment_id": 42, "decision": "accept", "reason": "fine"}])
    state = merge_engine.run()
    assert state["status"] == "needs_planner"
    assert [f["comment_id"] for f in state["needs"]["findings"]] == [43]
    data = fake_gh.state()
    assert not data["pulls"][0].get("merged")
    assert data["resolved"] == ["T42"]  # only the accepted one
    assert [r["to"] for r in data["replies"]] == [42]


def test_thread_resolved_on_github_does_not_block(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    codex_findings(fake_gh, [42], resolved={42})
    assert merge_engine.run()["status"] == "done"
    data = fake_gh.state()
    assert data["pulls"][0]["merged"]
    assert not data.get("replies") and not data.get("resolved")


def test_resumed_merge_does_not_repeat_the_reply(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    tag = merge.DECISION_TAG.format(id=42)
    codex_findings(fake_gh, [42], replies=[f"Accepted by the sousbot planner: fine\n\n{tag}\n"])
    merge_engine.update(codex_accepted=[{"comment_id": 42, "decision": "accept", "reason": "fine"}])
    assert merge_engine.run()["status"] == "done"
    data = fake_gh.state()
    assert not data.get("replies")
    assert data["resolved"] == ["T42"]


def test_fix_decision_defers_the_codex_findings_it_leaves_out(merge_engine, fake_gh):
    codex_findings(fake_gh, [42, 43])
    assert merge_engine.run()["status"] == "needs_planner"
    with pytest.raises(DecisionError, match="give a reason"):
        apply_decision(merge_engine.store, "a", {"decision": "fix", "findings": [1]})
    with pytest.raises(DecisionError, match="indexes"):
        apply_decision(merge_engine.store, "a", {"decision": "fix", "findings": [-1], "reason": "r"})
    state = apply_decision(merge_engine.store, "a", {"decision": "fix", "findings": [1],
                                                     "reason": "A P2 at most; later."})
    assert state["step"] == "fix"
    assert [f["comment_id"] for f in state["pending_fix"]["findings"]] == [43]
    assert [(i["comment_id"], i["decision"], i["reason"]) for i in state["codex_accepted"]] == [
        (42, "defer", "A P2 at most; later.")]


def test_codex_finding_without_a_comment_cannot_be_accepted(merge_engine):
    merge_engine.update(status="needs_planner", needs={"kind": "triage", "step": "pr_open", "findings": [
        {"priority": "P1", "title": "No thread", "body": "", "file": "", "line": 0}]})
    with pytest.raises(DecisionError, match="no Codex review comment"):
        apply_decision(merge_engine.store, "a", {"decision": "accept", "reason": "r"})


def test_checks_alone_can_supply_ci(merge_engine, fake_gh, monkeypatch):
    # R4/R7: previously relied on a go task merging with no review.
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: None)
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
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
    monkeypatch.setattr(gitops, "has_changes", lambda cwd: False)
    monkeypatch.setattr(gitops, "commits_over_base", lambda cwd, base: 2)
    merge_engine.step_push(merge_engine.state())
    state = merge_engine.state()
    assert state["pushed_sha"] == "new-head"
    assert state["pushed_at"] != previous
    assert state["codex_started_sha"] is None
    assert state["step"] == "pr"


@pytest.mark.parametrize("case,ci,codex,reason", [
    ("clean", "passed", "reviewed the latest commit", "ready for your review"),
    ("settled", "passed", "findings settled", "ready for your review"),
    ("ci_failed", "failed: tests (failure)", "reviewed the latest commit", "CI failed: tests"),
    ("ci_pending", "pending 30 minutes after the push", "reviewed the latest commit",
     "CI still pending 30 minutes"),
    ("head", "not checked", "not checked", "PR head differs"),
    ("push_time", "not checked", "not checked", "latest push time is unknown"),
    ("recheck", "not checked", "not checked", "last recheck is not verified yes"),
])
def test_stop_task_reports_checks_without_merging(merge_engine, fake_gh, monkeypatch,
                                                case, ci, codex, reason):
    from sousbot import merge

    merge_engine.update(level="stop")
    if case == "settled":
        codex_findings(fake_gh, [42], resolved={42})
    data = fake_gh.state()
    if case != "settled":
        data["comments"]["1"] = [marker()]
    if case == "ci_failed":
        data["ci"] = {"state": "failure", "statuses": [{"context": "tests", "state": "failure"}]}
    elif case == "ci_pending":
        data["ci"] = {"state": "pending", "statuses": []}
        merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=1800)))
    elif case == "head":
        data["pulls"][0]["head"]["sha"] = "other"
    elif case == "push_time":
        merge_engine.update(pushed_at=None)
    elif case == "recheck":
        merge_engine.update(last_recheck={"verified": "no"})
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("this case must stop without waiting"))
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert state["pr"]["url"] in state["reason"]
    assert "ready for your review" in state["reason"]
    assert reason in state["reason"]
    assert f"CI: {ci}" in state["reason"]
    assert f"Codex: {codex}" in state["reason"]
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())
    assert fake_gh.state()["comments"]["1"] == data["comments"]["1"]


@pytest.mark.parametrize("original_commit_id,note", [
    ("old", "reviewed the latest commit"),
    ("head", "findings settled"),
])
def test_settled_findings_note_uses_original_commit(
        merge_engine, fake_gh, monkeypatch, original_commit_id, note):
    from sousbot import merge

    merge_engine.update(level="stop")
    codex_findings(fake_gh, [42], resolved={42})
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
    data["review_comments"][0]["original_commit_id"] = original_commit_id
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("completed review must not wait"))

    state = merge_engine.run()

    assert state["status"] == "stopped"
    assert f"CI: passed; Codex: {note}" in state["reason"]


@pytest.mark.parametrize("review", ["failed", "timeout"])
@pytest.mark.parametrize("ci", ["passed", "failed", "pending", "error"])
@pytest.mark.parametrize("level", ["go", "stop"])
def test_review_stop_reads_ci(merge_engine, fake_gh, monkeypatch, review, ci, level):
    # R4/R7: previously relied on a go task getting no request.
    from sousbot import merge

    merge_engine.update(level=level)
    data = fake_gh.state()
    if review == "failed":
        data["comments"]["1"] = [marker(status="failed", reason="quota used up")]
        review_reason = "quota used up"
    else:
        data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
        merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=1801)))
        review_reason = "Codex review did not complete within 30 minutes"
    request = {"type": "codex_request", "task": "a", "pr": 1, "head": "head",
               "at": iso(merge.now() - timedelta(seconds=1801 if review == "timeout" else 1))}
    merge_engine.store.append_log(request)
    merge_engine.update(codex_request=request)
    if review == "failed":
        data["comments"]["1"][0]["updated_at"] = iso(merge.now())
        review_reason = "Codex review failed after a request: quota used up"
    else:
        review_reason = "no Codex review after a request"
    ci_note = ci
    if ci == "failed":
        data["checks"] = {"check_runs": [
            {"name": "tests", "status": "completed", "conclusion": "failure"}]}
        ci_note = "failed: tests (failure)"
    elif ci == "pending":
        data["ci"] = {"state": "pending", "statuses": []}
    elif ci == "error":
        data["fail"] = [{"path": "commits/head/status", "times": 10,
                         "message": "HTTP 403: CI read denied"}]
        ci_note = "not checked (gh api GET repos/acme/app/commits/head/status failed: gh: HTTP 403: CI read denied)"
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: pytest.fail("review failure must stop immediately"))

    state = merge_engine.run()

    assert state["status"] == "stopped"
    assert state["reason"] == (
        f"{review_reason}; ready for your review; url; CI: {ci_note}; Codex: {review_reason}")
    assert any("commits/head/status" in call["path"] for call in fake_gh.calls())
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


@pytest.mark.parametrize("priority", ["P0", "P1"])
def test_stop_task_sends_open_findings_to_triage(merge_engine, fake_gh, priority):
    merge_engine.update(level="stop")
    codex_findings(fake_gh, [42])
    data = fake_gh.state()
    data["review_comments"][0]["body"] = f"[{priority}] Fix this"
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "needs_planner"
    assert state["needs"]["kind"] == "triage"
    assert state["needs"]["findings"][0]["priority"] == priority
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


def test_stop_task_waits_for_ci_and_review(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge

    merge_engine.update(level="stop", pushed_at=iso(merge.now()))
    data = fake_gh.state()
    data["ci"] = {"state": "pending", "statuses": []}
    fake_gh.set(data)
    waited = []

    def finish_checks(seconds):
        waited.append(seconds)
        data = fake_gh.state()
        data["ci"] = {"state": "success", "statuses": [{"state": "success"}]}
        data["comments"]["1"] = [marker()]
        fake_gh.set(data)

    monkeypatch.setattr(merge, "sleep", finish_checks)
    state = merge_engine.run()
    assert waited == [merge.POLL_SECONDS]
    assert state["status"] == "stopped"
    assert "CI: passed; Codex: reviewed the latest commit" in state["reason"]
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


def test_stop_task_closed_pr_message_is_unchanged(merge_engine, fake_gh):
    merge_engine.update(level="stop")
    data = fake_gh.state()
    data["pulls"][0]["state"] = "closed"
    fake_gh.set(data)
    assert merge_engine.run()["reason"] == "PR was closed without merging"


@pytest.mark.parametrize("review,codex", [
    ("waiting", "no Codex review started"),
    ("started", "review in progress"),
    ("findings", "open P0 or P1 findings"),
])
def test_stop_task_ci_failure_precedes_wait_or_triage(merge_engine, fake_gh, review, codex):
    from sousbot import merge

    merge_engine.update(level="stop", pushed_at=iso(merge.now()))
    if review == "findings":
        codex_findings(fake_gh, [42])
    data = fake_gh.state()
    data["ci"] = {"state": "failure", "statuses": [{"context": "tests", "state": "failure"}]}
    if review == "started":
        data["reactions"] = [{"content": "eyes", "user": {"login": BOT}}]
    fake_gh.set(data)
    state = merge_engine.run()
    assert state["status"] == "stopped"
    assert f"CI: failed: tests (failure); Codex: {codex}" in state["reason"]
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())


@pytest.mark.parametrize("level", ["go", "stop"])
@pytest.mark.parametrize("case", ["different", "missing", "unsettled", "accepted"])
def test_reviewed_tree_merge_gate(merge_engine, fake_gh, monkeypatch, level, case):
    from sousbot import merge
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: [])
    merge_engine.update(level=level)
    if case == "different":
        merge_engine.update(reviewed_tree="different")
    elif case == "missing":
        merge_engine.update(reviewed_tree=None)
    else:
        review = {"role": "reviewer", "status": "done", "door": "two-way", "findings": [{"title": "Bug"}]}
        path = merge_engine.store.handoffs_dir / "review.json"
        path.write_text(json.dumps(review), encoding="utf-8")
        merge_engine.update(handoffs=["review"], reviewed_handoff="review")
        if case == "accepted":
            merge_engine.update(status="needs_planner", needs={"kind": "triage", "step": "review", "findings": review["findings"]})
            apply_decision(merge_engine.store, "a", {"decision": "accept", "later": ["Bug"]})
            merge_engine.update(step="pr_open")
            data = fake_gh.state()
            data["comments"]["1"] = [marker()]
            fake_gh.set(data)
    state = merge_engine.run()
    if case == "accepted":
        assert state["status"] == ("done" if level == "go" else "stopped")
        if level == "stop":
            assert "ready for your review" in state["reason"]
    else:
        assert state["status"] == "stopped"
        reason = ("latest review is not settled" if case == "unsettled" else
                  "PR files differ from the reviewed tree; do not merge as is; an owner fix round re-reviews it")
        assert reason in state["reason"]
        assert "ready for your review" not in state["reason"]
        assert not fake_gh.state()["pulls"][0].get("merged")


@pytest.mark.parametrize("case", ["absent", "failed", "timeout"])
@pytest.mark.parametrize("one_way", [False, True])
def test_missing_stop_review_requests_once_across_resume(merge_engine, fake_gh, monkeypatch, case, one_way):
    # R4/R7: exact request record fields extended by R7.
    from sousbot import merge

    merge_engine.update(level="stop", pushed_at=iso(now() - timedelta(seconds=1801)))
    if one_way:
        path = merge_engine.store.handoffs_dir / "one-way.json"
        path.write_text(json.dumps({"role": "builder", "door": "one-way"}), encoding="utf-8")
        merge_engine.update(level="go", handoffs=[*merge_engine.state()["handoffs"], "one-way"])
    data = fake_gh.state()
    if case == "failed":
        data["comments"]["1"] = [dict(marker(status="failed"), updated_at=iso(now() - timedelta(seconds=5)))]
    elif case == "timeout":
        data["reactions"] = [{"user": {"login": BOT}, "content": "eyes",
                              "created_at": iso(now() - timedelta(seconds=1800))}]
        merge_engine.update(codex_started_sha="head")
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    for engine in (merge_engine, resumed_engine(merge_engine)):
        merge.step_merge(engine, engine.state())
        assert engine.state()["status"] == "running"
    requests = [r for r in merge_engine.store.read_log() if r.get("type") == "codex_request"]
    assert len(requests) == 1
    assert requests[0] == {"type": "codex_request", "task": "a", "pr": 1,
                           "head": "head", "at": requests[0]["at"],
                           "comment_id": requests[0]["comment_id"], "source": "posted"}
    assert merge_engine.state()["codex_request"] == requests[0]
    assert sum(c.get("body") == "@codex review" for c in fake_gh.state()["comments"]["1"]) == 1
    assert not fake_gh.state()["pulls"][0].get("merged")


@pytest.mark.parametrize("outcome", ["clean", "failed", "timeout", "findings"])
@pytest.mark.parametrize("startup_delay", [0, 5])
def test_requested_review_outcomes(merge_engine, fake_gh, monkeypatch, outcome, startup_delay):
    from sousbot import merge

    # R16: a slow setup must not leave the request on the fixture's older clock.
    current = merge.now() + timedelta(seconds=startup_delay)
    monkeypatch.setattr(merge, "now", lambda: current)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge_engine.update(level="stop", pushed_at=iso(current - timedelta(hours=1)))
    data = fake_gh.state()
    data["comment_created_at"] = iso(current)
    data["comments"]["1"] = [dict(marker(status="failed"), updated_at=iso(current - timedelta(seconds=1)))]
    if outcome == "findings":
        data["review_comments"] = [dict(inline_comment(42, priority="P1"),
                                         created_at=iso(current - timedelta(hours=1)))]
    fake_gh.set(data)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["status"] == "running"
    current += timedelta(seconds=1800 if outcome == "timeout" else 1)
    data = fake_gh.state()
    if outcome != "timeout":
        data["comments"]["1"][0] = dict(marker(status="failed" if outcome == "failed" else "completed"),
                                         created_at=iso(current - timedelta(hours=1)), updated_at=iso(current))
    fake_gh.set(data)
    merge.step_merge(merge_engine, merge_engine.state())
    state = merge_engine.state()
    if outcome == "findings":
        assert state["status"] == "needs_planner"
        assert state["needs"]["findings"][0]["comment_id"] == 42
    else:
        assert state["status"] == "stopped"
        expected = {"clean": "Codex: reviewed the latest commit",
                    "failed": "Codex review failed after a request",
                    "timeout": "no Codex review after a request"}[outcome]
        assert expected in state["reason"]
    assert len([r for r in merge_engine.store.read_log() if r.get("type") == "codex_request"]) == 1
    assert not fake_gh.state()["pulls"][0].get("merged")


def test_request_log_recovers_state_without_posting_again(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge

    merge_engine.update(level="stop")
    record = {"type": "codex_request", "task": "a", "pr": 1, "head": "head", "at": iso(now())}
    merge_engine.store.append_log(record)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["codex_request"] == record
    assert not any(c.get("body") == "@codex review" for c in fake_gh.state()["comments"]["1"])


def test_request_for_another_head_does_not_suppress_current_request(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge

    old = {"type": "codex_request", "task": "a", "pr": 1, "head": "old", "at": iso(now())}
    merge_engine.store.append_log(old)
    merge_engine.update(level="stop", codex_request=old)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["codex_request"]["head"] == "head"
    assert len([r for r in merge_engine.store.read_log() if r.get("type") == "codex_request"]) == 2
    assert sum(c.get("body") == "@codex review" for c in fake_gh.state()["comments"]["1"]) == 1


# Brief 0012 request regression tests, version 1.
def request_records(engine):
    return [r for r in engine.store.read_log() if r.get("type") == "codex_request"]


def issue_comment(cid, at, body="@codex review", author="runner"):
    return {"id": cid, "created_at": at, "body": body, "user": {"login": author}}


def assert_no_merge(fake_gh):
    assert not any(c["path"].endswith("/merge") for c in fake_gh.calls())
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert all(c["body"] != "no Codex review" for c in fake_gh.state()["comments"]["1"])


def assert_review_stop(state, reason):
    assert state["status"] == "stopped"
    for part in (reason, "ready for your review", state["pr"]["url"], "CI: passed", "Codex:"):
        assert part in state["reason"]


@pytest.mark.parametrize("status", ["absent", "failed", "timeout"])
def test_go_requests_once_for_each_missing_review_status(merge_engine, fake_gh, monkeypatch, status):
    from sousbot import merge
    data = fake_gh.state()
    if status == "failed":
        data["comments"]["1"] = [marker(status="failed")]
    if status == "timeout":
        merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=1801)), codex_started_sha="head")
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    for engine in (merge_engine, resumed_engine(merge_engine), resumed_engine(merge_engine)):
        merge.step_merge(engine, engine.state())
    posted = [c for c in fake_gh.state()["comments"]["1"] if c["body"] == "@codex review"]
    assert len(posted) == 1
    assert request_records(merge_engine) == [{
        "type": "codex_request", "task": "a", "pr": 1, "head": "head",
        "comment_id": posted[0]["id"], "source": "posted", "at": posted[0]["created_at"]}]
    assert merge_engine.state()["codex_request"] == request_records(merge_engine)[0]
    assert_no_merge(fake_gh)


def test_go_no_review_after_ten_minutes_never_merges(merge_engine, fake_gh):
    assert_review_stop(merge_engine.run(), "no Codex review after a request")
    assert len(request_records(merge_engine)) == 1
    assert_no_merge(fake_gh)


def test_go_failed_review_never_merges(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    def fail_review(_):
        data = fake_gh.state()
        data["comments"]["1"].append(dict(marker(status="failed", reason="quota used up"),
                                              updated_at=iso(merge.now() + timedelta(seconds=1))))
        fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", fail_review)
    assert_review_stop(merge_engine.run(), "Codex review failed after a request: quota used up")
    assert_no_merge(fake_gh)


def test_go_no_review_thirty_minutes_after_request_never_merges(merge_engine, fake_gh):
    from sousbot import merge
    data = fake_gh.state()
    data["comments"]["1"] = [issue_comment(50, iso(merge.now() - timedelta(minutes=30)))]
    fake_gh.set(data)
    assert_review_stop(merge_engine.run(), "no Codex review after a request")
    assert_no_merge(fake_gh)


def recover_interrupted_request(
        merge_engine, fake_gh, monkeypatch, lost_answer):
    from sousbot import github, merge
    original = github.post_comment
    def interrupt(*args, **kwargs):
        answer = original(*args, **kwargs)
        if lost_answer:
            raise github.GitHubError("answer lost after POST")
        return answer
    if lost_answer:
        monkeypatch.setattr(github, "post_comment", interrupt)
        error = github.GitHubError
    else:
        append = merge_engine.store.append_log
        def interrupt_log(record):
            if record["type"] == "codex_request":
                raise KeyboardInterrupt("after POST before record")
            append(record)
        monkeypatch.setattr(merge_engine.store, "append_log", interrupt_log)
        error = KeyboardInterrupt
    with pytest.raises(error):
        merge.step_merge(merge_engine, merge_engine.state())
    assert not request_records(merge_engine)
    monkeypatch.setattr(github, "post_comment", original)
    resumed = resumed_engine(merge_engine)
    assert_review_stop(resumed.run(), "no Codex review after a request")
    assert len(request_records(resumed)) == 1
    assert request_records(resumed)[0]["source"] == "found"
    assert sum(c["method"] == "POST" and c["path"].endswith("/issues/1/comments") for c in fake_gh.calls()) == 1
    assert_no_merge(fake_gh)


def test_go_lost_request_answer_never_merges_or_posts_twice(merge_engine, fake_gh, monkeypatch):
    recover_interrupted_request(merge_engine, fake_gh, monkeypatch, lost_answer=True)


def test_go_interruption_before_request_record_recovers_once(merge_engine, fake_gh, monkeypatch):
    recover_interrupted_request(merge_engine, fake_gh, monkeypatch, lost_answer=False)


def test_go_resume_after_interruption_never_merges(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    with monkeypatch.context() as patch:
        patch.setattr(merge, "sleep", lambda _: None)
        merge.step_merge(merge_engine, merge_engine.state())
    resumed = resumed_engine(merge_engine)
    assert_review_stop(resumed.run(), "no Codex review after a request")
    assert len(request_records(resumed)) == 1
    assert_no_merge(fake_gh)


@pytest.mark.parametrize("review_time,expected", [(None, "stopped"), (-1, "stopped"), (1, "done")])
def test_go_request_comment_already_on_pr_filters_review_before_merge(
        merge_engine, fake_gh, monkeypatch, review_time, expected):
    from sousbot import merge
    at = merge.now() - timedelta(minutes=30)
    data = fake_gh.state()
    data["comments"]["1"] = [issue_comment(50, iso(at))]
    if review_time is not None:
        data["comments"]["1"].append(dict(marker(), updated_at=iso(at + timedelta(seconds=review_time))))
    fake_gh.set(data)
    monkeypatch.setattr(merge, "remove_worktree", lambda _: [])
    state = merge_engine.run()
    assert state["status"] == expected
    assert request_records(merge_engine)[0]["source"] == "found"
    assert request_records(merge_engine)[0]["comment_id"] == 50
    assert not any(c["method"] == "POST" and c["path"].endswith("/issues/1/comments") for c in fake_gh.calls())
    if expected == "stopped":
        assert_review_stop(state, "no Codex review after a request")
        assert_no_merge(fake_gh)
    else:
        assert fake_gh.state()["pulls"][0]["merged"]


@pytest.mark.parametrize("case,found_id", [
    ("no_handoff", 30), ("no_handoff_other_account", 30), ("other_account", 30), ("older_request", None),
    ("equal_time_higher_id", 30), ("two_requests", 40),
    ("two_handoffs_same_second", None), ("two_requests_same_second", 40),
    ("latest_handoff_author", 30), ("not_exact_body", 30),
])
def test_request_discovery_uses_latest_handoff_and_latest_request(
        merge_engine, fake_gh, monkeypatch, case, found_id):
    from sousbot import merge
    at = merge.now()
    earlier, same, later = [iso(at + timedelta(seconds=s)) for s in (-2, -1, 0)]
    handoff = "<!-- sousbot-handoff:run/reviewer -->"
    comments = [issue_comment(20, earlier, handoff), issue_comment(30, same, "  @codex review\n")]
    if case in ("no_handoff", "no_handoff_other_account"):
        comments = comments[1:]
        if case == "no_handoff_other_account":
            comments[0]["user"]["login"] = "someone"
    elif case == "other_account":
        comments[1]["user"]["login"] = "someone"
    elif case == "older_request":
        comments[0]["created_at"] = later
    elif case == "equal_time_higher_id":
        comments[0]["created_at"] = same
    elif case == "two_requests":
        comments.insert(0, issue_comment(40, later))
    elif case == "two_requests_same_second":
        comments.insert(0, issue_comment(40, same))
    elif case == "two_handoffs_same_second":
        comments[0]["created_at"] = same
        comments.insert(0, issue_comment(40, same, handoff))
    elif case == "latest_handoff_author":
        comments.insert(0, issue_comment(10, earlier, handoff, "someone"))
    elif case == "not_exact_body":
        comments[1]["body"] = "@codex review please"
    data = fake_gh.state()
    data["comments"]["1"] = comments
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    record = request_records(merge_engine)[0]
    assert record["source"] == ("found" if found_id else "posted")
    if found_id:
        assert record["comment_id"] == found_id
        # T-o/T-p deliberately count other authors, trailing words and the latest request.
        assert record["at"] == (later if case == "two_requests" else same)
    assert sum(c["method"] == "POST" and c["path"].endswith("/issues/1/comments") for c in fake_gh.calls()) == (0 if found_id else 1)
    assert_no_merge(fake_gh)


def test_fix_round_new_handoff_gets_own_request(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    data = fake_gh.state()
    data["pulls"][0]["head"]["sha"] = "new-head"
    data["comments"]["1"].append(issue_comment(2000, iso(merge.now() + timedelta(seconds=1)),
                                               "<!-- sousbot-handoff:run/fixer -->"))
    data["comment_created_at"] = iso(merge.now() + timedelta(seconds=2))
    fake_gh.set(data)
    merge_engine.update(pushed_sha="new-head", pushed_at=iso(merge.now() - timedelta(seconds=601)))
    merge.step_merge(merge_engine, merge_engine.state())
    assert [r["head"] for r in request_records(merge_engine)] == ["head", "new-head"]
    assert [r["source"] for r in request_records(merge_engine)] == ["posted", "posted"]
    assert_no_merge(fake_gh)


def test_fresh_pr_posts_no_request_before_ten_minutes(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    merge_engine.update(pushed_at=iso(merge.now() - timedelta(seconds=599)))
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert not request_records(merge_engine)
    assert not any(c["method"] == "POST" and c["path"].endswith("/issues/1/comments") for c in fake_gh.calls())
    assert_no_merge(fake_gh)


@pytest.mark.parametrize("offset", [-10, 10])
@pytest.mark.parametrize("evidence", ["none", "before", "after", "old_p1"])
def test_request_github_time_with_machine_clock_offset(
        merge_engine, fake_gh, monkeypatch, offset, evidence):
    from sousbot import merge
    real = merge.now()
    current = real + timedelta(minutes=offset)
    monkeypatch.setattr(merge, "now", lambda: current)
    merge_engine.update(pushed_at=iso(current - timedelta(minutes=31)))
    data = fake_gh.state()
    data["comment_created_at"] = iso(real)
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert request_records(merge_engine)[0]["at"] == iso(real)
    merge_engine = resumed_engine(merge_engine)
    data = fake_gh.state()
    if evidence in ("before", "after", "old_p1"):
        review_at = iso(real + timedelta(seconds=-1 if evidence == "before" else 1))
        data["comments"]["1"].append(dict(marker(), created_at=review_at, updated_at=review_at))
    if evidence == "old_p1":
        data["review_comments"] = [dict(inline_comment(42, priority="P1"), created_at=iso(real - timedelta(seconds=1)))]
    fake_gh.set(data)
    monkeypatch.setattr(merge, "remove_worktree", lambda _: [])
    if evidence in ("none", "before"):
        elapsed = 29 - offset
        current = real + timedelta(minutes=elapsed + offset)
        merge.step_merge(merge_engine, merge_engine.state())
        assert merge_engine.state()["status"] == "running"
        assert_no_merge(fake_gh)
        elapsed += 1
        current = real + timedelta(minutes=elapsed + offset)
        merge.step_merge(merge_engine, merge_engine.state())
        assert_review_stop(merge_engine.state(), "no Codex review after a request")
        assert 20 <= elapsed <= 40
    else:
        merge.step_merge(merge_engine, merge_engine.state())
        assert merge_engine.state()["status"] == ("done" if evidence == "after" else "needs_planner")
    assert len(request_records(merge_engine)) == 1
    assert sum(c["body"] == "@codex review" for c in fake_gh.state()["comments"]["1"]) == 1
    if evidence != "after":
        assert_no_merge(fake_gh)


@pytest.mark.parametrize("status", ["absent", "failed", "timeout", "waiting", "findings", "unknown"])
def test_go_each_non_clean_review_status_blocks_merge_endpoint(merge_engine, fake_gh, monkeypatch, status):
    from sousbot import merge
    from sousbot.codex_review import ReviewState

    # R16: a recorded request makes absent reach the gate without replacement.
    merge_engine.update(codex_request={"head": "head", "pr": 1, "at": iso(merge.now())})
    review = ReviewState(status, "review not clean")
    monkeypatch.setattr(merge, "codex_evidence", lambda *args, **kwargs: (review, [], [], set()))
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert_no_merge(fake_gh)


@pytest.mark.parametrize("way", ["older_thumbs", "moved_inline", "earlier_same_commit"])
def test_go_stale_review_never_merges(merge_engine, fake_gh, monkeypatch, unsafe_review_payload, way):
    from sousbot import merge
    payload = unsafe_review_payload(way, iso(merge.now()))
    data = fake_gh.state()
    data["comments"]["1"] = payload["comments"]
    data["review_comments"] = payload["inline"]
    data["reactions"] = payload["reactions"]
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert_no_merge(fake_gh)


@pytest.mark.parametrize("body,author,counts", [
    ("@codex review please", "other", True), ("  \n@CODEX REVIEW", "other", True),
    ("@codex review", BOT, False), ("> @codex review", "owner", False),
    ("@codex reviewer", "owner", False), ("@codex review_foo", "owner", False),
    ("@codex review2", "owner", False),
])
def test_request_words(body, author, counts):
    from sousbot import merge
    item = issue_comment(1, "2026-12-01T00:00:00Z", body, author)
    assert bool(merge.find_request_comment([item])) == counts


def test_later_request_overrides_recorded_request(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    at = merge.now()
    merge_engine.update(codex_request={"head": "head", "pr": 1, "comment_id": 1,
                                      "at": iso(at - timedelta(seconds=2))})
    data = fake_gh.state()
    data["comments"]["1"] = [dict(marker(), updated_at=iso(at - timedelta(seconds=1))),
                               issue_comment(2, iso(at))]
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert merge_engine.state()["codex_request"]["comment_id"] == 2
    assert_no_merge(fake_gh)


@pytest.mark.parametrize("requested", [False, True])
@pytest.mark.parametrize("kind", ["settled", "P2"])
def test_flagged_completed_review_request_rule(merge_engine, fake_gh, monkeypatch, requested, kind):
    from sousbot import merge
    at = merge.now() - timedelta(minutes=31)
    data = fake_gh.state()
    data["comments"]["1"] = ([issue_comment(50, iso(at))] if requested else []) + [
        dict(marker(unresolved=True), updated_at=iso(at + timedelta(seconds=1)))]
    data["review_comments"] = [dict(inline_comment(42, priority="P1" if kind == "settled" else "P2"),
                                    original_commit_id="head")]
    if kind == "settled":
        merge_engine.update(codex_accepted=[{"comment_id": 42}])
    fake_gh.set(data)
    monkeypatch.setattr(merge, "remove_worktree", lambda _: [])
    state = merge_engine.run()
    if requested:
        assert_review_stop(state, "Codex reviewed the final commit after a request and reports open findings; "
                           "the runner cannot tell whether all are visible")
        assert_no_merge(fake_gh)
    else:
        assert state["status"] == "done"



def test_found_request_log_recovery_does_not_duplicate_record(merge_engine, fake_gh, monkeypatch):
    from sousbot import merge
    at = iso(merge.now())
    record = {"type": "codex_request", "task": "a", "pr": 1, "head": "head",
              "comment_id": 50, "source": "found", "at": at}
    merge_engine.store.append_log(record)
    data = fake_gh.state()
    data["comments"]["1"] = [issue_comment(50, at)]
    fake_gh.set(data)
    monkeypatch.setattr(merge, "sleep", lambda _: None)
    merge.step_merge(merge_engine, merge_engine.state())
    assert request_records(merge_engine) == [record]
    assert merge_engine.state()["codex_request"] == record
    assert_no_merge(fake_gh)
