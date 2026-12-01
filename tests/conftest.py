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
