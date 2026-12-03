"""Stopping process trees without taskkill (which Codex's Windows sandbox denies)."""

import subprocess
import sys
import time
from pathlib import Path

from sousbot.background import pid_alive
from sousbot.proctree import kill_tree, popen_group_kwargs, start_process, stop_process_tree

LATE_S = 3


def tree_script(tmp_path: Path, then_sleep: float) -> tuple[list[str], Path, Path]:
    """A process that starts a child which writes `late.txt` after LATE_S seconds."""
    late, ready = tmp_path / "late.txt", tmp_path / "ready.txt"
    child = tmp_path / "late_writer.py"
    child.write_text(f"import time\ntime.sleep({LATE_S})\nopen({str(late)!r}, 'w').write('x')\n")
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, {str(child)!r}])\n"
        f"open({str(ready)!r}, 'w').write('x')\n"
        f"time.sleep({then_sleep})\n"
    )
    return [sys.executable, str(parent)], late, ready


def wait_for(path: Path, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while not path.exists():
        assert time.monotonic() < deadline, f"{path} never appeared"
        time.sleep(0.05)


def test_kill_tree_stops_a_running_tree(tmp_path: Path) -> None:
    argv, late, ready = tree_script(tmp_path, then_sleep=60)
    process = start_process(argv)
    wait_for(ready)
    kill_tree(process)
    assert process.poll() is not None
    time.sleep(LATE_S + 1)
    assert not late.exists()


def test_kill_tree_stops_what_an_exited_leader_left_running(tmp_path: Path) -> None:
    argv, late, ready = tree_script(tmp_path, then_sleep=0)
    process = start_process(argv)
    process.wait(timeout=30)
    wait_for(ready)
    kill_tree(process)
    time.sleep(LATE_S + 1)
    assert not late.exists()


def test_kill_tree_twice_is_harmless(tmp_path: Path) -> None:
    process = start_process([sys.executable, "-c", "import time; time.sleep(60)"])
    kill_tree(process)
    kill_tree(process)
    assert process.poll() is not None


def test_stop_process_tree_by_pid(tmp_path: Path) -> None:
    # As for a dead runner's worker: started by someone else, only the pid is known.
    argv, late, ready = tree_script(tmp_path, then_sleep=60)
    process = subprocess.Popen(argv, **popen_group_kwargs())
    try:
        wait_for(ready)
        stop_process_tree(process.pid)
        process.wait(timeout=10)
        assert not pid_alive(process.pid)
        time.sleep(LATE_S + 1)
        assert not late.exists()
    finally:
        if process.poll() is None:
            process.kill()


def test_stop_process_tree_of_a_finished_process_does_nothing() -> None:
    process = subprocess.Popen([sys.executable, "-c", "pass"], **popen_group_kwargs())
    process.wait()
    stop_process_tree(process.pid)
