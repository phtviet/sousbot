"""Engine usage limit contract, version 1. Waiting advances a test clock."""
from datetime import datetime, timedelta, timezone

import pytest

from sousbot import engine as module, gitops, worker as workers
from sousbot.engine import resume_after_brake
from sousbot.state import iso
from test_engine import make_engine, worker_records

START = datetime(2026, 12, 30, 4, tzinfo=timezone.utc)


@pytest.fixture
def status_project(repo, fake_gh, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / "AGENTS.md").write_text("map-issue: 1\n", encoding="utf-8")
    fake_gh.set({"contents": {"docs/briefs/0013-view.md": "Status: Building\n"}})
    return repo, fake_gh


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        moment = START
        waits = []

        def sleep(self, seconds):
            assert 0 < seconds <= 5
            self.waits.append(seconds)
            self.moment += timedelta(seconds=seconds)

    clock = Clock()
    monkeypatch.setattr(module, "now", lambda: clock.moment)
    monkeypatch.setattr(workers, "now", lambda: clock.moment)
    import sousbot.codex_limit as reader
    monkeypatch.setattr(workers, "read_limit", lambda messages, end: reader.read_limit(
        messages, end, lambda value: value.replace(tzinfo=timezone.utc)))
    # Patch engine's time reference only, leaving subprocess polling alone.
    monkeypatch.setattr(module, "time", type("Time", (), {"sleep": clock.sleep}))
    return clock


def limited(time="4:01 AM"):
    return {"exit_code": 1, "write": {"loose.txt": "drop"}, "events": [
        {"type": "turn.failed", "error": {"message": f"Quota exceeded Try again at {time}."}}]}


def role_engine(repo, role):
    engine = make_engine(repo)
    # Exercise the common worker path without unrelated rechecks or PR writes.
    def step(state):
        ran = engine.run_worker(state, role, "Role: " + role)
        if ran and ran[0] is not None:
            engine.update(status="done")
    engine.handlers["build"] = step
    engine.worker.poll_seconds = 0
    return engine


@pytest.mark.parametrize("role", ["builder", "fixer", "reviewer"])
@pytest.mark.parametrize("attempt", [0, 1])
def test_two_retries_restore_attempt_and_count_runs(repo, fake_codex, clock, monkeypatch, role, attempt):
    engine = make_engine(repo)
    engine.worker.poll_seconds = 0
    engine.handlers["recheck"] = lambda state: engine.update(status="done")
    engine.handlers["push"] = lambda state: engine.update(status="done")
    engine.update(step={"builder": "build", "fixer": "fix", "reviewer": "review"}[role])
    initial_failure = [{"exit_code": 1}] if attempt else []
    fake_codex.set({role: initial_failure + [limited(), limited("4:03 AM"), {}]})
    state = engine.run()
    assert state["status"] == "done"
    report_attempt = (engine.load_handoff(state["reviewed_handoff"])["attempt"] if role == "reviewer"
                      else state["pending"]["attempt"])
    assert report_attempt == attempt + 1
    assert state["usage_limit_retries"] == 2
    assert state.get("usage_limit") is None
    assert clock.moment == START + timedelta(minutes=4)
    records = worker_records(engine)
    if state.get("pending_record"):
        records.append(state["pending_record"])
    assert [r["exit"] for r in records] == (["exit code 1"] if attempt else []) + [
        "usage limit", "usage limit", "ok"]
    assert module.worker_runs_counted(engine.store) == 3 + attempt
    assert not (engine.worktree / "loose.txt").exists()


@pytest.mark.parametrize("time", ["Try again later", "11:00 AM", "4:01 AM"])
def test_limit_stops_keep_commits_and_resume(repo, fake_codex, clock, monkeypatch, time):
    import sousbot.codex_limit as reader
    monkeypatch.setattr(workers, "read_limit", lambda messages, end: reader.read_limit(
        messages, end, lambda value: value.replace(tzinfo=timezone.utc)))
    engine = role_engine(repo, "builder")
    (engine.worktree / "kept.txt").write_text("keep", encoding="utf-8")
    gitops.commit_all(engine.worktree, "keep finished work")
    head = gitops.head_sha(engine.worktree)
    response = limited(time)
    response["spawn"] = ["git", "-C", str(engine.worktree), "-c", "commit.gpgsign=false",
                         "commit", "--allow-empty", "-qm", "worker finished a piece"]
    if time == "Try again later":
        response["events"][0]["error"]["message"] = "Quota exceeded Try again later."
    fake_codex.set({"builder": [response] * 3})
    state = engine.run()
    assert state["brake"] == "usage_limit"
    assert "Quota exceeded" in state["reason"]
    assert len(worker_records(engine)) == (3 if time == "4:01 AM" else 1)
    if time != "Try again later":
        assert ("2026-12-30T04:01:00Z" if time == "4:01 AM" else "2026-12-30T11:00:00Z") in state["reason"]
    assert state.get("usage_limit") is None
    kept_head = gitops.head_sha(engine.worktree)
    assert kept_head != head
    assert gitops.git(engine.worktree, "merge-base", "--is-ancestor", head, kept_head).returncode == 0
    assert not (engine.worktree / "loose.txt").exists()
    state = resume_after_brake(engine.store, "t1")
    assert state["step"] == "build" and state["usage_limit_retries"] == 0
    assert gitops.head_sha(engine.worktree) == kept_head


@pytest.mark.parametrize("brake", ["budget", "stop_file"])
def test_other_brakes_keep_retries(repo, brake):
    engine = role_engine(repo, "builder")
    engine.update(status="stopped", brake=brake, resume_step="build", usage_limit_retries=2)
    assert resume_after_brake(engine.store, "t1")["usage_limit_retries"] == 2


def test_wait_survives_stop_and_restart(repo, fake_codex, clock, monkeypatch):
    engine = role_engine(repo, "builder")
    until = iso(START + timedelta(minutes=1))
    engine.update(usage_limit={"until": until, "retry": 1}, usage_limit_retries=1)
    def stop(seconds):
        clock.sleep(seconds)
        (repo / "STOP").write_text("stop", encoding="utf-8")
    monkeypatch.setattr(module, "time", type("Time", (), {"sleep": stop}))
    state = engine.run()
    assert state["brake"] == "stop_file" and clock.moment <= START + timedelta(seconds=5)
    assert state["usage_limit"]["until"] == until
    assert fake_codex.calls() == []
    (repo / "STOP").unlink()
    resume_after_brake(engine.store, "t1")
    monkeypatch.setattr(module, "time", type("Time", (), {"sleep": clock.sleep}))
    assert engine.run()["status"] == "done"
    assert clock.moment == START + timedelta(minutes=1)


@pytest.mark.parametrize("prior_limits", [0, 2])
def test_budget_after_limit_names_both(repo, fake_codex, clock, monkeypatch, prior_limits):
    engine = role_engine(repo, "builder")
    engine.update(usage_limit_retries=prior_limits)
    engine.tasks.worker_run_budget = 1
    fake_codex.set({"builder": [limited(), limited(), limited()]})
    state = engine.run()
    assert state["brake"] == "budget"
    assert "usage limit" in state["reason"] and "budget" in state["reason"]
    assert state["usage_limit_retries"] == prior_limits + 1
    assert state.get("usage_limit") is None
    assert not clock.waits
    assert len(worker_records(engine)) == 1

    engine.tasks.worker_run_budget = 10
    state = resume_after_brake(engine.store, "t1")
    assert state["usage_limit_retries"] == prior_limits + 1
    seen_waits = []

    def wait(seconds):
        waiting = engine.state()["usage_limit"]
        assert waiting["retry"] == 2
        from sousbot.taskcmd import usage_limit_text
        assert "; retry 2 of 2" in usage_limit_text(waiting)
        seen_waits.append(dict(waiting))
        clock.sleep(seconds)

    monkeypatch.setattr(module, "time", type("Time", (), {"sleep": wait}))
    state = engine.run()
    assert state["brake"] == "usage_limit"
    assert "usage limit" in state["reason"]
    assert state.get("usage_limit") is None
    assert state["usage_limit_retries"] == (3 if prior_limits == 0 else 4)
    assert len(worker_records(engine)) == (3 if prior_limits == 0 else 2)
    assert module.worker_runs_counted(engine.store) == len(worker_records(engine))
    if prior_limits == 0:
        assert seen_waits and all(wait == seen_waits[0] for wait in seen_waits)
        assert clock.moment == START + timedelta(minutes=2)
    else:
        assert not seen_waits and not clock.waits


def test_other_failure_never_waits(repo, fake_codex, clock):
    engine = role_engine(repo, "builder")
    fake_codex.set({"builder_default": {"exit_code": 1}})
    assert engine.run()["brake"] == "invalid_handoff"
    assert len(worker_records(engine)) == 2
    assert not clock.waits


def test_reset_just_passed_waits_one_minute(repo, fake_codex, clock):
    engine = role_engine(repo, "builder")
    fake_codex.set({"builder": [limited("3:59 AM"), {}]})
    assert engine.run()["status"] == "done"
    assert clock.moment == START + timedelta(minutes=1)


def test_dead_runner_restarts_with_same_wait(repo, fake_codex, clock):
    engine = role_engine(repo, "builder")
    waiting = {"until": iso(START + timedelta(seconds=17)), "retry": 2}
    engine.update(usage_limit=waiting, usage_limit_retries=2, pid=-1, runner="dead")
    assert engine.run()["status"] == "done"
    assert clock.moment == START + timedelta(seconds=17)
    assert len(fake_codex.calls()) == 1


@pytest.mark.parametrize("runner", ["alive", "dead", "stopped"])
@pytest.mark.parametrize("open_pr", [True, False])
def test_wait_and_status_display(status_project, capsys, monkeypatch, runner, open_pr):
    import json
    from sousbot import cli, status, taskcmd
    from test_status import task, pr, run
    root, fake = status_project
    alive = runner == "alive"
    monkeypatch.setattr(taskcmd, "pid_alive", lambda pid: alive)
    waiting = {"until": "2026-12-30T04:15:00Z", "retry": 2}
    extra = {}
    if runner == "stopped":
        (root / "STOP").write_text("stop", encoding="utf-8")
        extra = {"brake": "stop_file", "reason": "a STOP file exists at the repo root"}
    saved = task(root, fake, status="stopped" if runner == "stopped" else "running",
                 step="fix", pid=1234, usage_limit=waiting, **extra)
    saved_before = saved.read_text(encoding="utf-8")
    if open_pr:
        pr(fake)
    result = taskcmd.wait_task(root, "a", timeout_s=0)
    expected_status = {"alive": "running", "dead": "failed", "stopped": "stopped"}[runner]
    assert result["status"] == expected_status
    expected_wait = {"usage_limit": waiting} if alive else {}
    assert {k: v for k, v in json.loads(taskcmd.format_json(result)).items()
            if k == "usage_limit"} == expected_wait
    expected = taskcmd.usage_limit_text(waiting)
    assert "waiting for a usage limit until " in expected and "; retry 2 of 2" in expected
    assert (expected in taskcmd.format_report(result)) == alive
    assert ("waiting for a usage limit" in taskcmd.format_report(result)) == alive
    data = status.collect(root)
    assert data["tasks"][0]["status"] == expected_status
    assert {k: v for k, v in data["tasks"][0].items() if k == "usage_limit"} == expected_wait
    waiting_tasks = [item for item in data["waiting"] if item.get("kind") == "task"]
    assert bool(waiting_tasks) == (not alive)
    assert (expected in status.render(data)) == alive
    assert ("waiting for a usage limit" in status.render(data)) == alive
    code, output = run(capsys, "--json")
    assert code == 0
    assert {k: v for k, v in json.loads(output)["tasks"][0].items()
            if k == "usage_limit"} == expected_wait
    code, output = run(capsys)
    assert code == 0 and ("waiting for a usage limit" in output) == alive
    with pytest.raises(SystemExit) as result:
        cli.main(["task", "wait", "a", "--timeout", "0", "--json"])
    assert result.value.code == 0
    assert {k: v for k, v in json.loads(capsys.readouterr().out).items()
            if k == "usage_limit"} == expected_wait
    with pytest.raises(SystemExit) as result:
        cli.main(["task", "wait", "a", "--timeout", "0"])
    assert result.value.code == 0
    assert ("waiting for a usage limit" in capsys.readouterr().out) == alive
    assert saved.read_text(encoding="utf-8") == saved_before


@pytest.mark.parametrize("brake", [None, "stop_file", "usage_limit", "budget"])
@pytest.mark.parametrize("step", ["build", "fix", "review"])
def test_task_start_keeps_wait_and_commits(project, fake_gh, clock, monkeypatch, brake, step):
    from conftest import git, simple_task, write_tasks
    from sousbot import taskcmd
    path = write_tasks(project, [simple_task("a")])
    ctx = taskcmd.load_context(project, path, "a")
    git(project, "worktree", "add", "-q", "-b", ctx.branch, str(ctx.worktree))
    head = gitops.head_sha(ctx.worktree)
    waiting = {"until": iso(START + timedelta(minutes=2)), "retry": 2}
    if brake in ("usage_limit", "budget"):
        waiting = None
    ctx.store.replace_task("a", {"status": "stopped" if brake else "running", "step": step,
                                "resume_step": step, "brake": brake,
                                "usage_limit": waiting, "usage_limit_retries": 2, "pid": -1})
    monkeypatch.setattr(taskcmd, "pid_alive", lambda pid: False)
    outcome = taskcmd.start_task(project, path, "a", spawn=lambda ctx: 1234)
    assert outcome.code == 0
    state = ctx.store.task_state("a")
    assert state["usage_limit"] == waiting
    assert state["usage_limit_retries"] == (0 if brake == "usage_limit" else 2)
    assert state["step"] == step
    assert gitops.head_sha(ctx.worktree) == head


def test_fresh_cannot_cut_saved_wait_short(project, fake_gh, clock, monkeypatch):
    from conftest import simple_task, write_tasks
    from sousbot import taskcmd
    path = write_tasks(project, [simple_task("a")])
    ctx = taskcmd.load_context(project, path, "a")
    waiting = {"until": iso(START + timedelta(minutes=2)), "retry": 1}
    ctx.store.replace_task("a", {"status": "running", "step": "build", "pid": -1,
                                "usage_limit": waiting, "usage_limit_retries": 1})
    monkeypatch.setattr(taskcmd, "now", lambda: clock.moment)
    monkeypatch.setattr(taskcmd, "pid_alive", lambda pid: False)
    outcome = taskcmd.start_task(project, path, "a", fresh=True,
                                spawn=lambda ctx: pytest.fail("must not spawn"))
    assert outcome.code == 1 and "usage limit" in outcome.message
    assert ctx.store.task_state("a")["usage_limit"] == waiting


def test_wait_with_no_runner_id_needs_attention(status_project):
    from sousbot import status, taskcmd
    from test_status import task
    root, fake = status_project
    waiting = {"until": "2027-01-01T00:00:00Z", "retry": 1}
    task(root, fake, status="running", step="build", usage_limit=waiting)
    assert taskcmd.report("a", {"status": "running", "usage_limit": waiting})["status"] == "failed"
    assert any(item.get("task") == "a" for item in status.collect(root)["waiting"])
