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


def dead_pid(monkeypatch) -> int:
    from sousbot import taskcmd

    # Remove dependence on a freed real process ID, which Windows can reuse.
    pid = -1
    real_pid_alive = taskcmd.pid_alive
    monkeypatch.setattr(taskcmd, "pid_alive",
                        lambda candidate: False if candidate == pid else real_pid_alive(candidate))
    return pid


def test_dead_pid_does_not_spawn_a_process(monkeypatch) -> None:
    from sousbot import taskcmd

    def refuse_spawn(*args, **kwargs):
        pytest.fail("dead PID setup must not spawn a real process")

    monkeypatch.setattr(subprocess, "Popen", refuse_spawn)
    pid = dead_pid(monkeypatch)
    assert not taskcmd.pid_alive(pid)
    assert taskcmd.pid_alive(os.getpid())


@pytest.mark.parametrize("diverged", [False, True], ids=["behind", "diverged"])
def test_local_main_check_refuses_missing_commits(project: Path, tmp_path: Path, diverged) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", git(project, "remote", "get-url", "origin"), str(other))
    for key in ("user.name", "user.email"):
        git(other, "config", key, git(project, "config", key))
    git(other, "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "remote change")
    git(other, "push", "-q", "origin", "main")
    if diverged:
        git(project, "commit", "--allow-empty", "-qm", "local change")
    # origin/main is deliberately stale until start fetches it.
    assert git(project, "rev-parse", "origin/main") != git(other, "rev-parse", "HEAD")

    outcome = start(project, spawn=lambda ctx: pytest.fail("must refuse before spawning"))

    assert outcome.code == 1
    assert "checkout is missing commits on origin/main" in outcome.message
    assert "git switch main" in outcome.message
    assert "git merge --ff-only origin/main" in outcome.message
    assert "sousbot task start again" in outcome.message
    assert not (project / ".sousbot" / "runs").exists()
    assert not (project / ".sousbot" / "worktrees").exists()


@pytest.mark.parametrize("ahead", [False, True], ids=["equal", "ahead"])
def test_local_main_check_passes_and_names_remote_sha(project: Path, ahead) -> None:
    remote_sha = git(project, "rev-parse", "--short", "origin/main")
    if ahead:
        git(project, "commit", "--allow-empty", "-qm", "local change")

    outcome = start(project)

    assert outcome.code == 0
    assert f"Local-main check: HEAD includes origin/main ({remote_sha})" in outcome.message.splitlines()
    assert store(project).task_state("a")["status"] == "running"


def test_local_main_check_fetch_failure_writes_no_state(project: Path) -> None:
    git(project, "remote", "set-url", "origin", str(project / "missing-origin.git"))

    outcome = start(project, spawn=lambda ctx: pytest.fail("must refuse before spawning"))

    assert outcome.code == 1
    assert "fetch" in outcome.message and "does not appear to be a git repository" in outcome.message
    assert not (project / ".sousbot" / "runs").exists()
    assert not (project / ".sousbot" / "worktrees").exists()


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


def test_refuses_dependency_merged_into_other_branch(project: Path, fake_gh) -> None:
    fake_gh.add_pr("task/0001-a", state="closed", merged=True, base="other")
    outcome = start(project, "b")
    assert outcome.code == 1 and "depends on a, which has no merged PR" in outcome.message
    assert store(project).task_state("b") is None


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


def test_local_states(project: Path, monkeypatch) -> None:
    runs = store(project)
    runs.replace_task("a", {"status": "needs_planner", "step": "review"})
    assert "waiting for the planner" in start(project).message
    runs.replace_task("a", {"status": "running", "step": "build", "pid": os.getpid()})
    assert "already running" in start(project).message
    runs.replace_task("a", {"status": "running", "step": "review", "pid": dead_pid(monkeypatch)})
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
        "import json, os, pathlib, sys\n"
        f"open({str(uv_log)!r}, 'a').write(json.dumps({{'argv': sys.argv[1:], 'cwd': os.getcwd(), "
        "'cache': os.environ.get('UV_CACHE_DIR'), 'offline': os.environ.get('UV_OFFLINE'), "
        "'pythons': os.environ.get('UV_PYTHON_INSTALL_DIR'), "
        "'preference': os.environ.get('UV_PYTHON_PREFERENCE')}) + '\\n')\n"
        "if sys.argv[1:2] == ['sync']:\n"
        "    home = pathlib.Path(os.environ.get('UV_PYTHON_INSTALL_DIR') or sys.base_prefix) / 'cpython-3.12'\n"
        "    pathlib.Path('.venv').mkdir(exist_ok=True)\n"
        "    pathlib.Path('.venv', '.gitignore').write_text('*\\n')\n"  # as uv does
        "    pathlib.Path('.venv', 'pyvenv.cfg').write_text(f'home = {home}\\n')\n"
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
    calls = [json.loads(line) for line in uv_log.read_text().splitlines()]
    if os.name == "nt":
        install, *calls = calls
        assert install["argv"] == ["python", "install", "--no-bin", "--no-registry"]
    sync, lock = calls
    assert sync["argv"] == ["sync", "--frozen"]
    assert lock["argv"] == ["lock", "--refresh", "--check"]
    call = sync
    assert Path(call["cwd"]).resolve() == worktree.resolve()
    assert Path(call["cache"]).resolve() == (worktree / ".uv-cache").resolve()
    assert call["offline"] is None
    worker_env = fake_codex.calls("builder")[0]["env"]
    assert worker_env["UV_OFFLINE"] == "1"
    excluded = (project / ".git" / "info" / "exclude").read_text().splitlines()
    assert ".uv-cache/" in excluded
    if os.name == "nt":
        # The worktree's own toolchain, set up on the host and handed to the worker.
        pythons = (worktree / ".uv-python").resolve()
        assert all(Path(c["pythons"]).resolve() == pythons for c in [install, sync, lock])
        assert all(c["preference"] == "only-managed" for c in [install, sync, lock])
        assert (worktree / ".tools" / "uv.cmd").exists()
        assert worker_env["PATH"].split(os.pathsep)[0] == str(worktree.resolve() / ".tools")
        assert Path(worker_env["UV_PYTHON_INSTALL_DIR"]).resolve() == pythons
        assert worker_env["UV_PYTHON_PREFERENCE"] == "only-managed"
        assert Path(worker_env["TEMP"]).resolve() == Path(worker_env["TMP"]).resolve()
        assert Path(worker_env["TEMP"]).resolve() == (worktree / ".tmp").resolve()
        for folder in (".tools/", ".tmp/", ".uv-python/"):
            assert folder in excluded
    else:
        # Other systems: whatever the runner inherited, untouched (CI's setup-uv sets some).
        for name in ("UV_PYTHON_INSTALL_DIR", "UV_PYTHON_PREFERENCE", "TEMP", "TMP"):
            assert worker_env.get(name) == os.environ.get(name), name


@pytest.mark.skipif(os.name != "nt", reason="the worktree toolchain is Windows only")
def test_setup_fails_when_the_venv_uses_a_python_outside_the_worktree(
    project: Path, fake_bin: Path, tmp_path: Path
) -> None:
    (project / "uv.lock").write_text("version = 1\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "lock")
    git(project, "push", "-q", "origin", "main")
    outside_uv = tmp_path / "outside_uv.py"
    outside_uv.write_text(
        "import pathlib, sys\n"
        "if sys.argv[1:2] == ['sync']:\n"
        "    pathlib.Path('.venv').mkdir(exist_ok=True)\n"
        "    pathlib.Path('.venv', 'pyvenv.cfg').write_text(f'home = {sys.base_prefix}\\n')\n"
    )
    make_shim(fake_bin, "uv", outside_uv)
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    state = store(project).task_state("a")
    assert state["status"] == "failed" and "Python outside the worktree" in state["error"]


def test_failed_dependency_install(project: Path, fake_bin: Path, tmp_path: Path) -> None:
    (project / "uv.lock").write_text("version = 1\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "lock")
    git(project, "push", "-q", "origin", "main")
    bad_uv = tmp_path / "bad_uv.py"
    bad_uv.write_text(
        "import sys\n"
        "if sys.argv[1:2] == ['sync']:\n"
        "    sys.stderr.write('error: no network\\n')\n"
        "    sys.exit(2)\n"
    )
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


def test_fresh_reports_what_it_could_not_remove(project: Path, fake_codex, monkeypatch) -> None:
    fake_codex.set({"builder": [{"raw_output": "junk"}, {"raw_output": "junk"}]})
    from sousbot.taskcmd import spawn_runner

    assert start(project, spawn=spawn_runner).code == 0
    wait_for_runner_exit(project, "a")
    before = store(project).task_state("a")
    stuck = str(project / ".sousbot" / "worktrees" / "a" / ".tmp" / "pytest-of-x") + ": Access is denied"
    monkeypatch.setattr("sousbot.taskcmd.remove_worktree", lambda repo_root, worktree: [stuck])
    outcome = start(project, fresh=True)
    assert outcome.code == 1 and stuck in outcome.message
    assert "were kept" in outcome.message
    assert git(project, "branch", "--list", "task/0001-a") != ""
    assert store(project).task_state("a")["status"] == before["status"]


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


def test_worker_of_a_dead_runner_is_stopped_before_restarting(project: Path, monkeypatch) -> None:
    from sousbot.background import pid_alive
    from sousbot.worker import popen_group_kwargs

    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **popen_group_kwargs())
    try:
        store(project).replace_task("a", {"status": "running", "step": "build", "pid": dead_pid(monkeypatch),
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


def test_fresh_stops_a_dead_runners_worker(project: Path, monkeypatch) -> None:
    from sousbot.background import pid_alive
    from sousbot.worker import popen_group_kwargs

    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **popen_group_kwargs())
    try:
        store(project).replace_task("a", {"status": "failed", "step": "build", "pid": dead_pid(monkeypatch),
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


@pytest.mark.parametrize("tool", ["codex", "gh"])
def test_refuses_when_a_required_tool_is_missing(project: Path, monkeypatch, tool) -> None:
    from sousbot import taskcmd

    real = taskcmd.shutil.which
    monkeypatch.setattr(taskcmd.shutil, "which", lambda name, *a, **k: None if name == tool else real(name, *a, **k))
    outcome = start(project)
    assert outcome.code == 1 and f"{tool} not found on PATH" in outcome.message
    assert not (project / ".sousbot" / "worktrees").exists()
