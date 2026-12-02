"""Small git helpers used by the runner (never by workers)."""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(Exception):
    """A git command failed."""


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    raw = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True)
    # Decode by hand: text mode would turn a bare carriage return into a newline,
    # which could split a diff line and hide what follows it from the secret scan.
    result = subprocess.CompletedProcess(
        raw.args,
        raw.returncode,
        raw.stdout.decode("utf-8", errors="replace"),
        raw.stderr.decode("utf-8", errors="replace"),
    )
    if check and result.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result


def head_sha(cwd: Path) -> str:
    return git(cwd, "rev-parse", "HEAD").stdout.strip()


def changed_files(cwd: Path, base: str) -> list[str]:
    """Files that differ between `base` and HEAD."""
    # -z: names come raw and NUL-separated, never quoted or escaped.
    output = git(cwd, "diff", "--name-only", "--no-renames", "-z", base, "HEAD").stdout
    return [name for name in output.split("\0") if name]


def diff_text(cwd: Path, base: str) -> str:
    """The diff between `base` and HEAD, with no context lines."""
    # --text and --no-textconv: `.gitattributes` must not turn a file into
    # "Binary files differ" and so hide its lines from the secret scan.
    return git(
        cwd, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "--unified=0",
        base, "HEAD",
    ).stdout


def has_changes(cwd: Path) -> bool:
    return bool(git(cwd, "status", "--porcelain").stdout.strip())


def commit_all(cwd: Path, message: str) -> bool:
    """Commit every change in the working tree. Returns False when there was nothing."""
    git(cwd, "add", "-A")
    if not git(cwd, "diff", "--cached", "--quiet", check=False).returncode:
        return False
    git(cwd, "commit", "-q", "--no-verify", "-m", message)
    return True


def discard_changes(cwd: Path) -> None:
    """Drop uncommitted changes and untracked files (ignored files stay)."""
    git(cwd, "reset", "-q", "--hard", "HEAD")
    git(cwd, "clean", "-q", "-fd")
