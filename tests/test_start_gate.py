"""Task-start gate integration, version 1. These tests own their records."""

import json
from pathlib import Path

import pytest

from sousbot import cli, startcheck
from sousbot.state import RunStore
from sousbot.taskcmd import start_task


def command_start():
    with pytest.raises(SystemExit) as result:
        cli.main(["task", "start", "docs/briefs/0001-tasks.json", "a"])
    return result.value.code


@pytest.mark.parametrize("text,reason", [
    ("broken", "Expecting value"), ("", "Expecting value"),
    ("[]", "expected an object"), ('{"tasks": []}', "tasks must be an object"),
    ('{"tasks": {"other": []}}', "task other must be an object"),
    ('{"tasks": {}}', "state read denied"),
])
def test_damaged_run_state_changes_nothing(project, monkeypatch, capsys, text, reason):
    store = RunStore.for_brief(project, "0001")
    store.state_path.parent.mkdir(parents=True, exist_ok=True)
    store.state_path.write_text(text, encoding="utf-8")
    before = {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    if reason == "state read denied":
        read = Path.read_text

        def denied(path, *args, **kwargs):
            if path == store.state_path:
                raise PermissionError("state read denied")
            return read(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", denied)
    monkeypatch.chdir(project)
    monkeypatch.setattr("sousbot.taskcmd.spawn_detached", lambda *a, **kw: pytest.fail("runner started"))
    monkeypatch.setattr("sousbot.taskcmd.notify.sync", lambda *a, **kw: pytest.fail("notice attempted"))
    monkeypatch.setattr("sousbot.taskcmd.claim", lambda *a: pytest.fail("claim attempted"))
    assert command_start() == 1
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert len(output.splitlines()) == 1
    assert "state.json" in output and reason in output
    assert "Traceback" not in output
    assert {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()} == before


@pytest.fixture(autouse=True)
def own_check_record(project):
    """Keep the gate's evidence explicit, independent of the shared fixture."""
    path = project / ".sousbot/start-checks/0001.json"
    path.write_text(json.dumps({"format": 1, "project": "acme/app", "brief": "0001",
                               "passed_at": "2026-12-01T00:00:00Z", "notes": [], "drops": []}),
                    encoding="utf-8")


@pytest.mark.parametrize("kind", ["missing", "foreign", "dropped", "damaged", "other-brief", "wrong-brief"])
@pytest.mark.parametrize("command", [False, True])
def test_gate_refuses_without_pass(project, monkeypatch, kind, command, capsys):
    root = project / ".sousbot" / "start-checks"
    (root / "0001.json").unlink()
    if kind != "missing":
        path = root / ("0002.json" if kind == "other-brief" else "0001.json")
        data = {"format": 1, "project": "other/app" if kind == "foreign" else "acme/app",
                "brief": "0002" if kind in ("other-brief", "wrong-brief") else "0001",
                "passed_at": "2026-12-01T00:00:00Z", "notes": [], "drops": []}
        if kind == "dropped":
            data.update(dropped_at="2026-12-02T00:00:00Z", drop_reason="Pause")
        path.write_text("bad" if kind == "damaged" else json.dumps(data), encoding="utf-8")
    calls = []
    monkeypatch.setattr("sousbot.taskcmd.spawn_detached", lambda *a, **kw: calls.append(a) or 123)
    monkeypatch.chdir(project)
    expected = "refused: brief 0001 has no passed start check; run sousbot start-check 0001"
    for _ in range(2):
        if command:
            assert command_start() == 1
            assert expected in capsys.readouterr().out
        else:
            result = start_task(project, project / "docs/briefs/0001-tasks.json", "a", spawn=lambda ctx: calls.append(ctx))
            assert result.code == 1
            assert expected in result.message
    assert not calls
    assert not RunStore.for_brief(project, "0001").state_path.exists()


def test_gate_existing_state_and_pass(project):
    assert startcheck.gate(project, "0001") is None
    (project / ".sousbot/start-checks/0001.json").unlink()
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {})
    assert startcheck.gate(project, "0001")
    store.update_task("a", status="stopped")
    assert startcheck.gate(project, "0001") is None
    store.state_path.write_text("broken", encoding="utf-8")
    assert startcheck.gate(project, "0001")


@pytest.mark.parametrize("kind", ["dropped", "damaged", "foreign"])
@pytest.mark.parametrize("command", [False, True])
def test_invalid_check_beats_task_status(project, monkeypatch, kind, command, capsys):
    path = project / ".sousbot/start-checks/0001.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if kind == "foreign":
        data["project"] = "other/app"
    elif kind == "dropped":
        data.update(dropped_at="2026-12-02T00:00:00Z", drop_reason="Wait")
    path.write_text("bad" if kind == "damaged" else json.dumps(data), encoding="utf-8")
    store = RunStore.for_brief(project, "0001")
    store.replace_task("a", {"status": "stopped", "step": "setup"})
    before = store.state_path.read_bytes()
    monkeypatch.chdir(project)
    monkeypatch.setattr("sousbot.taskcmd.spawn_detached", lambda *a, **kw: pytest.fail("must not spawn"))
    if command:
        assert command_start() == 1
        assert "has no passed start check" in capsys.readouterr().out
    else:
        result = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                            spawn=lambda ctx: pytest.fail("must not spawn"))
        assert result.code == 1 and "has no passed start check" in result.message
    assert store.state_path.read_bytes() == before


@pytest.mark.parametrize("shape", ["broken", "[]", '{"tasks": {"a": {}}}'])
@pytest.mark.parametrize("command", [False, True])
def test_unreadable_or_statusless_state_starts_nothing(project, monkeypatch, shape, command):
    (project / ".sousbot/start-checks/0001.json").unlink()
    store = RunStore.for_brief(project, "0001")
    store.ensure()
    store.state_path.write_text(shape, encoding="utf-8")
    assert startcheck.gate(project, "0001")
    before = store.state_path.read_bytes()
    monkeypatch.chdir(project)
    monkeypatch.setattr("sousbot.taskcmd.spawn_detached", lambda *a, **kw: pytest.fail("must not spawn"))
    try:
        if command:
            assert command_start() == 1
        else:
            result = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                                spawn=lambda ctx: pytest.fail("must not spawn"))
            assert result.code == 1
    except json.JSONDecodeError:
        assert shape == "broken"
    assert store.state_path.read_bytes() == before


@pytest.mark.parametrize("evidence", ["pass", "task", "real-check"])
def test_valid_evidence_starts_task(project, fake_gh, evidence):
    path = project / ".sousbot/start-checks/0001.json"
    if evidence != "pass":
        path.unlink()
    if evidence == "task":
        RunStore.for_brief(project, "0001").replace_task("b", {"status": "stopped"})
    if evidence == "real-check":
        fake_gh.set({"contents": {"docs/briefs/0001-first.md": "Status: Planned\n"},
                     "ci": {"state": "success", "statuses": [{"state": "success"}]}})
        assert startcheck.check(project, "0001")[0] == 0
    spawned = []
    result = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                        spawn=lambda ctx: spawned.append(ctx.task.id) or 123)
    assert result.code == 0 and spawned == ["a"]


def test_merged_task_precedes_gate(project, fake_gh):
    (project / ".sousbot/start-checks/0001.json").write_text("bad", encoding="utf-8")
    fake_gh.add_pr("task/0001-a", state="closed", merged=True)
    result = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                        spawn=lambda ctx: pytest.fail("already merged"))
    assert result.code == 0 and "already merged" in result.message


def test_refused_empty_folder_is_not_already_started(project, fake_gh, capsys, monkeypatch):
    (project / ".sousbot/start-checks/0001.json").unlink()
    for _ in range(2):
        result = start_task(project, project / "docs/briefs/0001-tasks.json", "a",
                            spawn=lambda ctx: pytest.fail("no pass"))
        assert result.code == 1
    monkeypatch.chdir(project)
    args = cli.build_parser().parse_args(["start-check", "0001"])
    assert args.func(args) == 0
    assert "already started" not in capsys.readouterr().out
