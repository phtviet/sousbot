"""The runner's own recheck after every build and fix (R12).

1. Run the task's test command in the worktree, inside Codex's sandbox (writes
   only inside the worktree, no network) when the system offers it. Otherwise
   run it anyway, record `recheck_sandboxed: no` and say why.

   The sandbox runs the command as is: `codex sandbox` does not search PATH, so
   the program is resolved here, on the test's own PATH (on Windows the
   worktree's `.tools` comes first, so `uv` is the worktree's copy). The probe
   runs the worktree's own `.venv` Python, because on Windows the sandbox user
   cannot read the runner's Python in the owner's profile.
2. Compare the changed files with the stop-files globs. A match makes the task
   `stop`, and nothing makes it `go` again.
3. Scan the diff for secrets.
4. Check the worker's handoff; an invalid one gets one retry with a fresh worker.
"""

from __future__ import annotations

import os
import shlex
import shutil
import sys
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from sousbot import gitops
from sousbot.handoff import parse_worker_output
from sousbot.secrets import SecretHit, scan_diff
from sousbot.stoplist import stop_file_matches
from sousbot.proctree import kill_tree, start_process
from sousbot.worker import WINDOWS_SANDBOX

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
    sandbox_note: str = ""  # why the run was not sandboxed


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
            + f", sandboxed: {self.sandboxed}"
            + (f" ({self.test.sandbox_note})" if self.test.sandbox_note else "")
            + ".",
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
    return [codex, "sandbox", "-c", f'windows.sandbox="{WINDOWS_SANDBOX}"',
            "-P", SANDBOX_PROFILE, "-C", str(workdir), "--"]


def worktree_python(workdir: Path) -> Path:
    """The worktree's own Python: the one in the `.venv` that setup made."""
    venv = Path(os.path.abspath(workdir)) / ".venv"
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def probe_python(workdir: Path) -> Path | None:
    """The interpreter to probe the sandbox with, or None when there is none.

    The worktree's own Python when setup made a `.venv`. Without one, on Windows
    there is nothing the sandbox user can run; elsewhere the sandbox can run the
    runner's own Python, so a worktree without a `.venv` keeps its sandbox.
    """
    python = worktree_python(workdir)
    if python.exists():
        return python
    if os.name != "nt":
        return Path(sys.executable)
    return None


def resolve_program(workdir: Path, program: str, env: dict[str, str]) -> str | None:
    """Find `program` on the PATH the test runs with, not the runner's."""
    path = env.get("PATH")
    if path:
        # Relative entries mean the test's directory, not the runner's.
        path = os.pathsep.join(
            entry if not entry or os.path.isabs(entry) else str(workdir / entry)
            for entry in path.split(os.pathsep)
        )
    return shutil.which(program, path=path)


def sandbox_problem(workdir: Path, codex: str = "codex", env: dict[str, str] | None = None) -> str | None:
    """Probe Codex's sandbox with the worktree's own Python and a known output.

    Returns why the sandbox cannot be used, or None when it can.
    """
    found = shutil.which(codex)
    if not found:
        return f"{codex} not found on PATH"
    python = probe_python(workdir)
    if python is None:
        return f"no Python at {worktree_python(workdir)} to probe the sandbox with"
    probe = [*sandbox_prefix(found, workdir), str(python), "-c", f"print('{SANDBOX_MARKER}')"]
    try:
        result = subprocess.run(probe, cwd=workdir, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=120, env=env)
    except subprocess.TimeoutExpired:
        return "the sandbox probe timed out"
    except OSError as exc:
        return f"the sandbox probe could not start: {exc}"
    if result.returncode == 0 and SANDBOX_MARKER in result.stdout:
        return None
    last = (result.stderr or result.stdout or "").strip().splitlines()
    return f"the sandbox probe exited with {result.returncode}" + (f": {last[-1]}" if last else "")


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
    if not argv:
        return TestRun(command=argv, exit_code=None, sandboxed=False, output_tail="empty test command")
    run_env = {**os.environ, **(env or {})}
    # By full path: `codex sandbox` does not search PATH, and the runner's PATH is the wrong one.
    program = resolve_program(workdir, argv[0], run_env) or argv[0]
    note = sandbox_problem(workdir, codex, run_env) if use_sandbox else "sandbox turned off"
    sandboxed = note is None
    if sandboxed:
        command = [*sandbox_prefix(shutil.which(codex) or codex, workdir), program, *argv[1:]]
    else:
        command = [program, *argv[1:]]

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
            process = start_process(
                command,
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                env=run_env,
            )
        except OSError as exc:
            return TestRun(command=argv, exit_code=None, sandboxed=sandboxed, output_tail=str(exc),
                           sandbox_note=note or "")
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
        sandbox_note=note or "",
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
