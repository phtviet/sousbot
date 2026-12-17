"""Start the runner as a background process that outlives the command (R8).

On Windows the child gets its own hidden console (so the tools it starts do
not open windows), its own process group, and leaves the parent's job object
when the system allows it, so closing the terminal or the Claude Code command
that started it does not end it. On POSIX it starts a new session.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
STILL_ACTIVE = 259


def spawn_detached(argv: list[str], cwd: Path, log_path: Path) -> int:
    """Start `argv` in the background with output to `log_path`; return its pid."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "ab") as log:
        kwargs: dict = {
            "cwd": cwd,
            "stdin": subprocess.DEVNULL,
            "stdout": log,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
        }
        if os.name == "nt":
            flags = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | BELOW_NORMAL_PRIORITY_CLASS
            try:
                process = subprocess.Popen(
                    argv, creationflags=flags | CREATE_BREAKAWAY_FROM_JOB, **kwargs
                )
            except OSError:
                # The job the parent runs in does not allow breaking away.
                process = subprocess.Popen(argv, creationflags=flags, **kwargs)
        else:
            process = subprocess.Popen(
                argv,
                start_new_session=True,
                preexec_fn=_lower_priority,  # noqa: PLW1509 - CLI launch has no threads.
                **kwargs,
            )
    return process.pid


def _lower_priority() -> None:
    """Run in the POSIX child, leaving the parent's niceness unchanged."""
    os.nice(10)


def runner_argv(*args: str) -> list[str]:
    return [sys.executable, "-m", "sousbot", *args]


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        finished, _ = os.waitpid(pid, os.WNOHANG)  # reap our own finished child
        if finished == pid:
            return False
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return not _is_zombie(pid)


def _is_zombie(pid: int) -> bool:
    """A finished process nobody has reaped yet (Linux containers without an init)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    # The state follows the command name, which is in parentheses and may hold spaces.
    return stat[stat.rfind(")") + 2 : stat.rfind(")") + 3] == "Z"
