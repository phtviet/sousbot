import json
import time
from pathlib import Path

import pytest

from sousbot.handoff import QUALITY_WORDS, WORKER_OUTPUT_SCHEMA, parse_worker_output
from sousbot.prompts import builder_prompt, fixer_prompt, reviewer_prompt
from sousbot.tasks import Task
from sousbot.worker import CodexWorker, WorkerError, WorkerRequest

TASK = Task(
    id="t1", goal="Add a parser.", done_when="Parser tests pass.", files=["src/p.py"],
    depends_on=[], level="go", test_command="uv run pytest",
)


def request(tmp_path: Path, role: str = "builder", **extra) -> WorkerRequest:
    workdir = tmp_path / "wt"
    workdir.mkdir(exist_ok=True)
    prompts = {
        "builder": builder_prompt(TASK, "docs/briefs/0001-x.md", workdir),
        "reviewer": reviewer_prompt(TASK, "docs/briefs/0001-x.md", "abc123", "Tests: exit code 0.", workdir),
        "fixer": fixer_prompt(TASK, "docs/briefs/0001-x.md", "abc123", [{"title": "x"}], "Fix it.", workdir),
    }
    return WorkerRequest(
        role=role, task_id="t1", prompt=prompts[role], workdir=workdir,
        out_dir=tmp_path / "run" / "workers", name=f"t1-{role}-1", **extra,
    )


def test_codex_exec_command_line(tmp_path: Path, fake_codex) -> None:
    result = CodexWorker(poll_seconds=0.05).run(request(tmp_path, env={"UV_OFFLINE": "1"}))
    assert result.exit_code == 0 and result.exit_text == "ok"
    (call,) = fake_codex.calls()
    argv = call["argv"]
    assert argv[0] == "exec" and "resume" not in argv
    assert "--json" in argv
    assert argv[argv.index("--sandbox") + 1] == "workspace-write"
    assert "sandbox_workspace_write.network_access=false" in argv
    assert "model_reasoning_effort=medium" in argv
    assert Path(argv[argv.index("--cd") + 1]) == tmp_path / "wt"
    assert Path(argv[argv.index("--output-schema") + 1]) == WORKER_OUTPUT_SCHEMA
    assert argv[-1] == "-"
    assert Path(call["cwd"]).resolve() == (tmp_path / "wt").resolve()
    assert call["env"]["UV_OFFLINE"] == "1"


@pytest.mark.parametrize(("role", "effort"), [("builder", "medium"), ("fixer", "medium"), ("reviewer", "high")])
def test_reasoning_effort_by_role(tmp_path: Path, fake_codex, role: str, effort: str) -> None:
    CodexWorker(poll_seconds=0.05).run(request(tmp_path, role))
    (call,) = fake_codex.calls()
    assert call["role"] == role
    assert f"model_reasoning_effort={effort}" in call["argv"]
    assert call["argv"][call["argv"].index("--sandbox") + 1] == "workspace-write"


def test_events_are_saved_and_read(tmp_path: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{
        "commands": [["uv run pytest", 0]],
        "output": {"summary": "Built it.", "claims": ['pytest printed "3 passed"']},
        "write": {"src/p.py": "x = 1\n"},
    }]})
    req = request(tmp_path)
    result = CodexWorker(poll_seconds=0.05).run(req)
    assert req.events_path.exists()
    assert [(c.command, c.exit_code) for c in result.events.commands] == [("uv run pytest", 0)]
    assert result.events.turns == 1 and result.events.output_tokens == 20
    output, errors = parse_worker_output(result.last_message)
    assert errors == [] and output["summary"] == "Built it."
    assert (tmp_path / "wt" / "src" / "p.py").exists()


def test_each_run_is_a_fresh_session(tmp_path: Path, fake_codex) -> None:
    worker = CodexWorker(poll_seconds=0.05)
    worker.run(request(tmp_path))
    worker.run(request(tmp_path))
    calls = fake_codex.calls()
    assert len(calls) == 2
    assert all(c["argv"][0] == "exec" and "resume" not in c["argv"] for c in calls)


def test_failed_worker(tmp_path: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"exit_code": 3, "raw_output": "oops"}]})
    result = CodexWorker(poll_seconds=0.05).run(request(tmp_path))
    assert result.exit_code == 3 and result.exit_text == "exit code 3"
    assert parse_worker_output(result.last_message)[0] is None


def test_timeout_stops_the_worker(tmp_path: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"silent": True, "sleep": 30}]})
    started = time.monotonic()
    result = CodexWorker(poll_seconds=0.05).run(request(tmp_path, timeout_s=1))
    assert result.timed_out and result.exit_text == "timed out"
    assert time.monotonic() - started < 20


def test_on_poll_is_called_while_waiting(tmp_path: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"sleep": 1}]})
    polls = []
    CodexWorker(poll_seconds=0.05).run(request(tmp_path), on_poll=lambda: polls.append(1))
    assert len(polls) >= 2


def test_missing_codex(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(WorkerError, match="codex not found"):
        CodexWorker().run(request(tmp_path))


def test_unknown_role(tmp_path: Path, fake_codex) -> None:
    req = request(tmp_path)
    req.role = "planner"
    with pytest.raises(WorkerError, match="unknown worker role"):
        CodexWorker().run(req)


def test_prompts_carry_the_rules(tmp_path) -> None:
    for role, prompt in [
        ("builder", builder_prompt(TASK, "brief.md", tmp_path)),
        ("reviewer", reviewer_prompt(TASK, "brief.md", "abc", "Tests passed.", tmp_path)),
        ("fixer", fixer_prompt(TASK, "brief.md", "abc", [{"title": "bug"}], "Fix only the bug.", tmp_path)),
    ]:
        assert prompt.startswith(f"Role: {role}\n")
        assert "Add a parser." in prompt and "uv run pytest" in prompt
        assert all(f'"{w}"' in prompt for w in QUALITY_WORDS)
        assert "git push" in prompt
        assert "status` to\n  `blocked`" in prompt or "`blocked`" in prompt
    reviewer = reviewer_prompt(TASK, "brief.md", "abc123", "Tests passed.", tmp_path)
    assert "git diff abc123 HEAD" in reviewer and "P0" in reviewer and "Do not edit" in reviewer
    fixer = fixer_prompt(TASK, "brief.md", "abc", [{"title": "bug"}], "Fix only the bug.", tmp_path)
    assert '"title": "bug"' in fixer and "Fix only the bug." in fixer


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
def test_prompts_define_one_way_door(tmp_path: Path, role: str) -> None:
    prompt = request(tmp_path, role).prompt
    assert "`one-way` if the change is hard to undo once merged" in prompt
    assert "Adding local records, files or functions is two-way." in prompt
    assert "Deleting data, live writes, publishing, or changing a format others depend on is one-way." in prompt


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
@pytest.mark.parametrize("rule", [
    "Run Python as `uv run python`, never a bare `python`.",
    "For Python longer than one simple expression, pipe a here-string to `uv run python -`, never `python -c`.",
    "If a script file is unavoidable, delete it before handoff, since the runner commits every file left in the worktree.",
    'Read and write text files as UTF-8: in Python, pass `encoding="utf-8"` to `open()`, `read_text()` and `write_text()`.',
    "- `follow_ups`: work that should happen later, outside this task; exclude reviewing or merging this task.",
])
def test_prompts_carry_worker_execution_and_follow_up_rules(tmp_path: Path, role: str, rule: str) -> None:
    prompt = request(tmp_path, role).prompt
    assert rule in prompt


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
@pytest.mark.parametrize(("config", "expected"), [
    (None, False),
    ("[project]\nname = 'example'\n", False),
    ("[tool.ruff]\n", True),
    ("[tool.ruff ]\n", True),
    ("[tool.ruff.lint]\n", True),
    ("[tool]\nruff = {}\n", True),
    ("[tool]\nruff = false\n", True),
    ("[tool.other]\n", False),
    (b"\xff", False),
    ("[tool.ruff]\nbroken = [", False),
    ("tool = 'ruff'\n", False),
    ("tool = ['ruff']\n", False),
])
def test_prompts_require_ruff_only_when_configured(tmp_path, monkeypatch, role, config, expected) -> None:
    monkeypatch.chdir(tmp_path)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    if config is not None:
        pyproject = worktree / "pyproject.toml"
        if isinstance(config, bytes):
            pyproject.write_bytes(config)
        else:
            pyproject.write_text(config, encoding="utf-8")
    prompt = request(tmp_path, role).prompt
    rule = "Run `uv run ruff check` before handoff and report its result."
    assert (rule in prompt) == expected


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
def test_prompts_do_not_read_runner_pyproject(tmp_path, monkeypatch, role) -> None:
    monkeypatch.chdir(tmp_path)
    runner_config = tmp_path / "pyproject.toml"
    runner_config.write_text("[tool.ruff]\n", encoding="utf-8")
    read_text = Path.read_text

    def read_worktree_only(path, *args, **kwargs):
        assert path.resolve() != runner_config.resolve()
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_worktree_only)
    assert "Run `uv run ruff check`" not in request(tmp_path, role).prompt


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
def test_prompts_ignore_unreadable_pyproject(tmp_path, monkeypatch, capsys, role) -> None:
    monkeypatch.chdir(tmp_path)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
    read_text = Path.read_text
    attempted = []

    def unreadable(path, *args, **kwargs):
        if path == worktree / "pyproject.toml":
            attempted.append(path)
            raise PermissionError("unreadable config")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", unreadable)
    assert "Run `uv run ruff check`" not in request(tmp_path, role).prompt
    assert attempted
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("decisions", [None, [], [{
    "task": "t1", "decision": "retry", "ruling": "Use marker",
    "advisor_reason": "Reason marker", "advisor_rejected": "Rejected marker",
    "advisor_report": "advisor/t1-q1.md",
}]])
def test_reviewer_advisor_decision_text_is_unchanged(tmp_path, decisions) -> None:
    prompt = reviewer_prompt(TASK, "brief.md", "base", "checked", tmp_path, decisions)
    decision_text = (
        "1. Task `t1`: retry\n\nruling: Use marker\n\nReason: Reason marker"
        "\n\nRejected option: Rejected marker" if decisions else "None."
    )
    expected = (
        "## Advisor decisions on this task\n\n" + decision_text
        + "\n\nIf you disagree with decision N, report a finding with `advisor_decision` set to N\n"
        "at any priority. Use 0 for a finding that does not disagree with an advisor decision.\n\n"
    )
    assert prompt.split("## Advisor decisions on this task")[1].split("## How to review")[0] == (
        expected.removeprefix("## Advisor decisions on this task")
    )
    assert "  Each finding requires integer `advisor_decision`; use 0 when none applies.\n" in prompt


def test_schema_file_is_valid_json() -> None:
    assert json.loads(WORKER_OUTPUT_SCHEMA.read_text(encoding="utf-8"))["type"] == "object"


def process_alive(pid: int) -> bool:
    # Not tasklist: inside Codex's Windows sandbox it is denied, which would read as "gone".
    from sousbot.background import pid_alive

    return pid_alive(pid)


def test_timeout_applies_even_when_the_worker_never_reads_its_prompt(tmp_path: Path, fake_codex, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_NO_STDIN", "30")
    req = request(tmp_path, timeout_s=1)
    req.prompt = "x" * 2_000_000
    started = time.monotonic()
    result = CodexWorker(poll_seconds=0.05).run(req)
    assert result.timed_out
    assert time.monotonic() - started < 20


def test_interrupted_wait_stops_the_worker(tmp_path: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"sleep": 30}]})

    def interrupt() -> None:
        if fake_codex.calls("builder"):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        CodexWorker(poll_seconds=0.05).run(request(tmp_path), on_poll=interrupt)
    pid = fake_codex.calls("builder")[0]["pid"]
    deadline = time.monotonic() + 10
    while process_alive(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not process_alive(pid)


def test_background_tool_left_by_a_worker_is_stopped(tmp_path: Path, fake_codex) -> None:
    import sys

    late = tmp_path / "wt" / "late.txt"
    writer = tmp_path / "late_writer.py"
    writer.write_text(f"import time\ntime.sleep(2)\nopen({str(late)!r}, 'w').write('x')\n")
    script = tmp_path / "spawn_late_writer.py"
    script.write_text(f"import subprocess, sys\nsubprocess.Popen([sys.executable, {str(writer)!r}])\n")
    fake_codex.set({"builder": [{"spawn": [sys.executable, str(script)]}]})
    CodexWorker(poll_seconds=0.05).run(request(tmp_path))
    time.sleep(3)
    assert not late.exists()


def test_offline_by_default(tmp_path: Path, fake_codex, monkeypatch) -> None:
    monkeypatch.delenv("UV_OFFLINE", raising=False)
    CodexWorker(poll_seconds=0.05).run(request(tmp_path))
    (call,) = fake_codex.calls()
    assert call["env"]["UV_OFFLINE"] == "1"


def test_relative_paths_are_resolved(tmp_path: Path, fake_codex, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "wt").mkdir()
    req = WorkerRequest(
        role="builder", task_id="t1", prompt=builder_prompt(TASK, "b.md", Path("wt")),
        workdir=Path("wt"), out_dir=Path("run"), name="t1-builder-1",
    )
    result = CodexWorker(poll_seconds=0.05).run(req)
    assert result.exit_code == 0
    assert (tmp_path / "run" / "t1-builder-1.last-message.json").exists()
    assert parse_worker_output(result.last_message)[1] == []


def test_prompts_explain_advisor_decision_field(tmp_path):
    for text in [builder_prompt(TASK, "brief.md", tmp_path),
                 fixer_prompt(TASK, "brief.md", "base", [], "", tmp_path)]:
        assert "advisor_decision" in text and "use 0" in text
    text = reviewer_prompt(TASK, "brief.md", "base", "checked", tmp_path)
    assert "Advisor decisions on this task" in text
    assert "advisor_decision" in text and "any priority" in text


GUARD_SWITCHES = [
    ("--ignore-user-config",), ("--ignore-rules",),
    ("--disable", "plugins"), ("--disable", "apps"),
    ("--disable", "image_generation"), ("-c", 'web_search="disabled"'),
]


@pytest.mark.parametrize("switch", GUARD_SWITCHES)
@pytest.mark.parametrize("role", ["builder", "fixer", "reviewer", "plan-review"])
def test_worker_guard_switch(tmp_path, fake_codex, fake_gh, monkeypatch, switch, role):
    if role == "plan-review":
        from sousbot.cli import main
        from sousbot import github
        monkeypatch.setattr(github, "gh_api", lambda path, **kwargs:
                            {"body": "Map", "title": "Map"} if path.endswith("issues/1") else [])
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".git").mkdir()
        (tmp_path / "AGENTS.md").write_text("## sousbot\nmap-issue: 1\n", encoding="utf-8")
        checkpoint = tmp_path / "checkpoint.md"
        checkpoint.write_text("## Planner verdict\nProceed.\n", encoding="utf-8")
        fake_codex.set({"reviewer": [{"raw_output": '{"findings": []}'}]})
        with pytest.raises(SystemExit) as exc:
            main(["review", str(checkpoint)])
        assert exc.value.code == 0
    else:
        CodexWorker(poll_seconds=0.01).run(request(tmp_path, role))
    argv = fake_codex.calls()[0]["argv"]
    assert argv[0] == "exec"
    assert any(tuple(argv[i:i + len(switch)]) == switch for i in range(1, len(argv)))


@pytest.mark.parametrize("role,sandbox", [("builder", "workspace-write"),
    ("fixer", "workspace-write"), ("reviewer", "workspace-write"), ("reviewer", "read-only")])
def test_worker_model_and_sandbox_kind(tmp_path, fake_codex, role, sandbox):
    CodexWorker(poll_seconds=0.01).run(request(tmp_path, role, sandbox=sandbox))
    argv = fake_codex.calls()[0]["argv"]
    for setting in ('model="gpt-6.1-sol"', 'windows.sandbox="elevated"'):
        assert any(argv[i:i + 2] == ["-c", setting] for i in range(len(argv)))


@pytest.mark.parametrize("value", ["gpt-6.1-sol", "elevated"])
def test_worker_settings_have_one_source(value):
    source = Path(__file__).resolve().parents[1] / "src"
    occurrences = [(p, p.read_text(encoding="utf-8").count(value)) for p in source.rglob("*.py")]
    assert sum(count for _, count in occurrences) == 1
    assert next(p.name for p, count in occurrences if count) == "worker.py"
