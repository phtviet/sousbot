from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import conftest
import pytest

from sousbot import background


@pytest.mark.parametrize("breakaway_denied", [False, True])
def test_windows_spawn_has_below_normal_priority(tmp_path, monkeypatch, breakaway_denied):
    calls = []

    def popen(argv, **kwargs):
        calls.append(kwargs)
        if breakaway_denied and len(calls) == 1:
            raise OSError("job forbids breakaway")
        return SimpleNamespace(pid=123)

    monkeypatch.setattr(background, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(background.subprocess, "Popen", popen)
    assert background.spawn_detached(["runner"], tmp_path, tmp_path / "run.log") == 123
    assert len(calls) == (2 if breakaway_denied else 1)
    for call in calls:
        assert call["creationflags"] & 0x00004000
        assert call["creationflags"] & background.CREATE_NO_WINDOW
        assert call["creationflags"] & background.CREATE_NEW_PROCESS_GROUP
    assert calls[0]["creationflags"] & background.CREATE_BREAKAWAY_FROM_JOB
    if breakaway_denied:
        assert not calls[1]["creationflags"] & background.CREATE_BREAKAWAY_FROM_JOB


def test_posix_spawn_raises_child_niceness_only(tmp_path, monkeypatch):
    nice = Mock()
    monkeypatch.setattr(background, "os", SimpleNamespace(name="posix", nice=nice))
    popen = Mock(return_value=SimpleNamespace(pid=123))
    monkeypatch.setattr(background.subprocess, "Popen", popen)
    assert background.spawn_detached(["runner"], tmp_path, tmp_path / "run.log") == 123
    nice.assert_not_called()
    kwargs = popen.call_args.kwargs
    assert kwargs["start_new_session"] is True
    kwargs["preexec_fn"]()
    nice.assert_called_once_with(10)


def test_repo_fixture_copies_one_template_twice(tmp_path, monkeypatch):
    factory = SimpleNamespace(mktemp=lambda name: tmp_path / name)
    real_git = conftest.git
    git = Mock(wraps=real_git)
    monkeypatch.setattr(conftest, "git", git)
    template = conftest.repo_template.__wrapped__(factory)
    first = conftest.repo.__wrapped__(tmp_path / "first", template)
    (first / "README.md").write_text("changed\n", encoding="utf-8")
    real_git(first, "checkout", "-qb", "test-only")
    second = conftest.repo.__wrapped__(tmp_path / "second", template)
    assert first != second != template
    assert (second / "README.md").read_text(encoding="utf-8") == "start\n"
    assert real_git(second, "branch", "--show-current") == "main"
    assert real_git(second, "status", "--porcelain") == ""
    assert real_git(second, "rev-parse", "HEAD") == real_git(template, "rev-parse", "HEAD")
    assert sum(call.args[1] == "init" for call in git.call_args_list) == 1
    assert sum(call.args[1] == "commit" for call in git.call_args_list) == 1


@pytest.mark.parametrize("copy_number", [1, 2])
def test_project_fixture_is_an_isolated_template_copy(project, project_template, copy_number):
    assert project != project_template / "app"
    origin = Path(conftest.git(project, "remote", "get-url", "origin"))
    assert origin == project.parent / "origin.git"
    assert conftest.git(origin, "rev-parse", "main") == conftest.git(project, "rev-parse", "HEAD")
    assert conftest.git(project, "status", "--porcelain") == ""
    (project / "README.md").write_text(str(copy_number), encoding="utf-8")
    conftest.git(project, "checkout", "-qb", "test-only")
    assert (project_template / "app" / "README.md").read_text(encoding="utf-8") == "start\n"
    assert conftest.git(project_template / "app", "branch", "--show-current") == "main"


def test_priority_header_names_windows_class(monkeypatch):
    import ctypes

    kernel32 = SimpleNamespace(GetCurrentProcess=lambda: -1, GetPriorityClass=lambda handle: 0x4000)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr(conftest, "os", SimpleNamespace(name="nt"))
    assert conftest.pytest_report_header() == "Test process priority: BELOW_NORMAL_PRIORITY_CLASS (0x00004000)"


def test_priority_header_names_posix_niceness(monkeypatch):
    nice = Mock(return_value=10)
    monkeypatch.setattr(conftest, "os", SimpleNamespace(name="posix", nice=nice))
    assert conftest.pytest_report_header() == "Test process priority: niceness 10"
    nice.assert_called_once_with(0)


def test_priority_header_reads_current_process():
    header = conftest.pytest_report_header()
    assert header.startswith("Test process priority: ")
    assert "UNKNOWN" not in header
