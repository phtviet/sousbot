"""A task worktree's own toolchain, its environment, and its removal (R8, R11).

On Windows, Codex's sandbox runs commands as a separate low-privilege user that
cannot read the owner's profile, where uv, the base Python and TEMP live. So
before any worker starts, the runner gives the worktree everything the tests
need, on the host: a copy of uv in `.tools`, a uv-managed Python in
`.uv-python` (installed with `--no-bin --no-registry`, so nothing is added
outside the worktree), the uv cache in `.uv-cache` and a temp folder in `.tmp`.
Workers and the recheck get those paths in their environment. Other systems
use the owner's uv and Python, as before.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

from sousbot import gitops

TOOLS = ".tools"
TMP = ".tmp"
PYTHON = ".uv-python"
CACHE = ".uv-cache"
SANDBOX_CLEAR_TIMEOUT_S = 300
MAX_REPORTED = 10


def own_toolchain() -> bool:
    """Whether a worktree gets its own uv, Python and temp folder (Windows only)."""
    return os.name == "nt"


def excluded_folders() -> list[str]:
    """Folders git must never see in a worktree, so no commit can pick them up."""
    folders = [CACHE + "/"]
    if own_toolchain():
        folders += [PYTHON + "/", TOOLS + "/", TMP + "/"]
    return folders


def exclude_in_worktree(worktree: Path, pattern: str) -> None:
    common = gitops.git(worktree, "rev-parse", "--git-common-dir").stdout.strip()
    common_dir = Path(common) if Path(common).is_absolute() else (worktree / common).resolve()
    exclude = common_dir / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if pattern not in existing.splitlines():
        with open(exclude, "a", encoding="utf-8") as handle:
            if existing and not existing.endswith("\n"):
                handle.write("\n")
            handle.write(pattern + "\n")


def task_env(worktree: Path) -> dict[str, str]:
    """Workers and the recheck run offline against what setup installed.

    On Windows this also makes sure `.tmp` exists (TEMP must) and that the tool
    folders are excluded from git, also in a worktree made before they existed.
    """
    worktree = worktree.resolve()
    env = {"UV_OFFLINE": "1", "UV_CACHE_DIR": str(worktree / CACHE)}
    if not own_toolchain():
        return env
    for pattern in excluded_folders():
        exclude_in_worktree(worktree, pattern)
    tmp = worktree / TMP
    tmp.mkdir(exist_ok=True)
    env.update({
        "PATH": str(worktree / TOOLS) + os.pathsep + os.environ.get("PATH", ""),
        "UV_PYTHON_INSTALL_DIR": str(worktree / PYTHON),
        "UV_PYTHON_PREFERENCE": "only-managed",
        "TEMP": str(tmp),
        "TMP": str(tmp),
    })
    return env


def setup_env(worktree: Path) -> dict[str, str]:
    """The environment for setup's own uv commands: online, run as the owner."""
    worktree = worktree.resolve()
    env = {**os.environ, "UV_CACHE_DIR": str(worktree / CACHE)}
    env.pop("UV_OFFLINE", None)
    if own_toolchain():
        env["UV_PYTHON_INSTALL_DIR"] = str(worktree / PYTHON)
        env["UV_PYTHON_PREFERENCE"] = "only-managed"
    return env


def install_uv(worktree: Path, uv: Path) -> Path:
    """Copy uv into the worktree's `.tools` (and make `.tmp`); returns the copy."""
    tools = worktree / TOOLS
    tools.mkdir(exist_ok=True)
    (worktree / TMP).mkdir(exist_ok=True)
    target = tools / uv.name
    shutil.copy2(uv, target)  # follows a link, such as WinGet's, to the real uv
    return target


def setup_commands() -> list[list[str]]:
    """uv commands setup runs in a new worktree, in order.

    `uv sync --frozen` installs the locked packages. `uv lock --refresh --check`
    changes nothing but caches the index data, so that a later offline `uv lock`
    or `uv run` still works after a worker bumps the version.
    """
    commands = [["sync", "--frozen"], ["lock", "--refresh", "--check"]]
    if own_toolchain():
        commands.insert(0, ["python", "install", "--no-bin", "--no-registry"])
    return commands


def venv_problem(worktree: Path) -> str | None:
    """Why the worktree's .venv would not work in the sandbox, or None when it would."""
    config = worktree / ".venv" / "pyvenv.cfg"
    if not config.exists():
        return f"{config} is missing after uv sync"
    home = None
    for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "home":
            home = value.strip()
    if not home:
        return f"{config} has no home line"
    python_dir = (worktree / PYTHON).resolve()
    if not Path(home).resolve().is_relative_to(python_dir):
        return (
            f".venv uses a Python outside the worktree ({home}), which the sandbox cannot "
            f"read; remove {worktree / '.venv'} and run sousbot task start again"
        )
    return None


# removal


def remove_worktree(repo_root: Path, worktree: Path, codex: str = "codex") -> list[str]:
    """Remove a task worktree, including files Codex's sandbox user created.

    Returns what is left, one "path: reason" each (empty when everything is
    gone). Never removes anything outside `worktree`, which must be under
    `.sousbot/worktrees/`.
    """
    root = (repo_root / ".sousbot" / "worktrees").resolve()
    target = worktree.resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(f"refusing to remove {worktree}: it is not under {root}")
    if target.exists():
        gitops.git(repo_root, "worktree", "remove", "--force", str(target), check=False)
    left = _rmtree(target)
    if left and os.name == "nt":
        # The sandbox user owns what it created, and some of it (folders Python
        # made with mode 0o700) only that user may open. It can remove them.
        note = _clear_in_sandbox(target, codex)
        left = _rmtree(target)
        if left and note:
            left.append(note)
    gitops.git(repo_root, "worktree", "prune")
    if len(left) > MAX_REPORTED:
        left = left[:MAX_REPORTED] + [f"and {len(left) - MAX_REPORTED} more under {target}"]
    return left


def _rmtree(path: Path) -> list[str]:
    """Remove `path`; returns each failure as "path: reason". Links are removed, never followed."""
    if not path.exists() and not path.is_symlink():
        return []
    failures: list[str] = []

    def on_error(func, failed: str, exc: BaseException) -> None:
        if isinstance(exc, FileNotFoundError):
            return
        if func in (os.unlink, os.remove, os.rmdir) and isinstance(exc, PermissionError):
            try:
                os.chmod(failed, stat.S_IWRITE)  # a read-only file
                func(failed)
                return
            except OSError as again:
                exc = again
        reason = getattr(exc, "strerror", None) or str(exc)
        failures.append(f"{failed}: {reason}")

    shutil.rmtree(path, onexc=on_error)
    if path.exists() and not failures:
        failures.append(f"{path}: still exists")
    return failures


def _clear_in_sandbox(target: Path, codex: str) -> str | None:
    """Empty `target` from inside Codex's sandbox. Returns a note when it could not run."""
    from sousbot.recheck import sandbox_prefix

    found = shutil.which(codex)
    if not found:
        return f"(not retried in Codex's sandbox: {codex} not found on PATH)"
    # `rmdir /s /q .` empties the folder it runs in (and cannot remove the folder
    # itself, which the host does next), so it must run in `target`: `-C` sets
    # that inside the sandbox, and cwd sets it on the host too, so the command
    # never depends on the sandbox's default. The sandbox writes only inside `target`.
    command = [*sandbox_prefix(found, target), "cmd", "/d", "/c", "rmdir", "/s", "/q", "."]
    try:
        subprocess.run(command, cwd=target, capture_output=True,
                       timeout=SANDBOX_CLEAR_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"(retry in Codex's sandbox failed: {exc})"
    return None
