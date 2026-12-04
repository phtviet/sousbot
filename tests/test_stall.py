import json
from datetime import timedelta

from sousbot.stall import StallWatch
from sousbot.state import now


def event(path, kind, command=None, item_id="c"):
    data = {"type": kind}
    if command is not None:
        data["item"] = {"id": item_id, "type": "command_execution", "command": command}
    with path.open("a") as handle:
        handle.write(json.dumps(data) + "\n")


def test_silence_and_no_events(tmp_path):
    start = now()
    path = tmp_path / "events"
    watch = StallWatch(path, start)
    assert watch.check(start + timedelta(seconds=599)) is None
    stalled = watch.check(start + timedelta(seconds=600))
    assert stalled["elapsed_s"] == 600
    assert stalled["last_event"] is None
    assert "likely stall" in stalled["detail"]
    event(path, "turn.started")
    assert watch.check(start + timedelta(seconds=601)) is None
    assert watch.check(start + timedelta(seconds=1201))["last_event"] == "turn.started"


def test_command_limit_survives_new_events_and_updates(tmp_path):
    start = now()
    path = tmp_path / "events"
    watch = StallWatch(path, start)
    event(path, "item.started", "pytest")
    assert watch.check(start) is None
    event(path, "item.updated", "pytest")
    assert watch.check(start + timedelta(seconds=1800)) is None
    event(path, "turn.started")
    stalled = watch.check(start + timedelta(seconds=1801))
    assert stalled["elapsed_s"] == 1801
    assert stalled["command"] == "pytest"
    event(path, "item.completed", "pytest")
    assert watch.check(start + timedelta(seconds=1802)) is None


def test_stall_yields_and_retry_starts_a_fresh_worker(repo, fake_codex, monkeypatch):
    from sousbot.engine import apply_decision
    from test_engine import make_engine, PASS

    fake_codex.set({"builder": [{"silent": True, "sleep": 60}, PASS], "reviewer": [{}]})
    engine = make_engine(repo)
    check = StallWatch.check
    ticks = 0

    def advance(watch, moment):
        nonlocal ticks
        if not fake_codex.calls("builder"):
            return check(watch, moment)
        ticks += 1
        return check(watch, moment + timedelta(seconds=601 * ticks))

    monkeypatch.setattr(StallWatch, "check", advance)
    state = engine.run()
    assert state["status"] == "needs_planner" and state["needs"]["kind"] == "stall"
    assert "likely stall" in state["needs"]["detail"]
    assert state["needs"]["elapsed_s"] >= 600 and state["worker_pid"] is None
    assert engine.store.worker_runs_used() == 1
    monkeypatch.setattr(StallWatch, "check", check)
    apply_decision(engine.store, "t1", {"decision": "retry"})
    state = engine.run()
    assert state["step"] == "push"
    assert len(fake_codex.calls("builder")) == 2
