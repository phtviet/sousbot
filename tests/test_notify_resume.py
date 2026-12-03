from datetime import timedelta

from sousbot import github, notify
from sousbot.engine import apply_decision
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
