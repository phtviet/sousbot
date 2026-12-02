"""Shared fixtures: fake `codex` and `gh` programs on the PATH."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

FAKES = Path(__file__).resolve().parent / "fakes"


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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return init_repo(tmp_path / "repo")


class FakeGitHub:
    def __init__(self, folder: Path) -> None:
        self.state_path = folder / "gh-state.json"
        self.log_path = folder / "gh-calls.jsonl"

    def set(self, state: dict) -> None:
        self.state_path.write_text(json.dumps(state), encoding="utf-8")

    def state(self) -> dict:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def add_pr(self, branch: str, state: str = "open", merged: bool = False, base: str = "main") -> int:
        data = self.state()
        number = data.get("next_number", 1)
        data["next_number"] = number + 1
        data.setdefault("pulls", []).append({
            "number": number, "state": state, "merged_at": "2026-12-01T00:00:00Z" if merged else None,
            "title": branch, "body": "", "head": {"ref": branch}, "base": {"ref": base},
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
