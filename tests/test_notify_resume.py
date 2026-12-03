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
    monkeypatch.setattr(github, "comment_bodies", lambda *args: posts[:])
    monkeypatch.setattr(github, "comment", lambda slug, number, body: posts.append(body))
    return RunStore(tmp_path, "test"), posts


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
    spawn = lambda ctx: spawned.append(ctx.task.id) or 42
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


def test_reminder_watcher_posts_without_a_wait_command(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    clock = now().replace(microsecond=0)
    state = store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "triage", "detail": "Review", "since": iso(clock)}})
    ctx = SimpleNamespace(store=store, config=SimpleNamespace(map_issue=1))
    monkeypatch.setattr(taskcmd, "load_context", lambda *args: ctx)
    monkeypatch.setattr(taskcmd, "make_engine", lambda ctx: SimpleNamespace(run=lambda: state))
    monkeypatch.setattr(taskcmd, "now", lambda: clock)

    def advance(seconds):
        nonlocal clock
        clock += timedelta(minutes=30)

    monkeypatch.setattr(taskcmd.time, "sleep", advance)
    monkeypatch.setattr(notify, "now", lambda: clock)
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a", watch_planner=True) == 0
    assert sum("waiting for the planner" in body for body in posts) == 1


def test_concurrent_notifications_do_not_deliver_the_same_brake_twice(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import time

    store, posts = notifications(tmp_path, monkeypatch)
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})

    def post(slug, number, body):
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
        apply_decision(store, "a", {"decision": "retry"})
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


@pytest.mark.parametrize("failed_post", ["waiting for the planner", "Keep exports?"])
def test_watcher_retries_failed_notification_until_delivered(tmp_path, monkeypatch, failed_post):
    from types import SimpleNamespace
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    clock = now().replace(microsecond=0)
    since = iso(clock - timedelta(minutes=30))
    state = store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "owner", "detail": "Keep exports?", "options": ["Keep", "Remove"],
                  "recommended": "Keep", "since": since}})
    ctx = SimpleNamespace(store=store, config=SimpleNamespace(map_issue=1))
    monkeypatch.setattr(taskcmd, "load_context", lambda *args: ctx)
    monkeypatch.setattr(taskcmd, "make_engine", lambda ctx: SimpleNamespace(run=lambda: state))
    monkeypatch.setattr(notify, "now", lambda: clock)
    attempts = []

    def post(slug, number, body):
        attempts.append(body)
        if failed_post in body and sum(failed_post in b for b in attempts) == 1:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    polls = []

    def poll(seconds):
        polls.append(seconds)
        assert len(polls) == 1, "watcher must exit after delivery"

    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(taskcmd.time, "sleep", poll)
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a", watch_planner=True) == 0
    assert len(polls) == 1
    assert sum(failed_post in b for b in attempts) == 2
    assert sum("Keep exports?" in b for b in posts) == 1
    assert sum("waiting for the planner" in b for b in posts) == 1
    assert {r["key"] for r in store.read_log() if r.get("type") == "notification"} == {
        f"owner-a-{since}", f"waiting-a-{since}"}


@pytest.mark.parametrize("status", ["stopped", "failed", "done", "needs_planner"])
def test_background_notifier_retries_brake_then_exits(tmp_path, monkeypatch, status):
    from types import SimpleNamespace
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    state = store.replace_task("a", {"status": status, "step": "review"})
    store.append_log({"type": "brake", "task": "a", "reason": "budget exhausted"})
    # Another task's undelivered reminder must not keep this notifier alive.
    store.replace_task("b", {"status": "needs_planner", "needs": {"since": iso(now())}})
    monkeypatch.setattr(taskcmd, "load_context", lambda *args: SimpleNamespace(store=store))
    monkeypatch.setattr(taskcmd, "make_engine", lambda ctx: SimpleNamespace(run=lambda: state))
    attempts = []
    polls = []

    def post(slug, number, body):
        attempts.append(body)
        if len(attempts) == 1:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    def poll(seconds):
        polls.append(seconds)
        assert len(polls) == 1, "notifier must exit after delivery"

    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(taskcmd.time, "sleep", poll)
    expected = 1 if status == "failed" else 0
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a", watch_planner=True) == expected
    assert len(attempts) == 2 and len(posts) == 1 and len(polls) == 1
    assert store.task_state("a")["status"] == status
    assert notify.pending_keys(store, "a") == []


def test_owner_decision_restarts_exited_watcher(tmp_path, monkeypatch):
    import argparse
    import os
    from types import SimpleNamespace
    from sousbot import cli, taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    clock = now().replace(microsecond=0)
    monkeypatch.setattr(notify, "now", lambda: clock)
    store.replace_task("a", {"status": "needs_planner", "step": "review", "tasks_file": "tasks",
        "needs": {"kind": "triage", "detail": "Review", "since": iso(clock - timedelta(minutes=30))}})
    taskcmd.watch_notifications(store, "a")
    assert len(posts) == 1 and store.task_state("a")["notifier_pid"] is None
    clock += timedelta(seconds=1)
    monkeypatch.setattr(cli, "find_repo_root", lambda cwd: tmp_path)
    monkeypatch.setattr(cli, "find_store_for_task", lambda *args: store)
    monkeypatch.setattr(cli, "read_json", lambda path: {
        "decision": "owner", "question": "Keep exports?",
        "options": ["Keep", "Remove"], "recommended": "Keep"})
    attempts = []

    def post(slug, number, body):
        attempts.append(body)
        if len(attempts) == 1:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    spawned = []
    monkeypatch.setattr(github, "comment", post)
    monkeypatch.setattr(taskcmd, "spawn_detached", lambda *args: spawned.append(args) or os.getpid())
    assert cli.cmd_task_decide(argparse.Namespace(id="a", file=tmp_path / "decision", no_continue=False)) == 0
    assert len(spawned) == 1 and spawned[0][0][-1] == "--notify-only"
    taskcmd.ensure_notifier(store, "a")
    assert len(spawned) == 1, "a live notifier must be reused"
    monkeypatch.setattr(taskcmd, "load_context", lambda *args: SimpleNamespace(store=store))
    monkeypatch.setattr(taskcmd, "make_engine", lambda ctx: pytest.fail("notifier must not advance task"))
    polls = []

    def poll(seconds):
        nonlocal clock
        assert sum("Keep exports?" in body for body in posts) == 1
        polls.append(seconds)
        assert len(polls) == 1
        clock += timedelta(minutes=30)

    monkeypatch.setattr(taskcmd.time, "sleep", poll)
    assert taskcmd.run_task(tmp_path, tmp_path / "tasks", "a", notify_only=True) == 0
    assert sum("Keep exports?" in body for body in attempts) == 2
    assert sum("Keep exports?" in body for body in posts) == 1
    assert sum("waiting for the planner" in body for body in posts) == 2
    assert len(polls) == 1


def test_budget_resume_while_notifier_is_alive(project, fake_gh):
    import os
    from sousbot import taskcmd

    write_tasks(project, [simple_task("a")], budget=2)
    store = RunStore.for_brief(project, "0001")
    store.append_log({"type": "worker_run", "task": "a"})
    store.replace_task("a", {"status": "stopped", "step": "review", "resume_step": "review",
                             "brake": "budget", "pid": os.getpid(), "notifier_pid": os.getpid()})
    path = project / "docs/briefs/0001-tasks.json"
    assert start_task(project, path, "a", spawn=lambda ctx: 42).code == 0
    assert store.task_state("a")["status"] == "running"
    # Until the new runner records its PID, the old notifier is still not a runner.
    assert not taskcmd.runner_alive(store.task_state("a"))
    assert start_task(project, path, "a", spawn=lambda ctx: 43).code == 0


def test_notifier_abandons_undelivered_keys_after_24_hours(tmp_path, monkeypatch):
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "stopped"})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    monkeypatch.setattr(github, "comment", lambda *args: (_ for _ in ()).throw(github.GitHubError("offline")))
    elapsed = 0
    monkeypatch.setattr(taskcmd.time, "monotonic", lambda: elapsed)

    def poll(seconds):
        nonlocal elapsed
        elapsed += 24 * 60 * 60

    monkeypatch.setattr(taskcmd.time, "sleep", poll)
    taskcmd.watch_notifications(store, "a")
    abandoned = [r for r in store.read_log() if r.get("type") == "notification_abandoned"]
    assert elapsed == 86400 and len(abandoned) == 1
    assert abandoned[0]["task"] == "a" and abandoned[0]["keys"] == ["brake-0"]
    assert posts == [] and store.task_state("a")["notifier_pid"] is None


@pytest.mark.parametrize("command", ["start", "wait"])
def test_planner_commands_retry_pending_delivery(project, fake_gh, monkeypatch, command):
    import os
    from sousbot import taskcmd

    store, posts = notifications(project, monkeypatch)
    write_tasks(project, [simple_task("a")])
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {"status": "needs_planner", "needs": {},
                             "tasks_file": str(project / "docs/briefs/0001-tasks.json")})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    attempts = []

    def post(slug, number, body):
        attempts.append(body)
        if len(attempts) == 1:
            raise github.GitHubError("offline")
        posts.append(body)

    monkeypatch.setattr(github, "comment", post)
    # Keep fake GitHub's PR lookup separate from notification calls.
    monkeypatch.setattr(github, "task_pr_state", lambda *args: ("none", None))
    spawned = []
    monkeypatch.setattr(taskcmd, "spawn_detached", lambda *args: spawned.append(args) or os.getpid())
    notify.sync(store)
    for _ in range(2):
        if command == "start":
            taskcmd.start_task(project, project / "docs/briefs/0001-tasks.json", "a")
        else:
            taskcmd.wait_task(project, "a", timeout_s=0)
    assert len(spawned) == 1 and spawned[0][0][-1] == "--notify-only"
    assert len(attempts) == 1 and posts == [], "planner commands must only schedule delivery"
    taskcmd.watch_notifications(store, "a")
    assert len(attempts) == 2 and len(posts) == 1


@pytest.mark.parametrize("command", ["start", "wait"])
@pytest.mark.parametrize("status", ["stopped", "needs_planner", "running", "done", "failed"])
def test_planner_commands_do_not_wait_for_notification_delivery(
    project, monkeypatch, command, status,
):
    import os
    import time
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from sousbot import taskcmd

    _, posts = notifications(project, monkeypatch)
    write_tasks(project, [simple_task("a")])
    path = project / "docs/briefs/0001-tasks.json"
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {"status": status, "step": "review", "tasks_file": str(path),
                             "pid": os.getppid()})
    store.append_log({"type": "brake", "task": "a", "reason": "STOP"})
    monkeypatch.setattr(github, "task_pr_state", lambda *args: ("none", None))
    calls = []

    def slow_github(*args):
        calls.append(args)
        time.sleep(5.1)
        return []

    monkeypatch.setattr(github, "comment_bodies", slow_github)
    monkeypatch.setattr(github, "comment", slow_github)
    spawned = []
    monkeypatch.setattr(taskcmd, "spawn_detached", lambda *args: spawned.append(args) or os.getpid())
    held, release = Event(), Event()

    def hold_lock():
        with store._lock(store.path / "notify.lock"):
            held.set()
            assert release.wait(40), "test did not release notification lock"

    def run_command():
        started = time.monotonic()
        if command == "start":
            taskcmd.start_task(project, path, "a", spawn=lambda ctx: pytest.fail("no task runner needed"))
        else:
            taskcmd.wait_task(project, "a", timeout_s=0)
        assert time.monotonic() - started < 5

    with ThreadPoolExecutor(max_workers=1) as pool:
        holder = pool.submit(hold_lock)
        try:
            assert held.wait(5)
            run_command()
        finally:
            release.set()
        holder.result()
    # Also test slow delivery without lock contention masking the GitHub call.
    run_command()
    assert len(spawned) == 1 and spawned[0][0][-1] == "--notify-only"
    assert calls == [] and posts == []
    assert notify.pending_keys(store, "a") == ["brake-0"]


def test_initial_start_brake_schedules_delivery(project, monkeypatch):
    import os
    from sousbot import taskcmd

    _, posts = notifications(project, monkeypatch)
    write_tasks(project, [simple_task("a")])
    path = project / "docs/briefs/0001-tasks.json"
    (project / "STOP").touch()
    spawned = []
    monkeypatch.setattr(taskcmd, "spawn_detached", lambda *args: spawned.append(args) or os.getpid())
    outcome = taskcmd.start_task(project, path, "a")
    assert outcome.code == 1 and "STOP" in outcome.message
    assert len(spawned) == 1 and str(path) in spawned[0][0]
    assert posts == []
    store = RunStore.for_brief(project, "0001")
    assert store.task_state("a")["tasks_file"] == str(path)
    taskcmd.watch_notifications(store, "a")
    assert len(posts) == 1 and "STOP" in posts[0]


def test_fourth_fix_failed_brake_post_restarts_notifier(tmp_path, monkeypatch):
    import argparse
    import os
    from sousbot import cli, taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    since = iso(now() - timedelta(minutes=30, seconds=1))
    store.replace_task("a", {"status": "needs_planner", "step": "review", "fix_round": 3,
        "tasks_file": "tasks", "needs": {"kind": "triage", "since": since, "findings": []}})
    taskcmd.watch_notifications(store, "a")
    assert len(posts) == 1 and store.task_state("a")["notifier_pid"] is None
    monkeypatch.setattr(cli, "find_repo_root", lambda cwd: tmp_path)
    monkeypatch.setattr(cli, "find_store_for_task", lambda *args: store)
    monkeypatch.setattr(cli, "read_json", lambda path: {"decision": "fix"})
    attempts = []

    def post(slug, number, body):
        attempts.append(body)
        if len(attempts) <= 2:
            raise github.GitHubError("temporary outage")
        posts.append(body)

    monkeypatch.setattr(github, "comment", post)
    spawned = []
    monkeypatch.setattr(taskcmd, "spawn_detached", lambda *args: spawned.append(args) or os.getpid())
    assert cli.cmd_task_decide(argparse.Namespace(id="a", file=tmp_path / "decision", no_continue=False)) == 0
    assert store.task_state("a")["status"] == "stopped"
    assert len(spawned) == 1 and spawned[0][0][-1] == "--notify-only"
    assert notify.pending_keys(store, "a") == ["brake-0"]
    polls = []
    monkeypatch.setattr(taskcmd.time, "sleep", lambda seconds: polls.append(seconds))
    taskcmd.watch_notifications(store, "a")
    notify.sync(store)
    assert len(polls) == 1 and len(attempts) == 3
    assert sum("fix round 4 refused" in body for body in posts) == 1
    assert notify.pending_keys(store, "a") == []


def test_notifier_delivers_owner_question_after_task_leaves_pause(tmp_path, monkeypatch):
    from sousbot import taskcmd

    store, posts = notifications(tmp_path, monkeypatch)
    store.replace_task("a", {"status": "needs_planner", "step": "review",
        "needs": {"kind": "ruling", "since": iso(now())}})
    original_post = github.comment
    monkeypatch.setattr(github, "comment", lambda *args: (_ for _ in ()).throw(github.GitHubError("offline")))
    owner = apply_decision(store, "a", {"decision": "owner", "question": "Keep exports?",
                                       "options": ["Keep", "Remove"], "recommended": "Keep"})
    key = f"owner-a-{owner['needs']['since']}"
    apply_decision(store, "a", {"decision": "stop", "reason": "Owner cancelled"})
    assert notify.pending_keys(store, "a") == [key]
    monkeypatch.setattr(github, "comment", original_post)
    monkeypatch.setattr(taskcmd.time, "sleep", lambda seconds: pytest.fail("delivery must finish on first poll"))
    taskcmd.watch_notifications(store, "a")
    assert len(posts) == 1 and "Keep exports?" in posts[0]
    assert notify.pending_keys(store, "a") == []
    assert store.task_state("a")["status"] == "stopped"
