import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from sousbot.state import RunStore, iso, now
from sousbot.taskcmd import format_report, wait_task


def store(tmp_path: Path) -> RunStore:
    return RunStore.for_brief(tmp_path, "0001")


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


def test_running_returns_at_the_timeout_with_activity(tmp_path: Path) -> None:
    runs = store(tmp_path)
    runs.ensure()
    events = runs.workers_dir / "a-01-builder.events.jsonl"
    events.write_text("\n".join(json.dumps(e) for e in [
        {"type": "turn.started"},
        {"type": "item.started", "item": {"id": "1", "type": "command_execution", "command": "uv run pytest"}},
    ]) + "\n")
    runs.replace_task("a", {"status": "running", "step": "build", "pid": os.getpid(), "fix_round": 0,
                            "level": "go", "started_at": iso(now()),
                            "worker": {"role": "builder", "name": "a-01-builder", "events": str(events)}})
    started = time.monotonic()
    result = wait_task(tmp_path, "a", timeout_s=1.5)
    took = time.monotonic() - started
    assert 1.4 <= took < 6.5
    assert result["status"] == "running"
    assert result["activity"]["worker"] == "builder"
    assert result["activity"]["events"] == 2
    assert result["activity"]["running_commands"] == ["uv run pytest"]
    text = format_report(result)
    assert text.splitlines()[0] == "a: running"
    assert "running: uv run pytest" in text


def test_needs_planner_returns_at_once(tmp_path: Path) -> None:
    findings = [{"priority": "P1", "title": f"Bug {i}", "body": "x", "file": "a.py", "line": i}
                for i in range(30)]
    store(tmp_path).replace_task("a", {"status": "needs_planner", "step": "review", "started_at": iso(now()),
                                       "needs": {"kind": "triage", "detail": "30 findings",
                                                 "findings": findings}})
    started = time.monotonic()
    result = wait_task(tmp_path, "a", timeout_s=60)
    assert time.monotonic() - started < 5
    assert result["status"] == "needs_planner" and len(result["needs"]["findings"]) == 30
    text = format_report(result)
    assert len(text.splitlines()) <= 20
    assert "0. P1 Bug 0 (a.py:0)" in text


def test_end_states(tmp_path: Path) -> None:
    runs = store(tmp_path)
    runs.replace_task("a", {"status": "stopped", "step": "push", "reason": "review passed", "brake": None})
    runs.replace_task("b", {"status": "failed", "step": "build", "error": "codex not found on PATH"})
    runs.replace_task("c", {"status": "done", "step": "merged", "pr": {"number": 3, "url": "https://x/3"}})
    assert "reason: review passed" in format_report(wait_task(tmp_path, "a", 30))
    assert "error: codex not found" in format_report(wait_task(tmp_path, "b", 30))
    assert "pr: https://x/3" in format_report(wait_task(tmp_path, "c", 30))


@pytest.mark.parametrize("merged_by", ["runner", "owner"])
def test_wait_reports_final_step_after_merge(merge_engine, fake_gh, monkeypatch, merged_by):
    # R4: previously relied on a go task merging with no review.
    from sousbot import merge

    monkeypatch.setattr(merge, "remove_worktree", lambda engine: [])
    if merged_by == "owner":
        merge_engine.update(level="stop")
        data = fake_gh.state()
        data["pulls"][0].update(merged=True, state="closed")
        fake_gh.set(data)
    else:
        from test_codex_review import marker
        data = fake_gh.state()
        data["comments"]["1"] = [marker()]
        fake_gh.set(data)
    merge_engine.run()

    result = wait_task(merge_engine.repo_root, "a", timeout_s=0)

    assert result["status"] == "done"
    assert result["step"] == "merged"
    assert fake_gh.state()["pulls"][0]["merged"]
    assert bool(fake_gh.state().get("merge_payload")) == (merged_by == "runner")


def test_dead_runner_is_reported_as_failed(tmp_path: Path, monkeypatch) -> None:
    store(tmp_path).replace_task("a", {"status": "running", "step": "review", "pid": dead_pid(monkeypatch)})
    result = wait_task(tmp_path, "a", timeout_s=30)
    assert result["status"] == "failed" and "ended during step review" in result["error"]


def test_unknown_task(tmp_path: Path) -> None:
    result = wait_task(tmp_path, "ghost", timeout_s=30)
    assert result["status"] == "failed" and "no run has a task ghost" in result["error"]


def test_cli_wait_json(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    store(tmp_path).replace_task("a", {"status": "stopped", "step": "push", "reason": "review passed"})
    result = subprocess.run(["sousbot", "task", "wait", "a", "--timeout", "2", "--json"], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0
    assert len(result.stdout.strip().splitlines()) == 1
    assert json.loads(result.stdout)["reason"] == "review passed"


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc")
def test_zombie_runner_is_not_alive() -> None:
    from sousbot.background import _is_zombie, pid_alive

    process = subprocess.Popen([sys.executable, "-c", "pass"])
    deadline = time.monotonic() + 10
    while not _is_zombie(process.pid) and time.monotonic() < deadline:
        time.sleep(0.05)  # finished but not reaped: a zombie
    assert _is_zombie(process.pid)
    stat = Path(f"/proc/{process.pid}/stat").read_text()
    assert stat.split(")")[-1].split()[0] == "Z"
    import sousbot.background as bg

    real_waitpid = bg.os.waitpid
    try:
        bg.os.waitpid = lambda *a: (_ for _ in ()).throw(ChildProcessError())  # as from another process
        assert not pid_alive(process.pid)
    finally:
        bg.os.waitpid = real_waitpid
        process.wait()
