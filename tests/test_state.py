import json
import os
from datetime import timedelta
from pathlib import Path

import pytest

from sousbot import state as state_module
from sousbot.state import RunStore, atomic_write_json, now, parse_iso, worker_run_record


def test_outbox_id_is_created_once_and_kept_across_reload(tmp_path):
    from uuid import UUID

    store = RunStore(tmp_path, "test")
    assert not store.state_path.exists()
    outbox_id = store.outbox_id()
    assert UUID(outbox_id).version == 4
    assert json.loads(store.state_path.read_text())["outbox_id"] == outbox_id
    reloaded = RunStore(tmp_path, "test")
    reloaded.update_task("a", step="build")
    reloaded.replace_task("b", {"step": "review"})
    assert reloaded.outbox_id() == outbox_id
    assert RunStore(tmp_path / "other", "test").outbox_id() != outbox_id


def test_concurrent_first_use_keeps_one_outbox_id(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: RunStore(tmp_path, "test").outbox_id(), range(8)))
    assert len(set(ids)) == 1
    assert RunStore(tmp_path, "test").outbox_id() == ids[0]


@pytest.mark.parametrize("lock_name", ["state.lock", "state.lock.break"])
def test_outbox_id_retries_a_windows_lock_sharing_error(tmp_path, monkeypatch, lock_name):
    store = RunStore(tmp_path, "test")
    original_open = os.open
    attempts = 0

    def sharing_error_once(path, flags, *args, **kwargs):
        nonlocal attempts
        if lock_name == "state.lock.break" and path == store.path / "state.lock" and attempts == 0:
            raise FileExistsError("another writer holds the lock")
        if path == store.path / lock_name:
            attempts += 1
            if attempts == 1:
                raise PermissionError("lock deletion still pending")
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(state_module.os, "open", sharing_error_once)
    outbox_id = store.outbox_id()
    assert store.read_state()["outbox_id"] == outbox_id


def test_run_folder_layout(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.ensure()
    assert store.path == tmp_path / ".sousbot" / "runs" / "brief-0001"
    for name in ("handoffs", "workers", "decisions"):
        assert (store.path / name).is_dir()


def test_update_task_keeps_other_fields(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.update_task("t1", step="build", fix_round=0)
    store.update_task("t1", step="recheck")
    store.update_task("t2", step="build")
    task = store.task_state("t1")
    assert task is not None
    assert task["step"] == "recheck" and task["fix_round"] == 0 and task["task"] == "t1"
    data = json.loads(store.state_path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert set(data["tasks"]) == {"t1", "t2"}
    assert store.task_state("missing") is None


def test_atomic_write_leaves_no_temporary_file(tmp_path: Path) -> None:
    target = tmp_path / "state.json"
    atomic_write_json(target, {"a": 1})
    atomic_write_json(target, {"a": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2}
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_crash_mid_write_leaves_a_readable_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.update_task("t1", step="build")

    def crash(*args: object) -> None:
        raise KeyboardInterrupt("crash before the rename")

    monkeypatch.setattr(state_module.os, "replace", crash)
    with pytest.raises(KeyboardInterrupt):
        store.update_task("t1", step="review")
    monkeypatch.undo()

    task = store.task_state("t1")
    assert task is not None and task["step"] == "build"
    store.update_task("t1", step="review")  # the lock was released
    assert store.task_state("t1")["step"] == "review"


def test_torn_temporary_file_is_ignored(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.update_task("t1", step="build")
    (store.path / f".state.json.{os.getpid() + 1}.tmp").write_text('{"tasks": {"t1": {"st', encoding="utf-8")
    assert store.task_state("t1")["step"] == "build"


def test_stale_lock_is_broken(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.ensure()
    lock = store.path / "state.lock"
    lock.write_text("99999", encoding="utf-8")
    old = lock.stat().st_mtime - state_module.LOCK_STALE_SECONDS - 5
    os.utime(lock, (old, old))
    store.update_task("t1", step="build")
    assert not lock.exists()


def test_worker_run_record_fields() -> None:
    start = now().replace(microsecond=0)
    end = start + timedelta(seconds=90.04)
    record = worker_run_record(
        role="builder", task="t1", start=start, end=end, turns=3,
        input_tokens=1200, output_tokens=300, exit="ok", verified="yes",
    )
    assert record["type"] == "worker_run"
    assert record["duration_s"] == 90.0
    assert parse_iso(record["end"]) - parse_iso(record["start"]) == timedelta(seconds=90)
    assert set(record) == {
        "type", "role", "task", "start", "end", "duration_s", "turns",
        "input_tokens", "output_tokens", "exit", "verified",
        "planned_files", "actual_files",
    }
    assert record["planned_files"] == [] and record["actual_files"] == []


def test_worker_run_logs_planned_and_actual_files(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    planned = ["app.py", "tests/test_app.py"]
    actual = ["app.py", "extra.py"]
    record = worker_run_record(
        role="builder", task="t1", start=now(), end=now(), turns=1,
        input_tokens=1, output_tokens=1, exit="ok", verified="yes",
        planned_files=planned, actual_files=actual,
    )
    planned.append("later.py")
    actual.clear()
    store.append_log(record)
    store.write_summary()
    saved = store.read_log()[0]
    assert saved["task"] == "t1"
    assert saved["planned_files"] == ["app.py", "tests/test_app.py"]
    assert saved["actual_files"] == ["app.py", "extra.py"]


def test_run_log_counts_worker_runs_and_survives_a_cut_line(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    start = now()
    for role in ("builder", "reviewer"):
        store.append_log(worker_run_record(
            role=role, task="t1", start=start, end=start, turns=1,
            input_tokens=1, output_tokens=1, exit="ok", verified="n/a",
        ))
    store.append_log({"type": "note", "text": "not a worker run"})
    with open(store.log_path, "a", encoding="utf-8") as handle:
        handle.write('{"type": "worker_run", "ro')
    assert store.worker_runs_used() == 2
    assert len(store.read_log()) == 3


def test_record_after_a_torn_line_is_kept(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.append_log({"type": "worker_run", "n": 1})
    with open(store.log_path, "a", encoding="utf-8") as handle:
        handle.write('{"type": "worker_run", "n"')
    store.append_log({"type": "worker_run", "n": 3})
    assert [r["n"] for r in store.read_log()] == [1, 3]
    assert store.worker_runs_used() == 2


def test_cut_multibyte_character_does_not_hide_earlier_records(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.append_log({"type": "worker_run", "note": "café"})
    with open(store.log_path, "ab") as handle:
        handle.write('{"type": "worker_run", "note": "caf'.encode() + "é".encode()[:1])
    assert store.worker_runs_used() == 1
    store.append_log({"type": "worker_run", "note": "après"})
    assert [r["note"] for r in store.read_log()] == ["café", "après"]


def test_unicode_line_separators_stay_inside_a_record(tmp_path: Path) -> None:
    store = RunStore.for_brief(tmp_path, "0001")
    store.append_log({"type": "worker_run", "exit": "error: first\u2028second\u0085third\u2029"})
    assert store.read_log() == [
        {"type": "worker_run", "exit": "error: first\u2028second\u0085third\u2029"}
    ]
    assert store.worker_runs_used() == 1


def test_slow_breaker_does_not_remove_a_fresh_lock(tmp_path: Path) -> None:
    """A breaker that judged the old lock stale must not remove the next writer's lock."""
    store = RunStore.for_brief(tmp_path, "0001")
    store.ensure()
    lock = store.path / "state.lock"
    lock.write_text("123")  # a fresh lock, held by a live writer
    store._break_stale_lock()  # re-checks the age under the breaker lock
    assert lock.exists()
    old = lock.stat().st_mtime - state_module.LOCK_STALE_SECONDS - 5
    os.utime(lock, (old, old))
    (store.path / "state.lock.break").write_text("")  # another breaker is at work
    store._break_stale_lock()
    assert lock.exists()
    (store.path / "state.lock.break").unlink()
    store._break_stale_lock()
    assert not lock.exists()
