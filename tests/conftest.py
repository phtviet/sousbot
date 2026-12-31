"""Shared fixtures: fake `codex` and `gh` programs on the PATH."""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

for _user_variable in ("LOGNAME", "USER", "LNAME", "USERNAME"):
    os.environ[_user_variable] = "fictionalaccount"

FAKES = Path(__file__).resolve().parent / "fakes"


def pytest_report_header() -> str:
    if os.name != "nt":
        return f"Test process priority: niceness {os.nice(0)}"
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.GetPriorityClass.argtypes = [ctypes.c_void_p]
    kernel32.GetPriorityClass.restype = ctypes.c_ulong
    priority = kernel32.GetPriorityClass(kernel32.GetCurrentProcess())
    names = {
        0x00000040: "IDLE_PRIORITY_CLASS",
        0x00004000: "BELOW_NORMAL_PRIORITY_CLASS",
        0x00000020: "NORMAL_PRIORITY_CLASS",
        0x00008000: "ABOVE_NORMAL_PRIORITY_CLASS",
        0x00000080: "HIGH_PRIORITY_CLASS",
        0x00000100: "REALTIME_PRIORITY_CLASS",
    }
    return f"Test process priority: {names.get(priority, 'UNKNOWN')} (0x{priority:08X})"


@pytest.fixture(autouse=True)
def windows_git_long_paths(monkeypatch):
    """Keep nested worktree test paths readable by Git on Windows, version 1."""
    if os.name == "nt":
        # Recovery tests pass revision ranges that Git also probes as paths.
        count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{count}", "core.longpaths")
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{count}", "true")
        monkeypatch.setenv("GIT_CONFIG_COUNT", str(count + 1))


@pytest.fixture(autouse=True)
def fast_merge_clock(monkeypatch):
    """Merge waits advance a virtual clock, never wall time."""
    from datetime import timedelta

    from sousbot import merge
    from sousbot.state import now

    current = now()

    def advance(seconds):
        nonlocal current
        current += timedelta(seconds=max(seconds, 1800))

    monkeypatch.setattr(merge, "now", lambda: current)
    monkeypatch.setattr(merge, "sleep", advance)


def make_shim(bin_dir: Path, name: str, script: Path) -> Path:
    """Put a program called `name` on the PATH that runs a Python script."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        shim = bin_dir / f"{name}.cmd"
        shim.write_text(
            f'@echo off\r\n"{sys.executable}" "{script}" %*\r\nexit /b %ERRORLEVEL%\r\n',
            encoding="utf-8",
        )
    else:
        shim = bin_dir / name
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return shim


class FakeCodex:
    def __init__(self, folder: Path) -> None:
        self.scenario_path = folder / "codex-scenario.json"
        self.log_path = folder / "codex-calls.jsonl"

    def set(self, scenario: dict) -> None:
        self.scenario_path.write_text(json.dumps(scenario), encoding="utf-8")
        counts = Path(str(self.scenario_path) + ".counts")
        if counts.exists():
            counts.unlink()

    def calls(self, role: str | None = None) -> list[dict]:
        if not self.log_path.exists():
            return []
        calls = [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines()]
        return [c for c in calls if role is None or c["role"] == role]


@pytest.fixture
def fake_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    return bin_dir


@pytest.fixture
def fake_codex(tmp_path: Path, fake_bin: Path, monkeypatch: pytest.MonkeyPatch) -> FakeCodex:
    make_shim(fake_bin, "codex", FAKES / "fake_codex.py")
    fake = FakeCodex(tmp_path)
    fake.set({})
    monkeypatch.setenv("FAKE_CODEX_SCENARIO", str(fake.scenario_path))
    monkeypatch.setenv("FAKE_CODEX_LOG", str(fake.log_path))
    return fake


def git(cwd: Path, *args: str) -> str:
    import subprocess

    # Fixture pushes seed test remotes, including main; real runner pushes use gitops.
    if args and args[0] == "push":
        args = ("push", "--no-verify", *args[1:])
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def init_repo(path: Path) -> Path:
    """A git repo with one commit, set up the same way on Windows and Ubuntu."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    for key, value in [
        ("user.name", "Test"),
        ("user.email", "test@example.com"),
        ("core.autocrlf", "false"),
        ("commit.gpgsign", "false"),
    ]:
        git(path, "config", key, value)
    (path / "README.md").write_text("start\n", encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "start")
    return path


@pytest.fixture(scope="session")
def repo_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return init_repo(tmp_path_factory.mktemp("repo-template"))


@pytest.fixture
def repo(tmp_path: Path, repo_template: Path) -> Path:
    return Path(shutil.copytree(repo_template, tmp_path / "repo"))


class FakeGitHub:
    def __init__(self, folder: Path) -> None:
        self.state_path = folder / "gh-state.json"
        self.log_path = folder / "gh-calls.jsonl"

    def set(self, state: dict) -> None:
        from sousbot import merge
        from sousbot.state import iso

        state.setdefault("comment_created_at", iso(merge.now()))
        state.setdefault("comment_author", "runner")
        self.state_path.write_text(json.dumps(state), encoding="utf-8")

    def state(self) -> dict:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def add_pr(self, branch: str, state: str = "open", merged: bool = False, base: str = "main",
               sha: str = "") -> int:
        data = self.state()
        number = data.get("next_number", 1)
        data["next_number"] = number + 1
        data.setdefault("pulls", []).append({
            "number": number, "state": state, "merged_at": "2026-12-01T00:00:00Z" if merged else None,
            "title": branch, "body": "", "head": {"ref": branch, "sha": sha}, "base": {"ref": base},
            "html_url": f"https://github.com/acme/app/pull/{number}",
        })
        self.set(data)
        return number

    def calls(self) -> list[dict]:
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def fake_gh(tmp_path: Path, fake_bin: Path, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    make_shim(fake_bin, "gh", FAKES / "fake_gh.py")
    fake = FakeGitHub(tmp_path)
    fake.set({"pulls": [], "comments": {}, "next_number": 1})
    monkeypatch.setenv("FAKE_GH_STATE", str(fake.state_path))
    monkeypatch.setenv("FAKE_GH_LOG", str(fake.log_path))
    monkeypatch.setenv("SOUSBOT_REPO", "acme/app")
    monkeypatch.setattr("sousbot.github.RETRY_SLEEP_S", 0.0)
    return fake


CHECK_SCRIPT = """\
import pathlib, sys
p = pathlib.Path("result.txt")
sys.exit(0 if p.exists() and p.read_text().strip() == "pass" else 1)
"""


def write_tasks(repo: Path, tasks: list[dict], budget: int = 20) -> Path:
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"brief": "docs/briefs/0001-x.md", "worker_run_budget": budget,
                                "tasks": tasks}, indent=2), encoding="utf-8")
    return path


def simple_task(task_id: str, depends_on: list[str] | None = None) -> dict:
    return {
        "id": task_id, "goal": "Make the check pass.", "done_when": "check.py exits 0.",
        "files": ["result.txt"], "depends_on": depends_on or [], "level": "go",
        "test_command": f'"{sys.executable}" check.py',
    }


@pytest.fixture(scope="session")
def project_template(tmp_path_factory: pytest.TempPathFactory, repo_template: Path) -> Path:
    """Seed the project and its remote once per session (once per xdist worker)."""
    folder = tmp_path_factory.mktemp("project-template")
    origin = folder / "origin.git"
    git(folder, "init", "-q", "--bare", "-b", "main", str(origin))
    repo = Path(shutil.copytree(repo_template, folder / "app"))
    (repo / "AGENTS.md").write_text(
        "# App\n\n## sousbot\n\nmap-issue: 90\n\nstop-files:\n- `hooks/**`\n\nstop-commands:\n",
        encoding="utf-8",
    )
    (repo / ".gitignore").write_text(".sousbot/\n", encoding="utf-8")
    (repo / "check.py").write_text(CHECK_SCRIPT, encoding="utf-8")
    write_tasks(repo, [simple_task("a"), simple_task("b", ["a"])])
    from sousbot.init import enable_hook
    assert enable_hook(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "set up")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "main")
    return folder


@pytest.fixture
def project(tmp_path: Path, project_template: Path, fake_codex, fake_gh, monkeypatch) -> Path:
    """A private copy of the app and remote, with per-test fake tool state."""
    origin = tmp_path / "origin.git"
    shutil.copytree(project_template / "origin.git", origin)
    repo = Path(shutil.copytree(project_template / "app", tmp_path / "app"))
    git(repo, "remote", "set-url", "origin", str(origin))
    monkeypatch.setenv("FAKE_GH_REPO", str(repo))
    # Runners started as real processes cannot use a virtual clock: a task that
    # pauses must not keep them waiting for the planner in real time.
    monkeypatch.setenv("SOUSBOT_PLANNER_WAIT_S", "0")
    from sousbot.state import atomic_write_json

    atomic_write_json(repo / ".sousbot/start-checks/0001.json", {
        "format": 1, "project": "acme/app", "brief": "0001",
        "passed_at": "2026-12-01T00:00:00Z", "notes": [], "drops": [],
    })
    return repo


def wait_for_runner_exit(repo: Path, task_id: str, timeout: float = 60) -> None:
    import time

    from sousbot.background import pid_alive
    from sousbot.engine import find_store_for_task

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        store = find_store_for_task(repo, task_id)
        state = store.task_state(task_id) if store else None
        if state and state.get("status") != "running" and not pid_alive(state.get("pid")):
            return
        time.sleep(0.2)
    raise AssertionError(f"runner for {task_id} did not finish")


@pytest.fixture
def merge_engine(tmp_path, fake_gh, monkeypatch):
    from datetime import timedelta

    from sousbot import gitops, merge
    from sousbot.engine import Engine
    from sousbot.state import RunStore, iso
    from sousbot.stoplist import SousbotConfig
    from sousbot.tasks import Task, TaskList
    from sousbot.events import EventSummary
    from sousbot.handoff import build_handoff

    monkeypatch.setattr(gitops, "tree_sha", lambda cwd, commit="HEAD": "tree")
    task = Task(id="a", goal="x", done_when="x", files=["x"], depends_on=[], level="go", test_command="x")
    tasks = TaskList(path=tmp_path / "0001-tasks.json", brief="x", tasks=[task], worker_run_budget=20)
    store = RunStore(tmp_path, "merge")
    # R16: measure push age on the same clock as the merge step.
    store.replace_task("a", {"status": "running", "step": "pr_open", "level": "go", "fix_round": 2,
        "pr": {"number": 1, "url": "url"}, "pushed_sha": "head",
        "base_sha": "base", "reviewed_tree": "tree",
        "pushed_at": iso(merge.now() - timedelta(seconds=601)), "last_recheck": {"verified": "yes"}})
    fake_gh.add_pr("task/0001-a", sha="head")
    data = fake_gh.state()
    data.update(ci={"state": "success", "statuses": [{"state": "success"}]}, checks={"check_runs": []})
    data["comments"]["1"] = []
    fake_gh.set(data)
    engine = Engine(tmp_path, tasks, task, store, SousbotConfig(), tmp_path / "worktree", None)
    stem = engine.save_handoff(build_handoff(
        task="a", role="reviewer", attempt=1, fix_round=2,
        output={"status": "done", "summary": "Checked.", "door": "two-way", "blast_radius": "Task files."},
        events=EventSummary(), worker_exit="0", files_changed=[],
    ))
    engine.update(reviewed_handoff=stem)
    return engine


@pytest.fixture
def unsafe_review_payload():
    """Three stale-review routes, version 1; identical evidence for both merge paths."""
    from test_codex_review import BOT, marker

    def payload(way, at):
        from datetime import timedelta
        from sousbot.state import iso, parse_iso
        before = iso(parse_iso(at) - timedelta(seconds=1))
        after = iso(parse_iso(at) + timedelta(seconds=1))
        data = {"comments": [], "inline": [], "reactions": []}
        if way == "older_thumbs":
            data["comments"] = [marker("old")]
            data["reactions"] = [{"content": "+1", "user": {"login": BOT}, "created_at": after}]
        else:
            data["inline"] = [{"id": 42, "commit_id": "head", "original_commit_id":
                               "old" if way == "moved_inline" else "head",
                               "body": "[P2] Earlier finding", "user": {"login": BOT},
                               "created_at": before}]
            if way == "earlier_same_commit":
                data["comments"] = [{"id": 50, "body": "@codex review", "created_at": at,
                                     "user": {"login": "owner"}},
                                    dict(marker(unresolved=True), updated_at=after)]
        return data
    return payload
