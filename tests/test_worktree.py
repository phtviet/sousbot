"""A task worktree's own toolchain (Windows), its environment, and its removal."""

import os
import stat
from pathlib import Path

import pytest
from conftest import git

from sousbot.worktree import remove_worktree, setup_commands, task_env, venv_problem

WINDOWS = os.name == "nt"


def make_worktree(repo: Path) -> Path:
    worktree = repo / ".sousbot" / "worktrees" / "t1"
    git(repo, "worktree", "add", "-q", "-b", "task/0001-t1", str(worktree))
    return worktree


def test_task_env(repo: Path) -> None:
    worktree = make_worktree(repo)
    env = task_env(worktree)
    here = worktree.resolve()
    assert env["UV_OFFLINE"] == "1"
    assert Path(env["UV_CACHE_DIR"]) == here / ".uv-cache"
    if not WINDOWS:
        assert set(env) == {"UV_OFFLINE", "UV_CACHE_DIR"}
        assert not (worktree / ".tmp").exists()
        return
    assert env["PATH"].split(os.pathsep)[0] == str(here / ".tools")
    assert Path(env["UV_PYTHON_INSTALL_DIR"]) == here / ".uv-python"
    assert env["UV_PYTHON_PREFERENCE"] == "only-managed"
    assert Path(env["TEMP"]) == Path(env["TMP"]) == here / ".tmp"
    assert (worktree / ".tmp").is_dir()


@pytest.mark.skipif(not WINDOWS, reason="the worktree toolchain is Windows only")
def test_tool_folders_never_show_in_git(repo: Path) -> None:
    worktree = make_worktree(repo)
    task_env(worktree)
    for folder in (".tools", ".tmp", ".uv-python", ".uv-cache"):
        (worktree / folder / "sub").mkdir(parents=True, exist_ok=True)
        (worktree / folder / "sub" / "file.txt").write_text("x")
    assert git(worktree, "status", "--porcelain") == ""


def test_setup_commands() -> None:
    commands = setup_commands()
    assert commands[-2:] == [["sync", "--frozen"], ["lock", "--refresh", "--check"]]
    if WINDOWS:
        assert commands[0] == ["python", "install", "--no-bin", "--no-registry"]
    else:
        assert len(commands) == 2


def test_venv_problem(tmp_path: Path) -> None:
    worktree = tmp_path / "wt"
    (worktree / ".venv").mkdir(parents=True)
    assert "missing" in venv_problem(worktree)
    config = worktree / ".venv" / "pyvenv.cfg"
    config.write_text(f"home = {worktree / '.uv-python' / 'cpython-3.12'}\nversion = 3.12\n")
    assert venv_problem(worktree) is None
    config.write_text(f"home = {tmp_path / 'Programs' / 'Python312'}\n")
    assert "outside the worktree" in venv_problem(worktree)


def test_remove_worktree_removes_read_only_files(repo: Path) -> None:
    worktree = make_worktree(repo)
    read_only = worktree / "sub" / "read-only.txt"
    read_only.parent.mkdir()
    read_only.write_text("x")
    os.chmod(read_only, stat.S_IREAD)
    assert remove_worktree(repo, worktree) == []
    assert not worktree.exists()
    registered = git(repo, "worktree", "list", "--porcelain").splitlines()
    assert len([line for line in registered if line.startswith("worktree ")]) == 1


def test_remove_worktree_refuses_anything_but_a_task_worktree(repo: Path) -> None:
    keep = repo / "keep"
    keep.mkdir()
    (keep / "file.txt").write_text("keep")
    for path in (keep, repo / ".sousbot" / "worktrees", repo / ".sousbot" / "worktrees" / ".." / ".." / "keep"):
        with pytest.raises(ValueError):
            remove_worktree(repo, path)
    assert (keep / "file.txt").read_text() == "keep"


@pytest.mark.skipif(not WINDOWS and os.geteuid() == 0, reason="root ignores folder permissions")
def test_remove_worktree_reports_what_it_cannot_remove(repo: Path, tmp_path: Path, fake_codex) -> None:
    worktree = make_worktree(repo)
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    stuck_dir = worktree / ".tmp" / "pytest-of-x"
    stuck_dir.mkdir(parents=True)
    stuck = stuck_dir / "held.txt"
    stuck.write_text("x")
    (worktree / "other.txt").write_text("x")
    if WINDOWS:
        handle = open(stuck, "rb")  # Windows refuses to delete a file that is open
    else:
        os.chmod(stuck_dir, 0o500)  # nothing inside can be deleted
    try:
        left = remove_worktree(repo, worktree)
    finally:
        if WINDOWS:
            handle.close()
        else:
            os.chmod(stuck_dir, 0o700)
    assert any(line.startswith(f"{stuck.resolve()}: ") for line in left), left
    assert stuck.exists()
    assert not (worktree / "other.txt").exists()
    assert outside.read_text() == "keep"
    if WINDOWS:
        # Files the sandbox user made are retried from inside Codex's sandbox.
        tries = [c["argv"] for c in fake_codex.calls("sandbox")]
        assert tries and tries[-1][-7:] == ["cmd", "/d", "/c", "rmdir", "/s", "/q", "."]
        assert tries[-1][tries[-1].index("-C") + 1] == str(worktree.resolve())


def test_clear_in_sandbox_runs_in_the_worktree(repo: Path, tmp_path: Path, fake_codex) -> None:
    from sousbot.worktree import _clear_in_sandbox

    worktree = make_worktree(repo)
    sibling = worktree.parent / "t2"  # the host's old cwd held the other worktrees
    sibling.mkdir()
    (sibling / "keep.txt").write_text("keep")
    (worktree / "made-by-sandbox.txt").write_text("x")
    assert _clear_in_sandbox(worktree.resolve(), "codex") is None
    call = fake_codex.calls("sandbox")[-1]
    assert Path(call["cwd"]).resolve() == worktree.resolve()
    assert call["argv"][call["argv"].index("-C") + 1] == str(worktree.resolve())
    assert call["argv"][-7:] == ["cmd", "/d", "/c", "rmdir", "/s", "/q", "."]
    assert (sibling / "keep.txt").read_text() == "keep"
    if WINDOWS:
        assert not (worktree / "made-by-sandbox.txt").exists()
        assert worktree.exists()  # the host removes the folder itself


def test_clear_in_sandbox_without_codex_says_so(tmp_path: Path, monkeypatch) -> None:
    from sousbot import worktree as wt

    monkeypatch.setattr(wt.shutil, "which", lambda name: None)
    assert "not found on PATH" in wt._clear_in_sandbox(tmp_path, "codex")
