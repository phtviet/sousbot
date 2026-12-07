"""Run folders, the atomic state file and the run log (R18, R19).

Layout, one run folder per brief on this machine:

    .sousbot/runs/<run-id>/
        state.json       progress of each task (step, round, status), written atomically
        run-log.jsonl    one record per worker run, then summary records
        handoffs/        one JSON and one markdown file per handoff
        workers/         Codex `--json` events and stderr of each worker run
        decisions/       the planner's decisions, as given to `sousbot task decide`

Only progress lives here. Whether a task is done, and the state of PRs, CI and
reviews, are always read from GitHub.
"""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

STATE_SCHEMA_VERSION = 1
LOCK_STALE_SECONDS = 60


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _replace_with_retries(source: Path, target: Path, attempts: int = 20) -> None:
    # On Windows a rename fails while another process has the target open.
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.1)


def atomic_write_json(path: Path, data: object) -> None:
    """Write JSON to a temporary file in the same folder, then rename it over `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        _replace_with_retries(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def read_json_file(path: Path, default: object = None) -> object:
    for attempt in range(5):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except PermissionError:
            time.sleep(0.1)
    return json.loads(path.read_text(encoding="utf-8"))


class RunStore:
    """One run folder: `<repo>/.sousbot/runs/<run-id>/`."""

    def __init__(self, repo_root: Path, run_id: str) -> None:
        self.repo_root = repo_root
        self.run_id = run_id
        self.path = repo_root / ".sousbot" / "runs" / run_id
        self.state_path = self.path / "state.json"
        self.log_path = self.path / "run-log.jsonl"
        self.handoffs_dir = self.path / "handoffs"
        self.workers_dir = self.path / "workers"
        self.decisions_dir = self.path / "decisions"
        self._lock_path = self.path / "state.lock"

    @classmethod
    def for_brief(cls, repo_root: Path, brief_number: str) -> "RunStore":
        return cls(repo_root, f"brief-{brief_number}")

    def ensure(self) -> None:
        for folder in (self.path, self.handoffs_dir, self.workers_dir, self.decisions_dir):
            folder.mkdir(parents=True, exist_ok=True)

    # state.json

    def outbox_id(self) -> str:
        """Return this local state's random notice identity, creating it once."""
        self.ensure()
        with self._lock():
            state = self.read_state()
            if "outbox_id" not in state:
                state["outbox_id"] = str(uuid4())
                atomic_write_json(self.state_path, state)
            return state["outbox_id"]

    def read_state(self) -> dict:
        data = read_json_file(self.state_path)
        if not isinstance(data, dict):
            return {"schema_version": STATE_SCHEMA_VERSION, "run_id": self.run_id, "tasks": {}}
        data.setdefault("tasks", {})
        return data

    def task_state(self, task_id: str) -> dict | None:
        task = self.read_state()["tasks"].get(task_id)
        return dict(task) if isinstance(task, dict) else None

    def update_task(self, task_id: str, **changes: object) -> dict:
        """Change some fields of one task's state and return the new task state."""
        self.ensure()
        with self._lock():
            state = self.read_state()
            task = dict(state["tasks"].get(task_id) or {"task": task_id})
            task.update(changes)
            task["updated_at"] = iso(now())
            state["tasks"][task_id] = task
            state["schema_version"] = STATE_SCHEMA_VERSION
            state["run_id"] = self.run_id
            atomic_write_json(self.state_path, state)
            return dict(task)

    def replace_task(self, task_id: str, task: dict) -> dict:
        """Replace one task's state completely."""
        self.ensure()
        with self._lock():
            state = self.read_state()
            task = dict(task, task=task_id, updated_at=iso(now()))
            state["tasks"][task_id] = task
            state["schema_version"] = STATE_SCHEMA_VERSION
            state["run_id"] = self.run_id
            atomic_write_json(self.state_path, state)
            return dict(task)

    @contextmanager
    def _lock(self, lock_path: Path | None = None, timeout_s: float = 30) -> Iterator[None]:
        lock_path = lock_path or self._lock_path
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except FileExistsError:
                self._break_stale_lock(lock_path)
                if time.monotonic() > deadline:
                    raise TimeoutError(f"state lock held: {lock_path}")
                time.sleep(0.05)
            except PermissionError:
                # Windows can deny creation while the previous lock is being deleted.
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.05)
        try:
            yield
        finally:
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass

    def _break_stale_lock(self, lock_path: Path | None = None) -> None:
        """Remove a lock left by a crashed writer, one breaker at a time.

        The age is checked again while holding the breaker lock, so a writer
        that just took a fresh lock never has it removed by a slower breaker.
        """
        lock_path = lock_path or self._lock_path
        breaker = lock_path.with_name(lock_path.name + ".break")
        try:
            fd = os.open(breaker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
        except PermissionError:
            return  # Windows is still deleting the previous breaker; retry the lock.
        except FileExistsError:
            try:
                if time.time() - breaker.stat().st_mtime > LOCK_STALE_SECONDS:
                    breaker.unlink()  # a breaker that crashed
            except FileNotFoundError:
                pass
            return
        try:
            if time.time() - lock_path.stat().st_mtime > LOCK_STALE_SECONDS:
                lock_path.unlink()
        except FileNotFoundError:
            pass
        finally:
            try:
                breaker.unlink()
            except FileNotFoundError:
                pass

    # run-log.jsonl

    def append_log(self, record: dict) -> None:
        self.ensure()
        with self._lock():
            self._append_log(record)

    def _append_log(self, record: dict) -> None:
        line = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
        with open(self.log_path, "ab") as handle:
            if handle.tell() > 0:
                # A crash can leave the last line without its newline: end it first,
                # so this record does not join the broken one and get lost with it.
                with open(self.log_path, "rb") as reader:
                    reader.seek(-1, os.SEEK_END)
                    if reader.read(1) != b"\n":
                        line = b"\n" + line
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())

    def read_log(self) -> list[dict]:
        if not self.log_path.exists():
            return []
        records = []
        # Split on the JSONL newline only (not on U+2028 and the like), then decode
        # each line; errors="replace" because a crash can cut a character in half.
        for raw in self.log_path.read_bytes().split(b"\n"):
            line = raw.decode("utf-8", errors="replace")
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # a line cut short by a crash
            if isinstance(record, dict):
                records.append(record)
        return records

    def worker_runs_used(self) -> int:
        return sum(1 for r in self.read_log() if r.get("type") == "worker_run")

    def write_summary(self, moment: datetime | None = None) -> dict:
        """Replace the run's summary snapshot, including a pause still in progress."""
        moment = moment or now()
        self.ensure()
        with self._lock():
            tasks = self.read_state()["tasks"].values()
            records = self.read_log()
            starts = [parse_iso(t["started_at"]) for t in tasks if t.get("started_at")]
            paused = sum(r.get("waited_s", 0) for r in records if r.get("type") == "decision")
            for task in tasks:
                needs = task.get("needs") or {}
                if task.get("status") == "needs_planner" and needs.get("since"):
                    paused += max(0, (moment - parse_iso(needs["since"])).total_seconds())
            summary = {"type": "summary", "run_id": self.run_id, "at": iso(moment),
                       "total_time_s": round(max(0, (moment - min(starts)).total_seconds()), 1) if starts else 0,
                       "fix_rounds": sum(int(t.get("fix_round", 0)) for t in tasks),
                       "stops": sum(r.get("type") in ("brake", "stop") for r in records),
                       "paused_time_s": round(paused, 1)}
            path = self.log_path.with_suffix(".tmp")
            with path.open("w", encoding="utf-8", newline="\n") as handle:
                for record in records:
                    if record.get("type") != "summary":
                        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.write(json.dumps(summary) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            _replace_with_retries(path, self.log_path)
            return summary


def worker_run_record(
    *,
    role: str,
    task: str,
    start: datetime,
    end: datetime,
    turns: int,
    input_tokens: int,
    output_tokens: int,
    exit: str,
    verified: str,
    planned_files: list[str] | None = None,
    actual_files: list[str] | None = None,
) -> dict:
    """One run-log record for one worker run (R19).

    `exit` is "ok" or a short reason such as "exit code 1".
    `verified` is "yes" or "no" after the runner's own test run, or "n/a" for reviewers.
    """
    return {
        "type": "worker_run",
        "role": role,
        "task": task,
        "start": iso(start),
        "end": iso(end),
        "duration_s": round((end - start).total_seconds(), 1),
        "turns": turns,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "exit": exit,
        "verified": verified,
        "planned_files": list(planned_files or []),
        "actual_files": list(actual_files or []),
    }
