from datetime import timedelta

import pytest

from sousbot import github, notify
from sousbot.engine import DecisionError, apply_decision
from sousbot.state import RunStore, iso, now
from sousbot.taskcmd import start_task
from conftest import simple_task, write_tasks


def notifications(tmp_path, monkeypatch):
    (tmp_path / "AGENTS.md").write_text("## sousbot\nmap-issue: 1\n")
    posts = []
    monkeypatch.setattr(github, "repo_slug", lambda root: "owner/repo")
    monkeypatch.setattr(github, "comment_bodies", lambda *args, **kwargs: posts[:])
    monkeypatch.setattr(github, "comment", lambda slug, number, body, **kwargs: posts.append(body))
    return RunStore(tmp_path, "test"), posts


def offline(*args, **kwargs):
    raise github.GitHubError("offline")


@pytest.mark.parametrize("operation", ["comment_bodies", "comment"])
@pytest.mark.parametrize("status", [401, 403, 404, 422])
def test_exit_retry_stops_on_client_error(tmp_path, monkeypatch, capsys, operation, status):
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    (tmp_path / "AGENTS.md").write_text("## sousbot\nmap-issue: 73\n")
    store.replace_task("a", {"status": "stopped", "step": "review", "reason": "STOP"})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    attempts = []
    error = f"HTTP {status}: request refused"

    def refuse(*args, **kwargs):
        attempts.append(args)
        raise github.GitHubError(error)

    monkeypatch.setattr(github, operation, refuse)
    left = notify.retry_before_exit(
        store, sleep=lambda seconds: pytest.fail("client error must not sleep"))
    assert left == ["brake-0"]
    assert len(attempts) == 1
    output = capsys.readouterr()
    assert "map issue #73" in output.err
    assert f"HTTP {status}" in output.err
    records = store.read_log()
    errors = [r for r in records if r["type"] == "notification_error"]
    assert len(errors) == 1 and errors[0]["error"] == error
    assert not any(r["type"] == "notification" for r in records)
    assert posts == []

    monkeypatch.setattr(taskcmd, "find_store_for_task", lambda *args: store)
    result = taskcmd.wait_task(tmp_path, "a", timeout_s=1)
    assert result["undelivered"] == ["brake-0"]
    assert "not yet posted on the map issue: brake-0" in taskcmd.format_report(result)


@pytest.mark.parametrize("operation", ["comment_bodies", "comment"])
@pytest.mark.parametrize("error", [
    github.GitHubError("HTTP 429: Too Many Requests"),
    github.GitHubError("HTTP 403: API rate limit exceeded"),
    github.GitHubError("HTTP 502: Bad Gateway"),
    github.GitHubError("timed out"),
    OSError("connection reset"),
])
def test_exit_retry_keeps_retrying_temporary_errors(tmp_path, monkeypatch, operation, error):
    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    attempts = []
    gaps = []
    elapsed = 0.0

    def fail(*args, **kwargs):
        attempts.append(args)
        raise error

    def sleep(seconds):
        nonlocal elapsed
        gaps.append(seconds)
        elapsed += seconds

    monkeypatch.setattr(github, operation, fail)
    assert notify.retry_before_exit(store, max_s=30, clock=lambda: elapsed, sleep=sleep) == ["brake-0"]
    assert gaps == [5, 10, 10]
    assert len(attempts) == 4
    assert len([r for r in store.read_log() if r["type"] == "notification_error"]) == 4
    assert posts == []


@pytest.mark.parametrize("kind", ["brake", "stop", "failed"])
def test_separate_stores_use_different_notice_markers(tmp_path, monkeypatch, kind):
    store_a, posts = notifications(tmp_path, monkeypatch)
    other = tmp_path / "other"
    other.mkdir()
    (other / "AGENTS.md").write_text("## sousbot\nmap-issue: 1\n")
    store_b = RunStore(other, store_a.run_id)
    record = {"type": kind, "task": "a", "reason": "paused", "error": "failed",
              "notify": True}
    for store in (store_a, store_b):
        store.append_log(record)
    notify.sync(store_a)
    notify.sync(store_b)
    assert len(posts) == 2
    assert posts[0].split("<!--")[1] != posts[1].split("<!--")[1]
    notify.sync(RunStore(other, store_a.run_id))
    assert len(posts) == 2


@pytest.mark.parametrize("kind", ["brake", "stop", "failed"])
def test_another_stores_comment_does_not_count_as_delivered(tmp_path, monkeypatch, kind):
    store_a, posts = notifications(tmp_path, monkeypatch)
    other = tmp_path / "other"
    other.mkdir()
    (other / "AGENTS.md").write_text("## sousbot\nmap-issue: 1\n")
    store_b = RunStore(other, store_a.run_id)
    record = {"type": kind, "task": "a", "reason": "paused", "error": "failed",
              "notify": True}
    for store in (store_a, store_b):
        store.append_log(record)
    notify.sync(store_a)
    assert len(posts) == 1
    monkeypatch.setattr(github, "comment", offline)
    notify.sync(store_b)
    assert notify.pending_keys(store_b) == [f"{kind}-0"]
    assert not any(r["type"] == "notification" for r in store_b.read_log())


def test_older_store_gets_id_without_reposting_delivered_notices(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.update_task("a", status="stopped", step="review")
    for kind in ("brake", "stop", "failed"):
        store.append_log({"type": kind, "task": "a", "reason": "old", "error": "old",
                          "notify": True})
        store.append_log({"type": "notification", "key": f"{kind}-0"})
    assert "outbox_id" not in store.read_state()
    store.append_log({"type": "brake", "task": "a", "reason": "new"})
    notify.sync(store)
    assert len(posts) == 1 and "a: new" in posts[0]
    outbox_id = store.read_state()["outbox_id"]
    assert outbox_id
    reloaded = RunStore(tmp_path, store.run_id)
    notify.sync(reloaded)
    assert len(posts) == 1
    assert reloaded.read_state()["outbox_id"] == outbox_id
    assert reloaded.task_state("a")["status"] == "stopped"
    assert notify.pending_keys(reloaded) == []


def test_business_owner_question_has_no_pick(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "since": iso(now()), "detail": "Choose scope"}})
    apply_decision(store, "a", {"decision": "owner", "question": "Which supplier first?",
                              "options": ["North", "South"]})
    assert store.task_state("a")["needs"]["recommended"] is None
    assert "Which supplier first?" in posts[0] and "North | South" in posts[0]
    assert "Recommended" not in posts[0]


def test_owner_recommendation_must_be_an_option(tmp_path, monkeypatch):
    store, _ = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "since": iso(now()), "detail": "Choose scope"}})
    with pytest.raises(DecisionError, match="must be one of them"):
        apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                                  "options": ["Keep", "Remove"], "recommended": "Rename"})


def test_owner_question_reminder_and_brake(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "since": iso(now()), "detail": "Choose scope"}})
    apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                              "options": ["Keep", "Remove"], "recommended": "Keep"})
    assert "Keep exports?" in posts[0] and "Recommended: Keep" in posts[0]
    assert "Keep" in posts[0] and "Remove" in posts[0]
    future = now() + timedelta(minutes=30, seconds=1)
    notify.sync(store, moment=future)
    notify.sync(store, moment=future)
    assert sum("waiting for the planner" in body for body in posts) == 1
    store.append_log({"type": "brake", "task": "a", "reason": "budget exhausted", "at": iso(now())})
    notify.sync(store)
    store.write_summary()
    notify.sync(store)
    assert sum("budget exhausted" in body for body in posts) == 1


def test_summary_includes_open_pause_and_replaces_snapshot(tmp_path):
    store = RunStore(tmp_path, "test")
    start = now().replace(microsecond=0) - timedelta(seconds=100)
    store.replace_task("a", {"started_at": iso(start), "fix_round": 2, "status": "needs_planner",
                             "needs": {"since": iso(start + timedelta(seconds=40))}})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    record = store.write_summary(moment=start + timedelta(seconds=100))
    assert record["total_time_s"] == 100 and record["paused_time_s"] == 60
    assert record["fix_rounds"] == 2 and record["stops"] == 1
    store.write_summary(moment=start + timedelta(seconds=110))
    assert len([r for r in store.read_log() if r["type"] == "summary"]) == 1


def test_summary_counts_planner_stop_and_closed_pause(tmp_path):
    store = RunStore(tmp_path, "test")
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "since": iso(now() - timedelta(seconds=50))}})
    apply_decision(store, "a", {"decision": "stop", "reason": "Change scope"})
    summary = [r for r in store.read_log() if r["type"] == "summary"][0]
    assert summary["stops"] == 1
    assert 50 <= summary["paused_time_s"] < 52


def test_pr_open_failure_and_merged_cleanup_resume(project, fake_gh):
    write_tasks(project, [simple_task("a")])
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    pr = fake_gh.add_pr("task/0001-a")
    store.replace_task("a", {"status": "failed", "step": "pr_open", "error": "network",
                             "pr": {"number": pr}})
    spawned = []

    def spawn(ctx):
        return spawned.append(ctx.task.id) or 42

    assert start_task(project, path, "a", spawn=spawn).code == 0
    data = fake_gh.state()
    data["pulls"][0].update(state="closed", merged_at=iso(now()))
    fake_gh.set(data)
    store.update_task("a", status="failed")
    outcome = start_task(project, path, "a", spawn=spawn)
    assert outcome.code == 0 and "already merged" not in outcome.message
    assert spawned == ["a", "a"]


def test_pr_open_retry_does_not_need_another_worker_budget(project, fake_gh):
    write_tasks(project, [simple_task("a")], budget=1)
    store = RunStore.for_brief(project, "0001")
    pr = fake_gh.add_pr("task/0001-a")
    store.append_log({"type": "worker_run", "task": "a"})
    store.replace_task("a", {"status": "failed", "step": "pr_open", "pr": {"number": pr}})
    outcome = start_task(project, project / "docs/briefs/0001-tasks.json", "a", spawn=lambda ctx: 42)
    assert outcome.code == 0


def test_other_machine_progress_restarts_at_setup(project, fake_gh):
    write_tasks(project, [simple_task("a")])
    # A remote branch is work, not this machine's runner progress.
    from conftest import git
    git(project, "push", "origin", "main:refs/heads/task/0001-a")
    store = RunStore.for_brief(project, "0001")
    assert store.task_state("a") is None
    outcome = start_task(project, project / "docs/briefs/0001-tasks.json", "a", spawn=lambda ctx: 42)
    assert outcome.code == 0 and store.task_state("a")["step"] == "setup"


def test_reminder_is_posted_by_the_next_task_command(tmp_path, monkeypatch):
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    clock = now().replace(microsecond=0)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "detail": "Review", "since": iso(clock)}})
    monkeypatch.setattr(taskcmd, "find_store_for_task", lambda *args: store)
    monkeypatch.setattr(notify, "now", lambda: clock)
    result = taskcmd.wait_task(tmp_path, "a", timeout_s=5)
    assert result["status"] == "needs_planner" and "undelivered" not in result
    assert posts == [], "the reminder is not due before 30 minutes"
    clock += timedelta(minutes=30)
    assert "undelivered" not in taskcmd.wait_task(tmp_path, "a", timeout_s=5)
    assert sum("waiting for the planner" in body for body in posts) == 1


def test_post_whose_answer_was_lost_is_not_posted_again(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})

    def post_then_fail(slug, number, body, **kwargs):
        posts.append(body)
        raise github.GitHubError("connection reset")

    monkeypatch.setattr(github, "comment", post_then_fail)
    notify.sync(store)
    assert notify.pending_keys(store, "a") == ["brake-0"], "delivered only after a confirmed post"
    notify.sync(store)
    assert len(posts) == 1 and notify.pending_keys(store, "a") == []


def test_concurrent_notifications_do_not_deliver_the_same_brake_twice(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import time

    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})

    def post(slug, number, body, **kwargs):
        time.sleep(0.1)
        posts.append(body)

    monkeypatch.setattr(github, "comment", post)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: notify.sync(store), range(2)))
    assert len(posts) == 1


@pytest.mark.parametrize("step", ["recheck", "review", "pr_open"])
def test_owner_keeps_triage_findings_and_fix_round(tmp_path, monkeypatch, step):
    store, _ = notifications(tmp_path, monkeypatch)
    findings = [{"title": "First", "comment_id": 1}, {"title": "Chosen", "comment_id": 2}]
    store.replace_task("a", {"status": "needs_planner", "step": step, "fix_round": 1,
        "needs": {"kind": "triage", "step": step, "findings": findings, "since": iso(now())}})
    owner = {"decision": "owner", "question": "Keep exports?",
             "options": ["Keep", "Remove"], "recommended": "Keep"}
    apply_decision(store, "a", owner)
    apply_decision(store, "a", owner)  # asking again must retain the original triage
    state = apply_decision(store, "a", {"decision": "fix", "findings": [1], "ruling": "Keep"})
    assert state["step"] == "fix" and state["fix_round"] == 2
    assert state["pending_fix"] == {"findings": [findings[1]], "ruling": "Keep"}


def test_owner_triage_cannot_bypass_fix_limit_or_accept_failed_recheck(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "recheck", "fix_round": 3,
        "last_recheck": {"verified": "no"},
        "needs": {"kind": "triage", "step": "recheck", "findings": [{"title": "Bug"}],
                  "since": iso(now())}})
    apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                              "options": ["Keep", "Remove"], "recommended": "Keep"})
    with pytest.raises(DecisionError, match="retry answers a ruling"):
        apply_decision(store, "a", {"decision": "retry", "ruling": "Retry the work."})
    with pytest.raises(DecisionError, match="last test run did not pass"):
        apply_decision(store, "a", {"decision": "accept"})
    state = apply_decision(store, "a", {"decision": "fix"})
    assert state["status"] == "stopped" and state["brake"] == "fix_rounds"
    assert state["fix_round"] == 3
    assert sum("fix round 4 refused" in body for body in posts) == 1


@pytest.mark.parametrize("level", ["go", "stop"])
def test_task_start_cleans_up_merged_tasks(project, fake_gh, level):
    from conftest import git
    from sousbot.taskcmd import run_task

    write_tasks(project, [dict(simple_task("a"), level=level)])
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    worktree = project / ".sousbot/worktrees/a"
    git(project, "worktree", "add", "-b", "task/0001-a", str(worktree))
    pr = fake_gh.add_pr("task/0001-a")
    data = fake_gh.state()
    data["pulls"][0].update(state="closed", merged_at=iso(now()))
    fake_gh.set(data)
    store.replace_task("a", {"status": "stopped", "step": "pr_open", "level": level,
                             "pr": {"number": pr, "url": "url"}})

    def spawn(ctx):
        assert run_task(project, path, "a") == 0
        return 42

    outcome = start_task(project, path, "a", spawn=spawn)
    assert outcome.code == 0 and "resuming merged PR cleanup" in outcome.message
    state = store.task_state("a")
    assert state["status"] == "done" and state["reason"] == "merged"
    assert not worktree.exists()
    assert fake_gh.state()["deleted_branches"] == ["task/0001-a"]
    assert not any("ready for your review" in r.get("reason", "") for r in store.read_log())
    again = start_task(project, path, "a", spawn=lambda ctx: pytest.fail("must skip merged task"))
    assert again.code == 0 and "already merged" in again.message


def runner_with_state(store, state, monkeypatch):
    from types import SimpleNamespace
    from sousbot import taskcmd

    monkeypatch.setattr(taskcmd, "load_context", lambda *args: SimpleNamespace(store=store))
    monkeypatch.setattr(taskcmd, "make_engine", lambda ctx: SimpleNamespace(run=lambda: state))
    return taskcmd


def virtual_clock(monkeypatch, start):
    """notify's now() and time.sleep on a virtual clock: sleeping only moves it on."""
    clock = {"now": start}
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        clock["now"] += timedelta(seconds=seconds)

    monkeypatch.delenv(notify.PLANNER_WAIT_ENV, raising=False)
    monkeypatch.setattr(notify, "now", lambda: clock["now"])
    monkeypatch.setattr(notify.time, "sleep", sleep)
    return clock, slept


def test_paused_runner_posts_waiting_for_the_planner_at_thirty_minutes(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    start = now().replace(microsecond=0)
    clock, slept = virtual_clock(monkeypatch, start)
    state = store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "detail": "Review", "since": iso(start)}})
    taskcmd = runner_with_state(store, state, monkeypatch)
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a") == 0
    assert clock["now"] - start == timedelta(seconds=notify.REMINDER_S), "exits at 30 minutes"
    assert max(slept) <= notify.PAUSE_POLL_S
    assert sum("waiting for the planner" in body for body in posts) == 1
    assert [r["type"] for r in store.read_log()] == ["planner_reminder", "notification"]
    assert store.task_state("a") == state, "the waiting runner never changes the task"


@pytest.mark.parametrize("ending", ["decision", "other_change"])
def test_paused_runner_exits_quietly_when_the_pause_ends(tmp_path, monkeypatch, ending):
    store, posts = notifications(tmp_path, monkeypatch)
    start = (now() - timedelta(minutes=5)).replace(microsecond=0)
    clock, _ = virtual_clock(monkeypatch, start)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "detail": "Choose scope", "since": iso(start)}})
    after = {}

    def end_the_pause(seconds):
        clock["now"] += timedelta(seconds=seconds)
        if not after and clock["now"] - start >= timedelta(minutes=10):
            if ending == "decision":
                apply_decision(store, "a", {"decision": "retry", "ruling": "Continue this scope."})
            else:
                store.update_task("a", status="stopped", reason="STOP")
            after.update(store.task_state("a"))

    monkeypatch.setattr(notify.time, "sleep", end_the_pause)
    assert notify.wait_for_planner(store, "a") is False
    assert clock["now"] - start <= timedelta(minutes=10, seconds=notify.PAUSE_POLL_S)
    assert not any("waiting for the planner" in body for body in posts)
    assert not any(r["type"] == "planner_reminder" for r in store.read_log())
    assert store.task_state("a") == after, "the waiting runner leaves the task to the new owner"


@pytest.mark.parametrize("changes", [1, 2])
def test_paused_runner_restarts_for_owner_question(tmp_path, monkeypatch, changes):
    from sousbot import engine

    store, posts = notifications(tmp_path, monkeypatch)
    start = now().replace(microsecond=0)
    clock, _ = virtual_clock(monkeypatch, start)
    monkeypatch.setattr(engine, "now", lambda: clock["now"])
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "detail": "Choose scope", "since": iso(start)}})
    pauses = []

    def ask_owner(seconds):
        clock["now"] += timedelta(seconds=seconds)
        if len(pauses) < changes and clock["now"] >= start + timedelta(minutes=10 * (len(pauses) + 1)):
            state = apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                                              "options": ["Keep", "Remove"], "recommended": "Keep"})
            pauses.append(state["needs"]["since"])
        assert not any("waiting for the planner" in body for body in posts)

    assert notify.wait_for_planner(store, "a", sleep=ask_owner) is True
    assert len(pauses) == changes
    assert clock["now"] == start + timedelta(minutes=10 * changes + 30)
    reminders = [r for r in store.read_log() if r["type"] == "planner_reminder"]
    assert reminders == [{"type": "planner_reminder", "task": "a", "since": pauses[-1],
                          "at": iso(clock["now"])}]
    assert sum("waiting for the planner" in body for body in posts) == 1
    assert any(r.get("key") == f"waiting-a-{pauses[-1]}" for r in store.read_log())
    assert notify.pending_keys(store, moment=clock["now"]) == []


def test_paused_runner_exits_on_third_pause_change(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    start = now().replace(microsecond=0)
    clock, _ = virtual_clock(monkeypatch, start)
    store.replace_task("a", {"status": "needs_planner", "needs": {"since": iso(start)}})
    changes = []

    def change_pause(seconds):
        clock["now"] += timedelta(seconds=seconds)
        changes.append(iso(clock["now"]))
        store.update_task("a", needs={"since": changes[-1]})

    assert notify.wait_for_planner(store, "a", sleep=change_pause) is False
    assert len(changes) == 3
    assert clock["now"] == start + timedelta(seconds=3 * notify.PAUSE_POLL_S)
    assert posts == []
    assert store.read_log() == []


def test_paused_runner_restarts_wait_cap(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    start = now().replace(microsecond=0)
    clock, _ = virtual_clock(monkeypatch, start)
    monkeypatch.setenv(notify.PLANNER_WAIT_ENV, "60")
    store.replace_task("a", {"status": "needs_planner", "needs": {"since": iso(start)}})
    changed = False

    def change_pause(seconds):
        nonlocal changed
        clock["now"] += timedelta(seconds=seconds)
        if not changed and clock["now"] >= start + timedelta(seconds=50):
            store.update_task("a", needs={"since": iso(clock["now"])})
            changed = True

    assert notify.wait_for_planner(store, "a", sleep=change_pause) is False
    assert clock["now"] == start + timedelta(seconds=110)
    assert posts == []
    assert store.read_log() == []


def test_reminder_the_runner_could_not_post_stays_in_the_outbox(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    start = now().replace(microsecond=0)
    virtual_clock(monkeypatch, start)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "detail": "Choose scope", "since": iso(start)}})
    monkeypatch.setattr(github, "comment", offline)
    elapsed = 0.0

    def retry(store):
        def sleep(seconds):
            nonlocal elapsed
            elapsed += seconds
        return notify.retry_before_exit(store, clock=lambda: elapsed, sleep=sleep)

    assert notify.wait_for_planner(store, "a", retry=retry) is True
    assert elapsed <= notify.EXIT_RETRY_S, "the existing bounded retries, then exit"
    key = f"waiting-a-{iso(start)}"
    assert notify.pending_keys(store, "a") == [key]
    # The pause ends before GitHub is back: the recorded reminder is still posted, once.
    apply_decision(store, "a", {"decision": "stop", "reason": "Owner cancelled"})
    assert notify.pending_keys(store, "a") == [key, "stop-0"], "the stop is posted too, after it"
    monkeypatch.setattr(github, "comment", lambda slug, number, body, **kwargs: posts.append(body))
    notify.sync(store)
    notify.sync(store)
    assert sum("waiting for the planner" in body for body in posts) == 1
    assert notify.pending_keys(store, "a") == []


def test_planner_wait_cap_from_the_environment(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "since": iso(now())}})
    monkeypatch.setattr(notify.time, "sleep", lambda seconds: pytest.fail("a cap of 0 never waits"))
    monkeypatch.setenv(notify.PLANNER_WAIT_ENV, "0")
    assert notify.wait_for_planner(store, "a") is False and posts == []
    monkeypatch.setenv(notify.PLANNER_WAIT_ENV, "soon")
    with pytest.raises(ValueError, match="number of seconds"):
        notify.wait_for_planner(store, "a")


@pytest.mark.parametrize("failed_post", ["waiting for the planner", "Keep exports?"])
def test_runner_retries_failed_notification_before_it_exits(tmp_path, monkeypatch, failed_post):
    store, posts = notifications(tmp_path, monkeypatch)
    clock = now().replace(microsecond=0)
    since = iso(clock - timedelta(minutes=30))
    state = store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "owner", "detail": "Keep exports?", "options": ["Keep", "Remove"],
                  "recommended": "Keep", "since": since}})
    taskcmd = runner_with_state(store, state, monkeypatch)
    monkeypatch.setattr(notify, "now", lambda: clock)
    attempts = []

    def post(slug, number, body, **kwargs):
        attempts.append(body)
        if failed_post in body and sum(failed_post in b for b in attempts) == 1:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    gaps = []
    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(notify.time, "sleep", gaps.append)
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a") == 0
    assert gaps == [notify.FIRST_GAP_S], "one gap, then delivered and exited"
    assert sum(failed_post in b for b in attempts) == 2
    assert sum("Keep exports?" in b for b in posts) == 1
    assert sum("waiting for the planner" in b for b in posts) == 1
    assert {r["key"] for r in store.read_log() if r.get("type") == "notification"} == {
        f"owner-a-{since}", f"waiting-a-{since}"}


@pytest.mark.parametrize("status", ["stopped", "failed", "done", "needs_planner"])
def test_runner_retries_brake_then_exits(tmp_path, monkeypatch, status):
    store, posts = notifications(tmp_path, monkeypatch)
    state = store.replace_task("a", {"status": status, "step": "review"})
    store.append_log({"type": "brake", "task": "a", "reason": "budget exhausted"})
    # Another task's reminder that is not due yet must not keep the runner alive.
    store.replace_task("b", {"status": "needs_planner", "needs": {"since": iso(now())}})
    taskcmd = runner_with_state(store, state, monkeypatch)
    attempts = []

    def post(slug, number, body, **kwargs):
        attempts.append(body)
        if len(attempts) == 1:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    gaps = []
    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(notify.time, "sleep", gaps.append)
    expected = 1 if status == "failed" else 0
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a") == expected
    assert len(attempts) == 2 and len(posts) == 1 and gaps == [notify.FIRST_GAP_S]
    assert store.task_state("a")["status"] == status
    assert notify.pending_keys(store, "a") == []


@pytest.mark.parametrize("decision, key, text", [
    ({"decision": "fix"}, "brake-0", "fix round 4 refused"),
    ({"decision": "owner", "question": "Keep exports?", "options": ["Keep", "Remove"],
      "recommended": "Keep"}, "owner-a-", "Keep exports?"),
])
def test_decide_shows_what_it_could_not_post_and_wait_delivers_it(
    tmp_path, monkeypatch, capsys, decision, key, text,
):
    import argparse
    from sousbot import cli, taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review", "fix_round": 3,
        "needs": {"kind": "triage", "since": iso(now()), "findings": []}})
    monkeypatch.setattr(cli, "find_repo_root", lambda cwd: tmp_path)
    monkeypatch.setattr(cli, "find_store_for_task", lambda *args: store)
    monkeypatch.setattr(cli, "read_json", lambda path: decision)
    monkeypatch.setattr(github, "comment", offline)
    args = argparse.Namespace(id="a", file=tmp_path / "decision", no_continue=False)
    assert cli.cmd_task_decide(args) == 0
    assert f"not yet posted on the map issue: {key}" in capsys.readouterr().out
    monkeypatch.setattr(github, "comment", lambda slug, number, body, **kwargs: posts.append(body))
    monkeypatch.setattr(taskcmd, "find_store_for_task", lambda *args: store)
    assert "undelivered" not in taskcmd.wait_task(tmp_path, "a", timeout_s=1)
    assert sum(text in body for body in posts) == 1


def test_stopped_task_resumes_while_its_old_runner_retries_delivery(project, fake_gh):
    import os

    write_tasks(project, [simple_task("a")], budget=2)
    store = RunStore.for_brief(project, "0001")
    store.append_log({"type": "worker_run", "task": "a"})
    # The old runner is still alive, retrying a post before it exits.
    store.replace_task("a", {"status": "stopped", "step": "review", "resume_step": "review",
                             "brake": "budget", "pid": os.getpid()})
    path = project / "docs/briefs/0001-tasks.json"
    assert start_task(project, path, "a", spawn=lambda ctx: 42).code == 0
    assert store.task_state("a")["status"] == "running"


def test_runner_gives_up_after_ten_minutes_and_wait_shows_what_is_pending(tmp_path, monkeypatch):
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "stopped", "step": "review", "reason": "STOP"})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    monkeypatch.setattr(github, "comment", offline)
    elapsed = 0.0
    gaps = []

    def sleep(seconds):
        nonlocal elapsed
        gaps.append(seconds)
        elapsed += seconds

    assert notify.retry_before_exit(store, clock=lambda: elapsed, sleep=sleep) == ["brake-0"]
    assert gaps == [5, 10, 20, 40, 80, 160, 280], "growing gaps, ending inside 10 minutes"
    assert sum(gaps) <= notify.EXIT_RETRY_S
    assert len([r for r in store.read_log() if r.get("type") == "notification_error"]) == 8
    assert posts == []

    monkeypatch.setattr(taskcmd, "find_store_for_task", lambda *args: store)
    result = taskcmd.wait_task(tmp_path, "a", timeout_s=1)
    assert result["undelivered"] == ["brake-0"]
    assert "not yet posted on the map issue: brake-0" in taskcmd.format_report(result)
    monkeypatch.setattr(github, "comment", lambda slug, number, body, **kwargs: posts.append(body))
    assert "undelivered" not in taskcmd.wait_task(tmp_path, "a", timeout_s=1)
    assert len(posts) == 1 and "STOP" in posts[0]


@pytest.mark.parametrize("command", ["start", "wait"])
def test_task_commands_deliver_pending_notices(project, fake_gh, monkeypatch, command):
    from sousbot import taskcmd

    _, posts = notifications(project, monkeypatch)
    write_tasks(project, [simple_task("a")])
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {"status": "needs_planner", "step": "review", "needs": {}})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    attempts = []

    def post(slug, number, body, **kwargs):
        attempts.append(body)
        if len(attempts) == 1:
            raise github.GitHubError("offline")
        posts.append(body)

    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(github, "task_pr_state", lambda *args: ("none", None))

    def run_command():
        if command == "start":
            start_task(project, path, "a", spawn=lambda ctx: pytest.fail("no runner is started"))
        else:
            taskcmd.wait_task(project, "a", timeout_s=1)

    run_command()
    # The first attempt failed; the same command tried again before it returned.
    assert len(attempts) == 2 and len(posts) == 1
    run_command()
    assert len(attempts) == 2 and notify.pending_keys(store, "a") == []


@pytest.mark.parametrize("command", ["start", "wait"])
def test_task_commands_keep_delivery_within_their_time_limit(project, monkeypatch, command):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from sousbot import taskcmd

    _, posts = notifications(project, monkeypatch)
    write_tasks(project, [simple_task("a")])
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {"status": "stopped", "step": "review", "reason": "STOP"})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    monkeypatch.setattr(github, "task_pr_state", lambda *args: ("none", None))
    monkeypatch.setattr(notify, "COMMAND_S", 1)

    def hanging_github(*args, deadline=None, **kwargs):
        # What gh_api does when GitHub does not answer: stop gh at the deadline.
        assert deadline is not None, "delivery from a task command needs a deadline"
        time.sleep(max(0.0, deadline - time.monotonic()))
        raise github.GitHubError("timed out")

    monkeypatch.setattr(github, "comment_bodies", hanging_github)
    monkeypatch.setattr(github, "comment", hanging_github)

    def run_command():
        started = time.monotonic()
        if command == "start":
            start_task(project, path, "a", spawn=lambda ctx: pytest.fail("no runner is started"))
        else:
            taskcmd.wait_task(project, "a", timeout_s=1)
        assert time.monotonic() - started < 3

    run_command()  # GitHub hangs
    held, release = Event(), Event()

    def hold_lock():
        with store._lock(store.path / "notify.lock"):
            held.set()
            assert release.wait(40), "test did not release the notification lock"

    with ThreadPoolExecutor(max_workers=1) as pool:
        holder = pool.submit(hold_lock)
        try:
            assert held.wait(5)
            run_command()  # another process is delivering
        finally:
            release.set()
        holder.result()
    assert posts == [] and notify.pending_keys(store, "a") == ["brake-0"]


@pytest.mark.parametrize("brake", ["stop_file", "budget"])
def test_refused_first_start_leaves_no_progress(project, fake_gh, monkeypatch, brake):
    _, posts = notifications(project, monkeypatch)
    from sousbot.state import atomic_write_json

    atomic_write_json(project / ".sousbot/start-checks/0001.json", {
        "format": 1, "project": "owner/repo", "brief": "0001",
        "passed_at": "2026-12-01T00:00:00Z", "notes": [], "drops": [],
    })
    monkeypatch.setattr(github, "task_pr_state", lambda *args: ("none", None))
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    if brake == "stop_file":
        write_tasks(project, [simple_task("a")])
        (project / "STOP").touch()
    else:
        write_tasks(project, [simple_task("a")], budget=1)
        store.append_log({"type": "worker_run", "task": "other"})
    refused = start_task(project, path, "a", spawn=lambda ctx: pytest.fail("a refused start spawns nothing"))
    assert refused.code == 1 and refused.message.startswith("refused:")
    assert store.task_state("a") is None, "a refused first start writes no task record"
    assert len(posts) == 1, "the brake is posted by the same command"
    # A record without a status, as an earlier build of this PR left, is not progress either.
    store.update_task("a", tasks_file=str(path))
    if brake == "stop_file":
        (project / "STOP").unlink()
    else:
        write_tasks(project, [simple_task("a")], budget=2)
    spawned = []
    outcome = start_task(project, path, "a", spawn=lambda ctx: spawned.append(ctx.task.id) or 42)
    assert outcome.code == 0 and "started on" in outcome.message and spawned == ["a"]
    assert store.task_state("a")["step"] == "setup"


def test_wait_delivers_a_brake_recorded_while_it_polls(tmp_path, monkeypatch):
    import os
    import threading
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "running", "step": "build", "pid": os.getpid()})
    monkeypatch.setattr(taskcmd, "find_store_for_task", lambda *args: store)

    def brake_then_runner_dies():
        # The runner records the brake and ends before it could post it.
        store.append_log({"type": "brake", "task": "a", "reason": "worker-run budget used up"})
        store.update_task("a", status="stopped", brake="budget", reason="worker-run budget used up")

    timer = threading.Timer(0.5, brake_then_runner_dies)
    timer.start()
    try:
        result = taskcmd.wait_task(tmp_path, "a", timeout_s=10)
    finally:
        timer.join()
    assert result["status"] == "stopped" and "undelivered" not in result
    assert sum("worker-run budget used up" in body for body in posts) == 1


def test_owner_question_is_still_delivered_after_the_task_leaves_the_pause(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "since": iso(now())}})
    original_post = github.comment
    monkeypatch.setattr(github, "comment", offline)
    owner = apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                                       "options": ["Keep", "Remove"], "recommended": "Keep"})
    key = f"owner-a-{owner['needs']['since']}"
    apply_decision(store, "a", {"decision": "stop", "reason": "Owner cancelled"})
    assert notify.pending_keys(store, "a") == [key, "stop-0"], "the stop is posted too, after it"
    monkeypatch.setattr(github, "comment", original_post)
    assert notify.retry_before_exit(store, sleep=lambda s: pytest.fail("delivered on the first try")) == []
    assert len(posts) == 2 and "Keep exports?" in posts[0] and "a: stopped: " in posts[1]
    assert notify.pending_keys(store, "a") == []
    assert store.task_state("a")["status"] == "stopped"


def test_stops_and_failures_are_posted_once(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "stop", "task": "a", "reason": "PR open, ready for your review",
                      "notify": True, "at": iso(now())})
    store.append_log({"type": "failed", "task": "b", "error": "push: rejected", "notify": True, "at": iso(now())})
    notify.sync(store)
    notify.sync(store)
    assert sum("a: stopped: PR open, ready for your review" in body for body in posts) == 1
    assert sum("b: failed: push: rejected" in body for body in posts) == 1


def test_stops_from_an_older_run_log_are_not_replayed(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "stop", "task": "a", "reason": "old stop", "at": iso(now())})
    notify.sync(store)
    assert posts == []


def test_planner_stop_is_posted(tmp_path, monkeypatch):
    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "since": iso(now()), "detail": "x", "findings": []}})
    apply_decision(store, "a", {"decision": "stop", "reason": "wrong approach"})
    assert any("a: stopped: stopped by the planner: wrong approach" in body for body in posts)
