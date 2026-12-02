import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import git, make_shim, simple_task, wait_for_runner_exit, write_tasks
from sousbot.state import RunStore, now, worker_run_record
from sousbot.taskcmd import start_task

TASKS = Path("docs/briefs/0001-tasks.json")
PASS = {"write": {"result.txt": "pass\n"}}


@pytest.fixture(autouse=True)
def fast_background_merge(tmp_path, monkeypatch):
    """Apply the virtual merge clock in detached Python runners too."""
    startup = tmp_path / "python-startup"
    startup.mkdir()
    (startup / "sitecustomize.py").write_text(
        "from datetime import timedelta\n"
        "from sousbot import merge\n"
        "from sousbot.state import now\n"
        "_merge_offset = timedelta()\n"
        "def _advance_merge(seconds):\n"
        "    global _merge_offset\n"
        "    _merge_offset += timedelta(seconds=max(seconds, 1800))\n"
        "merge.sleep = _advance_merge\n"
        "merge.now = lambda: now() + _merge_offset\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(startup) + os.pathsep + os.environ.get("PYTHONPATH", ""))


def no_spawn(ctx) -> int:
    return 4242


def start(project: Path, task_id: str = "a", **kwargs):
    return start_task(project, project / TASKS, task_id, spawn=kwargs.pop("spawn", no_spawn), **kwargs)


def store(project: Path) -> RunStore:
    return RunStore.for_brief(project, "0001")


def dead_pid() -> int:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


def test_refuses_with_a_stop_file(project: Path) -> None:
    (project / "STOP").write_text("")
    outcome = start(project)
    assert outcome.code == 1 and "STOP file" in outcome.message


def test_already_merged(project: Path, fake_gh) -> None:
    fake_gh.add_pr("task/0001-a", state="closed", merged=True)
    outcome = start(project)
    assert outcome.code == 0 and outcome.message.startswith("a: already merged")


def test_refuses_an_unmerged_dependency(project: Path, fake_gh) -> None:
    outcome = start(project, "b")
    assert outcome.code == 1 and "depends on a, which has no merged PR" in outcome.message
    fake_gh.add_pr("task/0001-a", state="closed", merged=True)
    assert start(project, "b").code == 0


def test_refuses_an_open_pr_from_another_run(project: Path, fake_gh) -> None:
    fake_gh.add_pr("task/0001-a")
    outcome = start(project)
    assert outcome.code == 1 and "already exists from another run" in outcome.message


def test_refuses_when_the_budget_is_used_up(project: Path) -> None:
    write_tasks(project, [simple_task("a")], budget=1)
    store(project).append_log(worker_run_record(
        role="builder", task="x", start=now(), end=now(), turns=1,
        input_tokens=1, output_tokens=1, exit="ok", verified="yes",
    ))
    outcome = start(project)
    assert outcome.code == 1 and "budget is used up (1 of 1)" in outcome.message


def test_fresh_start_records_the_task_and_returns_quickly(project: Path) -> None:
    started = time.monotonic()
    outcome = start(project)
    assert time.monotonic() - started < 5
    assert outcome.code == 0 and "started on task/0001-a" in outcome.message
    state = store(project).task_state("a")
    assert state["status"] == "running" and state["step"] == "setup"
    assert state["branch"] == "task/0001-a" and state["worktree"] == ".sousbot/worktrees/a"


def test_local_states(project: Path) -> None:
    runs = store(project)
    runs.replace_task("a", {"status": "needs_planner", "step": "review"})
    assert "waiting for the planner" in start(project).message
    runs.replace_task("a", {"status": "running", "step": "build", "pid": os.getpid()})
    assert "already running" in start(project).message
    runs.replace_task("a", {"status": "running", "step": "review", "pid": dead_pid()})
    outcome = start(project)
    assert outcome.code == 0 and "continuing at step review" in outcome.message
    runs.replace_task("a", {"status": "stopped", "step": "push", "reason": "a secret", "brake": "secret"})
    outcome = start(project)
    assert outcome.code == 1 and "--fresh" in outcome.message


def test_budget_stop_resumes_after_the_owner_raises_it(project: Path) -> None:
    write_tasks(project, [simple_task("a")], budget=1)
    runs = store(project)
    runs.append_log(worker_run_record(
        role="builder", task="a", start=now(), end=now(), turns=1,
        input_tokens=1, output_tokens=1, exit="ok", verified="yes",
    ))
    runs.replace_task("a", {"status": "stopped", "step": "review", "brake": "budget",
                            "resume_step": "review", "reason": "budget used up"})
    assert start(project).code == 1
    write_tasks(project, [simple_task("a")], budget=4)
    outcome = start(project)
    assert outcome.code == 0 and "resumed at step review" in outcome.message
    state = runs.task_state("a")
    assert state["status"] == "running" and state["step"] == "review" and state["brake"] is None


def test_background_run_end_to_end(project: Path, fake_codex, fake_bin: Path, tmp_path: Path) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    (project / "uv.lock").write_text("version = 1\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "lock")
    git(project, "push", "-q", "origin", "main")
    uv_log = tmp_path / "uv-calls.jsonl"
    fake_uv = tmp_path / "fake_uv.py"
    fake_uv.write_text(
        "import json, os, sys\n"
        f"open({str(uv_log)!r}, 'a').write(json.dumps({{'argv': sys.argv[1:], 'cwd': os.getcwd(), "
        "'cache': os.environ.get('UV_CACHE_DIR'), 'offline': os.environ.get('UV_OFFLINE')}) + '\\n')\n"
    )
    make_shim(fake_bin, "uv", fake_uv)

    started = time.monotonic()
    result = subprocess.run(["sousbot", "task", "start", str(TASKS), "a"], cwd=project,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert time.monotonic() - started < 5
    wait = subprocess.run(["sousbot", "task", "wait", "a", "--timeout", "60", "--json"], cwd=project,
                          capture_output=True, text=True)
    report = json.loads(wait.stdout)
    wait_for_runner_exit(project, "a")
    assert report["status"] == "stopped", report
    assert report["step"] == "pr_open"
    assert report["reason"] == "CI still pending 30 minutes after the latest push; ready for your review"

    worktree = project / ".sousbot" / "worktrees" / "a"
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD") == "task/0001-a"
    assert git(worktree, "status", "--porcelain") == ""
    sync, lock = [json.loads(line) for line in uv_log.read_text().splitlines()]
    assert sync["argv"] == ["sync", "--frozen"]
    assert lock["argv"] == ["lock", "--refresh", "--check"]
    call = sync
    assert Path(call["cwd"]).resolve() == worktree.resolve()
    assert Path(call["cache"]).resolve() == (worktree / ".uv-cache").resolve()
    assert call["offline"] is None
    assert fake_codex.calls("builder")[0]["env"]["UV_OFFLINE"] == "1"
    log = (project / ".git" / "info" / "exclude").read_text()
    assert ".uv-cache/" in log.splitlines()


def test_failed_dependency_install(project: Path, fake_bin: Path, tmp_path: Path) -> None:
    (project / "uv.lock").write_text("version = 1\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "lock")
    git(project, "push", "-q", "origin", "main")
    bad_uv = tmp_path / "bad_uv.py"
    bad_uv.write_text("import sys\nsys.stderr.write('error: no network\\n')\nsys.exit(2)\n")
    make_shim(fake_bin, "uv", bad_uv)
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    state = store(project).task_state("a")
    assert state["status"] == "failed" and "uv sync --frozen failed" in state["error"]
    assert "no network" in state["error"]


def test_fresh_removes_the_old_attempt(project: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"raw_output": "junk"}, {"raw_output": "junk"}]})
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    assert start(project).code == 1
    outcome = start(project, fresh=True)
    assert outcome.code == 0 and "started" in outcome.message
    assert not (project / ".sousbot" / "worktrees" / "a").exists()
    assert git(project, "branch", "--list", "task/0001-a") == ""


def test_worktree_on_another_branch_is_not_reused(project: Path, fake_codex) -> None:
    worktree = project / ".sousbot" / "worktrees" / "a"
    git(project, "worktree", "add", "-q", "-b", "task/0002-a", str(worktree))
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    state = store(project).task_state("a")
    assert state["status"] == "failed" and "is on 'task/0002-a', not 'task/0001-a'" in state["error"]
    assert fake_codex.calls() == []


def test_overlapping_starts_are_refused(project: Path) -> None:
    runs = store(project)
    runs.ensure()
    (runs.path / "start-a.lock").write_text("")
    outcome = start(project)
    assert outcome.code == 1 and "another sousbot task start for a" in outcome.message
    assert runs.task_state("a") is None
    (runs.path / "start-a.lock").unlink()
    assert start(project).code == 0
    assert not (runs.path / "start-a.lock").exists()


def test_fresh_never_removes_another_tasks_worktree(project: Path, fake_codex) -> None:
    worktree = project / ".sousbot" / "worktrees" / "a"
    git(project, "worktree", "add", "-q", "-b", "task/0002-a", str(worktree))
    (worktree / "unsaved.txt").write_text("work in progress")
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    outcome = start(project, fresh=True)
    assert outcome.code == 1 and "never removes another task's worktree" in outcome.message
    assert (worktree / "unsaved.txt").read_text() == "work in progress"


def test_worker_of_a_dead_runner_is_stopped_before_restarting(project: Path) -> None:
    from sousbot.background import pid_alive
    from sousbot.worker import popen_group_kwargs

    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **popen_group_kwargs())
    try:
        store(project).replace_task("a", {"status": "running", "step": "build", "pid": dead_pid(),
                                          "worker_pid": worker.pid})
        outcome = start(project)
        assert outcome.code == 0 and "continuing at step build" in outcome.message
        worker.wait(timeout=10)
        assert not pid_alive(worker.pid)
        assert store(project).task_state("a")["worker_pid"] is None
    finally:
        if worker.poll() is None:
            worker.kill()


def test_worker_pid_is_recorded_while_it_runs(project: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"write": {"result.txt": "pass\n"}, "sleep": 2}], "reviewer": [{}]})
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    seen = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not seen:
        seen = (store(project).task_state("a") or {}).get("worker_pid")
        time.sleep(0.1)
    wait_for_runner_exit(project, "a")
    assert seen
    assert store(project).task_state("a")["worker_pid"] is None


def test_fresh_stops_a_dead_runners_worker(project: Path) -> None:
    from sousbot.background import pid_alive
    from sousbot.worker import popen_group_kwargs

    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **popen_group_kwargs())
    try:
        store(project).replace_task("a", {"status": "failed", "step": "build", "pid": dead_pid(),
                                          "worker_pid": worker.pid, "error": "runner died"})
        assert start(project, fresh=True).code == 0
        worker.wait(timeout=10)
        assert not pid_alive(worker.pid)
    finally:
        if worker.poll() is None:
            worker.kill()


def test_recheck_test_process_is_recorded(project: Path, fake_codex) -> None:
    (project / "check.py").write_text(
        "import time, pathlib, sys\ntime.sleep(2)\n"
        "sys.exit(0 if pathlib.Path('result.txt').exists() else 1)\n"
    )
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "slow check")
    git(project, "push", "-q", "origin", "main")
    fake_codex.set({"builder": [{"write": {"result.txt": "pass\n"}}], "reviewer": [{}]})
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    seen = []
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        state = store(project).task_state("a") or {}
        if state.get("step") == "recheck" and state.get("worker_pid"):
            seen.append(state["worker_pid"])
        if state.get("status") not in (None, "running"):
            break
        time.sleep(0.1)
    wait_for_runner_exit(project, "a")
    assert seen
    assert store(project).task_state("a")["worker_pid"] is None


def test_setup_command_is_recorded_while_it_runs(project: Path, fake_bin: Path, tmp_path: Path) -> None:
    (project / "uv.lock").write_text("version = 1\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "lock")
    git(project, "push", "-q", "origin", "main")
    slow_uv = tmp_path / "slow_uv.py"
    slow_uv.write_text("import time\ntime.sleep(2)\n")
    make_shim(fake_bin, "uv", slow_uv)
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    seen = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not seen:
        state = store(project).task_state("a") or {}
        if state.get("step") == "setup":
            seen = state.get("worker_pid")
        time.sleep(0.05)
    wait_for_runner_exit(project, "a")
    assert seen
    assert store(project).task_state("a")["worker_pid"] is None
