"""Workers: one interface (role, prompt, schema, sandbox), `codex exec` first (R11).

Every worker run is a fresh `codex exec` session (never `resume`) in the task's
worktree. The sandbox allows writes only inside the worktree and has no
network. Codex's `--json` events are saved to the run folder, and the final
message must match the worker output schema.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from sousbot.events import EventSummary, parse_events_file
from sousbot.handoff import WORKER_OUTPUT_SCHEMA
from sousbot.state import now

ROLES = ("builder", "reviewer", "fixer")
REASONING_EFFORT = {"builder": "medium", "fixer": "medium", "reviewer": "high"}
SANDBOX = "workspace-write"
OFFLINE_ENV = {"UV_OFFLINE": "1"}


class WorkerError(Exception):
    """A worker could not be started."""


@dataclass
class WorkerRequest:
    role: str
    task_id: str
    prompt: str
    workdir: Path
    out_dir: Path
    name: str
    schema: Path = WORKER_OUTPUT_SCHEMA
    env: dict[str, str] = field(default_factory=dict)
    timeout_s: float | None = None
    on_start: Callable[[int], None] | None = None  # gets the worker's pid

    @property
    def events_path(self) -> Path:
        return self.out_dir / f"{self.name}.events.jsonl"

    @property
    def stderr_path(self) -> Path:
        return self.out_dir / f"{self.name}.stderr.log"

    @property
    def last_message_path(self) -> Path:
        return self.out_dir / f"{self.name}.last-message.json"


@dataclass
class WorkerResult:
    exit_code: int | None
    timed_out: bool
    start: datetime
    end: datetime
    events: EventSummary
    last_message: str | None
    events_path: Path
    stderr_path: Path

    @property
    def exit_text(self) -> str:
        if self.timed_out:
            return "timed out"
        if self.exit_code == 0:
            return "ok"
        return f"exit code {self.exit_code}"


class Worker(Protocol):
    def run(
        self, request: WorkerRequest, on_poll: Callable[[], None] | None = None
    ) -> WorkerResult: ...


def find_executable(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise WorkerError(f"{name} not found on PATH")
    return found


def kill_tree(process: subprocess.Popen) -> None:
    """Stop a process and its children (Codex starts shells and tools)."""
    if os.name != "nt":
        # The group can outlive its leader (a tool left running in the background),
        # so signal it even when the leader has already exited.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def stop_process_tree(pid: int) -> None:
    """Stop a worker left running by a runner that died (only its pid is known)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)
        return
    try:
        os.killpg(pid, signal.SIGKILL)  # workers lead their own process group
    except (ProcessLookupError, PermissionError):
        pass


def popen_group_kwargs() -> dict:
    """Start a child in its own process group so it can be stopped as a whole."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def _write_stdin(process: subprocess.Popen, data: bytes) -> None:
    assert process.stdin is not None
    try:
        process.stdin.write(data)
        process.stdin.close()
    except (BrokenPipeError, OSError, ValueError):
        pass


class CodexWorker:
    """Runs a worker with `codex exec`."""

    def __init__(self, executable: str = "codex", poll_seconds: float = 1.0) -> None:
        self.executable = executable
        self.poll_seconds = poll_seconds

    def command(self, request: WorkerRequest) -> list[str]:
        if request.role not in ROLES:
            raise WorkerError(f"unknown worker role {request.role!r}")
        return [
            find_executable(self.executable),
            "exec",
            "--json",
            "--sandbox",
            SANDBOX,
            "-c",
            "sandbox_workspace_write.network_access=false",
            "-c",
            f"model_reasoning_effort={REASONING_EFFORT[request.role]}",
            "--cd",
            str(request.workdir),
            "--output-schema",
            str(request.schema),
            "--output-last-message",
            str(request.last_message_path),
            "-",  # the prompt comes on stdin
        ]

    def run(
        self, request: WorkerRequest, on_poll: Callable[[], None] | None = None
    ) -> WorkerResult:
        # The child runs in the worktree, so every path it is given must be absolute.
        request.workdir = request.workdir.resolve()
        request.out_dir = request.out_dir.resolve()
        request.schema = request.schema.resolve()
        command = self.command(request)
        request.out_dir.mkdir(parents=True, exist_ok=True)
        if request.last_message_path.exists():
            request.last_message_path.unlink()
        # Workers have no network: uv must use what setup installed (R11).
        env = {**os.environ, **OFFLINE_ENV, **request.env}
        start = now()
        started = time.monotonic()
        timed_out = False
        with open(request.events_path, "wb") as events, open(request.stderr_path, "wb") as errors:
            process = subprocess.Popen(
                command,
                cwd=request.workdir,
                stdin=subprocess.PIPE,
                stdout=events,
                stderr=errors,
                env=env,
                **popen_group_kwargs(),
            )
            if request.on_start is not None:
                request.on_start(process.pid)
            # Write the prompt from a thread: a worker that never reads stdin must
            # not block the runner before the timeout can apply.
            writer = threading.Thread(
                target=_write_stdin, args=(process, request.prompt.encode("utf-8")), daemon=True
            )
            writer.start()
            try:
                while process.poll() is None:
                    if on_poll is not None:
                        on_poll()
                    if request.timeout_s is not None and time.monotonic() - started > request.timeout_s:
                        timed_out = True
                        kill_tree(process)
                        break
                    time.sleep(self.poll_seconds)
            finally:
                # Never leave a worker running in the worktree when the runner stops.
                kill_tree(process)
                writer.join(timeout=5)
        end = now()
        last_message = None
        if request.last_message_path.exists():
            last_message = request.last_message_path.read_text(encoding="utf-8", errors="replace")
        summary = parse_events_file(request.events_path)
        if last_message is None:
            last_message = summary.last_message
        return WorkerResult(
            exit_code=process.returncode,
            timed_out=timed_out,
            start=start,
            end=end,
            events=summary,
            last_message=last_message,
            events_path=request.events_path,
            stderr_path=request.stderr_path,
        )
