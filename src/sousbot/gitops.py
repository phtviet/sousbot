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


def tree_sha(cwd: Path, commit: str = "HEAD") -> str:
    return git(cwd, "rev-parse", f"{commit}^{{tree}}").stdout.strip()


def commits_over_base(cwd: Path, base: str) -> int:
    if git(cwd, "merge-base", "--is-ancestor", base, "HEAD", check=False).returncode:
        raise GitError("task base is not an ancestor of HEAD; not pushing")
    return int(git(cwd, "rev-list", "--count", f"{base}..HEAD").stdout.strip())


def squash_before_push(cwd: Path, branch: str, base: str, message: str) -> None:
    """Replace the task commits atomically, keeping the index and files intact.

    An interruption leaves either the old branch or the one-commit branch.
    Repeating the caller's commit-count check handles both cases.
    """
    old = head_sha(cwd)
    commit = git(cwd, "commit-tree", tree_sha(cwd, old), "-p", base, "-m", message).stdout.strip()
    git(cwd, "update-ref", f"refs/heads/{branch}", commit, old)


def check_local_main(cwd: Path) -> str:
    """Fetch main and return its short SHA only when HEAD contains it."""
    git(cwd, "fetch", "origin", "main")
    result = git(cwd, "merge-base", "--is-ancestor", "origin/main", "HEAD", check=False)
    if result.returncode == 1:
        raise GitError(
            "the checkout is missing commits on origin/main; run git switch main, "
            "then git merge --ff-only origin/main, then sousbot task start again"
        )
    if result.returncode != 0:
        raise GitError(f"local-main check failed: {result.stderr.strip() or result.stdout.strip()}")
    return git(cwd, "rev-parse", "--short", "origin/main").stdout.strip()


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


def sync_owner_fix(worktree: Path, branch: str) -> str:
    """Keep the owner's remote commits and return the task's current diff base."""
    if not worktree.is_dir() or not (worktree / ".git").exists():
        raise GitError("task worktree is missing")
    if has_changes(worktree):
        raise GitError("task worktree is dirty; commit or remove its uncommitted changes first")
    current = git(worktree, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if current != branch:
        raise GitError(f"task worktree is on {current!r}, not {branch!r}")
    git(worktree, "fetch", "origin", f"refs/heads/{branch}")
    remote = git(worktree, "rev-parse", "FETCH_HEAD").stdout.strip()
    already_present = git(worktree, "merge-base", "--is-ancestor", remote, "HEAD", check=False)
    if already_present.returncode != 0:
        forward = git(worktree, "merge-base", "--is-ancestor", "HEAD", remote, check=False)
        if forward.returncode != 0:
            raise GitError("task worktree and remote branch have diverged histories; cannot fast-forward")
    if already_present.returncode != 0:
        git(worktree, "merge", "--ff-only", remote)
    git(worktree, "fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
    return git(worktree, "merge-base", "origin/main", "HEAD").stdout.strip()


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
