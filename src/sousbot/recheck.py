"""The runner's own recheck after every build and fix (R12).

1. Run the task's test command in the worktree, inside Codex's sandbox (writes
   only inside the worktree, no network) when the system offers it. Otherwise
   run it anyway and record `recheck_sandboxed: no`.
2. Compare the changed files with the stop-files globs. A match makes the task
   `stop`, and nothing makes it `go` again.
3. Scan the diff for secrets.
4. Check the worker's handoff; an invalid one gets one retry with a fresh worker.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from sousbot import gitops
from sousbot.handoff import parse_worker_output
from sousbot.secrets import SecretHit, scan_diff
from sousbot.stoplist import stop_file_matches
from sousbot.worker import kill_tree, popen_group_kwargs

SANDBOX_PROFILE = ":workspace"
SANDBOX_MARKER = "sousbot-sandbox-ok"
TEST_TIMEOUT_S = 30 * 60
OUTPUT_TAIL_LINES = 40


@dataclass
class TestRun:
    command: list[str]
    exit_code: int | None
    sandboxed: bool
    timed_out: bool = False
    output_tail: str = ""


@dataclass
class RecheckResult:
    test: TestRun
    changed_files: list[str]
    stop_files: dict[str, list[str]] = field(default_factory=dict)
    secrets: list[SecretHit] = field(default_factory=list)

    @property
    def verified(self) -> str:
        return "yes" if self.test.exit_code == 0 and not self.test.timed_out else "no"

    @property
    def sandboxed(self) -> str:
        return "yes" if self.test.sandboxed else "no"

    def summary(self) -> str:
        lines = [
            f"- Test command `{' '.join(self.test.command)}`: exit code {self.test.exit_code}"
            + (" (timed out)" if self.test.timed_out else "")
            + f", sandboxed: {self.sandboxed}.",
            f"- Files changed: {', '.join(self.changed_files) or 'none'}.",
        ]
        if self.stop_files:
            lines.append(f"- Stop files changed: {', '.join(self.stop_files)}.")
        if self.secrets:
            lines.append(f"- Possible secrets: {', '.join(h.describe() for h in self.secrets)}.")
        return "\n".join(lines)


def split_command(command: str) -> list[str]:
    if os.name == "nt":
        return _windows_split(command)
    return shlex.split(command)


def _windows_split(command: str) -> list[str]:
    """Split a command line the way Windows programs do (CommandLineToArgvW)."""
    import ctypes
    from ctypes import wintypes

    shell32 = ctypes.windll.shell32
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(count))
    if not argv:
        raise ValueError(f"cannot split command: {command!r}")
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(argv)


def sandbox_prefix(codex: str, workdir: Path) -> list[str]:
    return [codex, "sandbox", "-P", SANDBOX_PROFILE, "-C", str(workdir), "--"]


def sandbox_available(workdir: Path, codex: str = "codex") -> bool:
    """Probe Codex's sandbox with a command whose output we know."""
    found = shutil.which(codex)
    if not found:
        return False
    probe = [*sandbox_prefix(found, workdir), sys.executable, "-c", f"print('{SANDBOX_MARKER}')"]
    try:
        result = subprocess.run(probe, cwd=workdir, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and SANDBOX_MARKER in result.stdout


def run_test_command(
    workdir: Path,
    test_command: str,
    *,
    env: dict[str, str] | None = None,
    use_sandbox: bool = True,
    codex: str = "codex",
    timeout_s: float = TEST_TIMEOUT_S,
    log_path: Path | None = None,
    on_start: Callable[[int], None] | None = None,
) -> TestRun:
    argv = split_command(test_command)
    sandboxed = use_sandbox and sandbox_available(workdir, codex)
    if sandboxed:
        command = [*sandbox_prefix(shutil.which(codex) or codex, workdir), *argv]
    else:
        # Look the program up on the PATH the test will run with, not the runner's.
        merged_path = {**os.environ, **(env or {})}.get("PATH")
        if merged_path:
            # Relative entries mean the test's directory, not the runner's.
            merged_path = os.pathsep.join(
                entry if not entry or os.path.isabs(entry) else str(workdir / entry)
                for entry in merged_path.split(os.pathsep)
            )
        resolved = shutil.which(argv[0], path=merged_path) if argv else None
        command = [resolved or argv[0], *argv[1:]] if argv else argv
    if not command:
        return TestRun(command=argv, exit_code=None, sandboxed=False, output_tail="empty test command")

    if log_path is None:
        # Never in the worktree: a worker could leave a symlink there.
        handle, name = tempfile.mkstemp(prefix="sousbot-test-", suffix=".log")
        os.close(handle)
        output_file = Path(name)
    else:
        output_file = log_path
        output_file.parent.mkdir(parents=True, exist_ok=True)
    timed_out = False
    with open(output_file, "wb") as out:
        try:
            process = subprocess.Popen(
                command,
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                env={**os.environ, **(env or {})},
                **popen_group_kwargs(),
            )
        except OSError as exc:
            return TestRun(command=argv, exit_code=None, sandboxed=sandboxed, output_tail=str(exc))
        if on_start is not None:
            on_start(process.pid)
        try:
            process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            # Also on Ctrl-C: the test runs in its own process group.
            kill_tree(process)
    tail = read_tail(output_file)
    if log_path is None:
        output_file.unlink()
    return TestRun(
        command=argv,
        exit_code=None if timed_out else process.returncode,
        sandboxed=sandboxed,
        timed_out=timed_out,
        output_tail=tail,
    )


def read_tail(path: Path, lines: int = OUTPUT_TAIL_LINES, max_bytes: int = 64 * 1024) -> str:
    """The last lines of a file, reading at most `max_bytes` from its end."""
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - max_bytes))
        data = handle.read()
    return "\n".join(data.decode("utf-8", errors="replace").splitlines()[-lines:])


def apply_level(current: str, stop_matches: dict[str, list[str]]) -> str:
    """A stop file makes the task `stop`; nothing turns `stop` back into `go`."""
    if current == "stop" or stop_matches:
        return "stop"
    return "go"


def check_handoff(last_message: str | None, attempt: int) -> tuple[dict | None, list[str], bool]:
    """Returns (output, errors, retry). An invalid handoff is retried once."""
    output, errors = parse_worker_output(last_message)
    retry = output is None and attempt < 2
    return output, errors, retry


def recheck(
    workdir: Path,
    *,
    base: str,
    test_command: str,
    stop_globs: list[str],
    env: dict[str, str] | None = None,
    use_sandbox: bool = True,
    codex: str = "codex",
    log_path: Path | None = None,
    timeout_s: float = TEST_TIMEOUT_S,
    on_start: Callable[[int], None] | None = None,
) -> RecheckResult:
    """Recheck the committed work between `base` and HEAD."""
    test = run_test_command(
        workdir, test_command, env=env, use_sandbox=use_sandbox, codex=codex,
        log_path=log_path, timeout_s=timeout_s, on_start=on_start,
    )
    files = gitops.changed_files(workdir, base)
    return RecheckResult(
        test=test,
        changed_files=files,
        stop_files=stop_file_matches(files, stop_globs),
        secrets=scan_diff(gitops.diff_text(workdir, base)),
    )
