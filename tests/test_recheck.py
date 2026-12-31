import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from conftest import git
from sousbot import gitops
from sousbot.events import EventSummary
from sousbot.handoff import build_handoff, render_markdown
from sousbot.recheck import apply_level, check_handoff, recheck, run_test_command, split_command

CHECK_SCRIPT = """\
import os, sys
open("sandbox-flag.txt", "w").write(os.environ.get("FAKE_SANDBOXED", "0"))
print("tests ran")
sys.exit(int(os.environ.get("CHECK_EXIT", "0")))
"""
TEST_COMMAND = f'"{sys.executable}" check.py'


def add_change(repo: Path, files: dict[str, str]) -> str:
    base = gitops.head_sha(repo)
    (repo / "check.py").write_text(CHECK_SCRIPT, encoding="utf-8")
    for name, content in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    assert gitops.commit_all(repo, "change")
    return base


def make_venv(workdir: Path) -> Path:
    """The worktree's own `.venv` (untracked), as setup makes it; returns its Python."""
    import venv

    from sousbot.recheck import worktree_python

    venv.create(workdir / ".venv", with_pip=False)
    python = worktree_python(workdir)
    assert python.exists()
    return python


def test_passing_tests_in_the_sandbox(repo: Path, fake_codex) -> None:
    base = add_change(repo, {"src/app.py": "x = 1\n"})
    make_venv(repo)
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=["hooks/**"])
    assert result.test.exit_code == 0 and result.verified == "yes"
    assert result.sandboxed == "yes" and result.test.sandbox_note == ""
    assert (repo / "sandbox-flag.txt").read_text() == "1"
    assert result.changed_files == ["check.py", "src/app.py"]
    assert result.stop_files == {} and result.secrets == []
    assert "tests ran" in result.test.output_tail
    sandbox_calls = fake_codex.calls("sandbox")
    assert len(sandbox_calls) == 2
    for call in sandbox_calls:
        assert call["argv"][:8] == [
            "sandbox", "-c", 'windows.sandbox="elevated"', "-P", ":workspace", "-C", str(repo), "--",
        ]


def test_sandbox_probe_uses_the_worktrees_python(repo: Path, fake_codex) -> None:
    python = make_venv(repo)
    run = run_test_command(repo, TEST_COMMAND.replace("check.py", "-c pass"))
    assert run.sandboxed
    probe = fake_codex.calls("sandbox")[0]["argv"]
    program = probe[probe.index("--") + 1]
    assert Path(program) == python
    assert program != sys.executable


def test_sandboxed_program_is_passed_by_full_path(repo: Path, tmp_path: Path, fake_codex) -> None:
    from conftest import make_shim

    make_venv(repo)
    seven = tmp_path / "exit7.py"
    seven.write_text("import sys\nsys.exit(7)\n")
    shim = make_shim(repo / ".tools", "mytool", seven)  # like the worktree's own uv
    path = str(repo / ".tools") + os.pathsep + os.environ["PATH"]
    run = run_test_command(repo, "mytool --flag", env={"PATH": path})
    assert run.sandboxed and run.exit_code == 7
    argv = fake_codex.calls("sandbox")[-1]["argv"]
    program, *rest = argv[argv.index("--") + 1:]
    assert Path(program) == shim and rest == ["--flag"]  # Path: Windows may say .CMD


@pytest.mark.skipif(os.name != "nt", reason="on Windows only the worktree's own Python can run in the sandbox")
def test_without_the_worktrees_python_the_run_is_unsandboxed_and_says_why(repo: Path, fake_codex) -> None:
    base = add_change(repo, {"a.txt": "a\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.verified == "yes" and result.sandboxed == "no"
    assert fake_codex.calls("sandbox") == []
    assert "no Python at" in result.test.sandbox_note and ".venv" in result.test.sandbox_note
    assert "sandboxed: no (no Python at" in result.summary()


@pytest.mark.skipif(os.name == "nt", reason="elsewhere the runner's own Python can probe the sandbox")
def test_without_a_venv_the_run_stays_sandboxed_off_windows(repo: Path, fake_codex) -> None:
    base = add_change(repo, {"a.txt": "a\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.verified == "yes" and result.sandboxed == "yes"
    assert fake_codex.calls("sandbox") != []


def test_failing_tests_mean_not_verified_whatever_the_worker_claims(repo: Path, fake_codex, monkeypatch) -> None:
    monkeypatch.setenv("CHECK_EXIT", "1")
    base = add_change(repo, {"src/app.py": "x = 1\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.test.exit_code == 1 and result.verified == "no"
    claimed = {
        "status": "done", "summary": "Done.", "files_changed": ["src/app.py"],
        "claims": ['pytest printed "5 passed"'], "questions": [], "follow_ups": [],
        "findings": [], "door": "two-way", "blast_radius": "Small.",
    }
    handoff = build_handoff(
        task="t1", role="builder", attempt=1, output=claimed, events=EventSummary(), worker_exit="ok",
        files_changed=result.changed_files, verified_by_runner=result.verified,
        recheck_sandboxed=result.sandboxed, test_exit_code=result.test.exit_code,
    )
    assert handoff["verified_by_runner"] == "no"
    assert "**Verified by runner: no**" in render_markdown(handoff)


def test_without_a_sandbox_the_run_goes_ahead_and_says_so(repo: Path, fake_codex) -> None:
    fake_codex.set({"sandbox": "unavailable"})
    base = add_change(repo, {"a.txt": "a\n"})
    make_venv(repo)
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.verified == "yes" and result.sandboxed == "no"
    assert (repo / "sandbox-flag.txt").read_text() == "0"
    assert "sandbox is not available" in result.test.sandbox_note


def test_without_codex_the_run_goes_ahead_unsandboxed(repo: Path, monkeypatch) -> None:
    folders = {str(Path(shutil.which("git")).parent), str(Path(sys.executable).parent)}
    monkeypatch.setenv("PATH", os.pathsep.join(folders))
    assert shutil.which("codex") is None
    base = add_change(repo, {"a.txt": "a\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.verified == "yes" and result.sandboxed == "no"
    assert result.test.sandbox_note == "codex not found on PATH"


def test_use_sandbox_false_skips_the_probe(repo: Path, fake_codex) -> None:
    base = add_change(repo, {"a.txt": "a\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[], use_sandbox=False)
    assert result.sandboxed == "no" and fake_codex.calls("sandbox") == []


def test_stop_file_changed_makes_the_task_stop_for_good(repo: Path, fake_codex) -> None:
    base = add_change(repo, {"hooks/guard.py": "x\n", "src/a.py": "y\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=["hooks/**"])
    assert result.stop_files == {"hooks/guard.py": ["hooks/**"]}
    level = apply_level("go", result.stop_files)
    assert level == "stop"
    assert apply_level(level, {}) == "stop"
    assert apply_level("go", {}) == "go"


def test_secret_in_the_diff_is_found(repo: Path, fake_codex) -> None:
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    base = add_change(repo, {"settings.py": f"KEY = '{key}'\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert [h.describe() for h in result.secrets] == ["settings.py:1 (AWS access key id)"]
    assert key not in result.summary()


def test_timeout(repo: Path, fake_codex) -> None:
    (repo / "slow.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    run = run_test_command(repo, f'"{sys.executable}" slow.py', use_sandbox=False, timeout_s=1)
    assert run.timed_out and run.exit_code is None


def test_output_log_is_kept_when_asked(repo: Path, tmp_path: Path, fake_codex) -> None:
    base = add_change(repo, {"a.txt": "a\n"})
    log = tmp_path / "run" / "t1-recheck-1.log"
    recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[], log_path=log)
    assert "tests ran" in log.read_text()


def test_default_output_log_never_follows_a_worker_symlink(repo: Path, tmp_path: Path, fake_codex) -> None:
    victim = tmp_path / "outside.txt"
    victim.write_text("keep me")
    try:
        (repo / ".sousbot-test-output.log").symlink_to(victim)
    except OSError:
        pytest.skip("symlinks need extra rights on this system")
    base = add_change(repo, {"a.txt": "a\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=[])
    assert result.verified == "yes" and "tests ran" in result.test.output_tail
    assert victim.read_text() == "keep me"


def test_odd_file_names_still_match_stop_files(repo: Path, fake_codex) -> None:
    name = 'hooks/odd\t"name".py' if os.name != "nt" else "hooks/odd name.py"
    base = add_change(repo, {name: "x\n"})
    result = recheck(repo, base=base, test_command=TEST_COMMAND, stop_globs=["hooks/**"])
    assert name in result.changed_files
    assert name in result.stop_files


def test_env_reaches_the_test_command(repo: Path, fake_codex) -> None:
    (repo / "env.py").write_text("import os,sys\nsys.exit(0 if os.environ.get('UV_OFFLINE') == '1' else 5)\n")
    run = run_test_command(repo, f'"{sys.executable}" env.py', env={"UV_OFFLINE": "1"})
    assert run.exit_code == 0


def test_split_command() -> None:
    assert split_command("uv run pytest -q") == ["uv", "run", "pytest", "-q"]
    assert split_command('"/path with space/python" -m pytest')[0] == "/path with space/python"


def test_invalid_handoff_is_retried_once() -> None:
    good = json.dumps({
        "status": "done", "summary": "s", "files_changed": [], "claims": [], "questions": [],
        "follow_ups": [], "findings": [], "door": "two-way", "blast_radius": "b",
    })
    assert check_handoff(good, 1)[0] is not None
    output, errors, retry = check_handoff("not json", 1)
    assert output is None and errors and retry
    output, errors, retry = check_handoff("not json", 2)
    assert output is None and not retry


def test_changed_files_ignore_uncommitted_work(repo: Path) -> None:
    base = gitops.head_sha(repo)
    (repo / "loose.txt").write_text("x")
    assert gitops.changed_files(repo, base) == []
    assert gitops.has_changes(repo)
    gitops.discard_changes(repo)
    assert not gitops.has_changes(repo)
    assert git(repo, "status", "--porcelain") == ""


def test_output_tail_reads_only_the_end(tmp_path: Path) -> None:
    from sousbot.recheck import read_tail

    big = tmp_path / "big.log"
    big.write_text("".join(f"line {i}\n" for i in range(200_000)))
    tail = read_tail(big)
    assert tail.splitlines()[-1] == "line 199999" and len(tail.splitlines()) == 40


def test_interrupted_recheck_stops_the_test(repo: Path, monkeypatch, tmp_path: Path) -> None:
    import subprocess as sp

    flag = tmp_path / "late.txt"
    (repo / "slow.py").write_text(f"import time\ntime.sleep(2)\nopen({str(flag)!r}, 'w').write('x')\n")
    original_wait = sp.Popen.wait

    def interrupted_wait(self, timeout=None):
        if timeout is not None and timeout > 100:
            raise KeyboardInterrupt
        return original_wait(self, timeout=timeout)

    monkeypatch.setattr(sp.Popen, "wait", interrupted_wait)
    with pytest.raises(KeyboardInterrupt):
        run_test_command(repo, f'"{sys.executable}" slow.py', use_sandbox=False)
    monkeypatch.undo()
    import time

    time.sleep(3)
    assert not flag.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows command-line rules")
def test_windows_quoting_inside_an_argument() -> None:
    assert split_command('python -m pytest --junit-xml="test results.xml"') == [
        "python", "-m", "pytest", "--junit-xml=test results.xml",
    ]
    assert split_command('"C:\\Program Files\\Python\\python.exe" -c "print(1)"') == [
        "C:\\Program Files\\Python\\python.exe", "-c", "print(1)",
    ]


def test_program_is_found_on_the_tests_own_path(repo: Path, tmp_path: Path, monkeypatch) -> None:
    from conftest import make_shim

    runner_bin, test_bin = tmp_path / "runner-bin", tmp_path / "test-bin"
    ok, seven = tmp_path / "exit0.py", tmp_path / "exit7.py"
    ok.write_text("import sys\nsys.exit(0)\n")
    seven.write_text("import sys\nsys.exit(7)\n")
    make_shim(runner_bin, "mytool", ok)  # what the runner itself would find
    make_shim(test_bin, "mytool", seven)  # what the test's own PATH says
    monkeypatch.setenv("PATH", str(runner_bin) + os.pathsep + os.environ.get("PATH", ""))
    path = str(test_bin) + os.pathsep + os.environ["PATH"]
    run = run_test_command(repo, "mytool", env={"PATH": path}, use_sandbox=False)
    assert run.exit_code == 7


def test_relative_path_entries_mean_the_worktree(repo: Path, tmp_path: Path, monkeypatch) -> None:
    from conftest import make_shim

    runner_bin = tmp_path / "runner-bin"
    ok, seven = tmp_path / "exit0.py", tmp_path / "exit7.py"
    ok.write_text("import sys\nsys.exit(0)\n")
    seven.write_text("import sys\nsys.exit(7)\n")
    make_shim(runner_bin, "mytool", ok)
    make_shim(repo / "bin", "mytool", seven)
    monkeypatch.chdir(tmp_path)
    path = "bin" + os.pathsep + str(runner_bin) + os.pathsep + os.environ.get("PATH", "")
    run = run_test_command(repo, "mytool", env={"PATH": path}, use_sandbox=False)
    assert run.exit_code == 7


def test_probe_python_prefers_the_worktree_venv(tmp_path):
    from sousbot.recheck import probe_python, worktree_python
    python = worktree_python(tmp_path)
    python.parent.mkdir(parents=True)
    python.write_text("")
    assert probe_python(tmp_path) == python


def test_probe_python_without_a_venv(tmp_path):
    import os
    import sys
    from sousbot.recheck import probe_python
    if os.name == "nt":
        # The sandbox user cannot run the owner's Python on Windows.
        assert probe_python(tmp_path) is None
    else:
        # Elsewhere a worktree without a .venv keeps its sandbox via the runner's Python.
        assert probe_python(tmp_path) == Path(sys.executable)
