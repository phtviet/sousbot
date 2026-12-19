import copy
import json
import subprocess
from pathlib import Path

import pytest

from sousbot.tasks import TaskListError, check_task_list, load_task_list

ROOT = Path(__file__).resolve().parents[1]
STOP_FILES = ["hooks/**", "AGENTS.md"]


def task(task_id: str, **changes: object) -> dict:
    base = {
        "id": task_id,
        "goal": "Do a thing.",
        "done_when": "The thing is done.",
        "files": ["src/app.py", "tests/test_app.py"],
        "depends_on": [],
        "level": "go",
        "test_command": "uv run pytest",
    }
    base.update(changes)
    return base


def task_list(*tasks: dict, budget: object = 8) -> dict:
    return {"brief": "docs/briefs/0009-x.md", "worker_run_budget": budget, "tasks": list(tasks)}


def test_valid_list_has_no_errors() -> None:
    data = task_list(task("a"), task("b", depends_on=["a"]), task("c", level="stop", files=["hooks/x"]))
    assert check_task_list(data, STOP_FILES) == []


@pytest.mark.parametrize("fields, expected", [({}, True), ({"loosens_guard": False}, False),
                                              ({"loosens_guard": True}, True)])
def test_loosens_guard_loads(tmp_path: Path, fields: dict, expected: bool) -> None:
    path = tmp_path / "0003-tasks.json"
    path.write_text(json.dumps(task_list(task("a", **fields))), encoding="utf-8")
    assert load_task_list(path).get("a").loosens_guard is expected


@pytest.mark.parametrize("value", ["false", None, 0, 1, [], {}])
def test_loosens_guard_requires_a_boolean(value: object) -> None:
    assert check_task_list(task_list(task("a", loosens_guard=value)), []) == [
        "task a, field loosens_guard: must be true or false"
    ]


@pytest.mark.parametrize("count", [6, 7, 8])
def test_task_count_warning_is_not_an_error(count: int) -> None:
    data = task_list(*(task(f"t{i}") for i in range(count)))
    warnings: list[str] = []
    assert check_task_list(data, STOP_FILES, warnings=warnings) == []
    expected = (
        f"warning: {count} tasks (more than 6); consider splitting into two briefs "
        "with real use in between"
    )
    assert warnings == ([expected] if count > 6 else [])
    assert check_task_list(data, STOP_FILES) == []


@pytest.mark.parametrize("field", ["id", "goal", "done_when", "test_command", "level", "files"])
@pytest.mark.parametrize("value", ["missing", "", "   ", []])
def test_missing_or_empty_field(field: str, value: object) -> None:
    broken = task("a")
    if value == "missing":
        del broken[field]
    else:
        broken[field] = value
    errors = check_task_list(task_list(task("z"), broken), STOP_FILES)
    name = "#2" if field == "id" else "a"
    assert f"task {name}, field {field}: missing or empty" in errors


def test_missing_depends_on() -> None:
    broken = task("a")
    del broken["depends_on"]
    errors = check_task_list(task_list(broken), STOP_FILES)
    assert errors == ["task a, field depends_on: missing (use [] for none)"]


def test_unknown_dependency() -> None:
    errors = check_task_list(task_list(task("a", depends_on=["ghost"])), STOP_FILES)
    assert errors == ["task a, field depends_on: unknown task id 'ghost'"]


def test_dependency_cycle_is_reported_once() -> None:
    data = task_list(
        task("a", depends_on=["c"]),
        task("b", depends_on=["a"]),
        task("c", depends_on=["b"]),
        task("d", depends_on=["a"]),
    )
    errors = check_task_list(data, STOP_FILES)
    assert len(errors) == 1
    assert errors[0].startswith("task a, field depends_on: dependency cycle a -> c -> b -> a")


def test_self_dependency_is_a_cycle() -> None:
    errors = check_task_list(task_list(task("a", depends_on=["a"])), STOP_FILES)
    assert errors == ["task a, field depends_on: dependency cycle a -> a"]


def test_go_task_touching_a_stop_file() -> None:
    errors = check_task_list(task_list(task("a", files=["src/x.py", "hooks/guard.py"])), STOP_FILES)
    assert errors == [
        "task a, field level: is go but its files match stop-files: hooks/guard.py (hooks/**)"
    ]


def test_stop_task_may_touch_stop_files() -> None:
    data = task_list(task("a", level="stop", files=["hooks/guard.py"]))
    assert check_task_list(data, STOP_FILES) == []


def test_unknown_level() -> None:
    errors = check_task_list(task_list(task("a", level="maybe")), STOP_FILES)
    assert errors == ["task a, field level: must be go or stop, not 'maybe'"]


def test_more_than_ten_files() -> None:
    files = [f"src/f{i}.py" for i in range(11)]
    errors = check_task_list(task_list(task("a", files=files)), STOP_FILES)
    assert errors == ["task a, field files: has 11 paths, the limit is 10; release files are not counted"]
    assert check_task_list(task_list(task("a", files=files[:10])), STOP_FILES) == []


def test_wide_task_loads_with_its_reason(tmp_path: Path) -> None:
    path = tmp_path / "0003-tasks.json"
    reason = "One interface must change in all callers together."
    data = task_list(task("wide", files=[f"src/f{i}.py" for i in range(11)], wide_reason=reason))
    assert check_task_list(data, STOP_FILES) == []
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_task_list(path).get("wide").wide_reason == reason


@pytest.mark.parametrize("reason", [None, "", "   ", True, 42, [], "first\nsecond"])
def test_wide_task_requires_a_nonempty_single_line_reason(reason: object) -> None:
    data = task_list(task("wide", files=[f"src/f{i}.py" for i in range(11)], wide_reason=reason))
    errors = check_task_list(data, STOP_FILES)
    assert errors and all("task wide" in error for error in errors)


def test_wide_reason_keeps_stop_file_checks() -> None:
    files = [f"src/f{i}.py" for i in range(10)] + ["hooks/guard.py"]
    errors = check_task_list(task_list(task("wide", files=files, wide_reason="Shared interface.")), STOP_FILES)
    assert len(errors) == 1 and "field level" in errors[0]


def test_duplicate_ids() -> None:
    errors = check_task_list(task_list(task("a"), task("a")), STOP_FILES)
    assert "task a, field id: used by more than one task" in errors


@pytest.mark.parametrize("budget", [None, 0, -1, "24", 2.5, True])
def test_bad_budget(budget: object) -> None:
    data = task_list(task("a"), budget=budget)
    if budget is None:
        del data["worker_run_budget"]
    errors = check_task_list(data, STOP_FILES)
    assert errors == ["list, field worker_run_budget: must be a whole number above 0"]


def test_empty_task_list() -> None:
    assert check_task_list({"worker_run_budget": 4, "tasks": []}, STOP_FILES) == [
        "list, field tasks: missing or empty"
    ]
    assert check_task_list([], STOP_FILES) == ["list: the top level must be a JSON object"]


def test_several_errors_are_all_reported() -> None:
    data = task_list(task("a", goal=""), task("b", depends_on=["x"], level="go", files=["AGENTS.md"]))
    assert len(check_task_list(data, STOP_FILES)) == 3


def test_load_task_list(tmp_path: Path) -> None:
    path = tmp_path / "0003-tasks.json"
    path.write_text(json.dumps(task_list(task("a"), task("b", depends_on=["a"]))), encoding="utf-8")
    loaded = load_task_list(path)
    assert loaded.number == "0003"
    assert loaded.worker_run_budget == 8
    assert loaded.get("b").depends_on == ["a"]
    assert loaded.branch("b") == "task/0003-b"
    with pytest.raises(TaskListError):
        loaded.get("nope")


def test_load_task_list_refuses_an_invalid_list(tmp_path: Path) -> None:
    path = tmp_path / "0003-tasks.json"
    path.write_text(json.dumps(task_list(task("a", goal=""))), encoding="utf-8")
    with pytest.raises(TaskListError, match="field goal"):
        load_task_list(path)


def run_check(path: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sousbot", "tasks", "check", str(path)], cwd=cwd, capture_output=True, text=True
    )


def make_repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "AGENTS.md").write_text(
        "# App\n\n## sousbot\n\nstop-files:\n- `hooks/**`\n\nstop-commands:\n", encoding="utf-8"
    )
    (tmp_path / "docs" / "briefs").mkdir(parents=True)
    return tmp_path


def test_cli_valid_list(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    path.write_text(json.dumps(task_list(task("a"), task("b"))), encoding="utf-8")
    result = run_check(path, repo)
    assert result.returncode == 0
    assert result.stdout == "2 tasks OK\n"


@pytest.mark.parametrize("count", [6, 7])
def test_cli_task_count_warning(tmp_path: Path, count: int) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    path.write_text(
        json.dumps(task_list(*(task(f"t{i}") for i in range(count)))), encoding="utf-8",
    )
    result = run_check(path, repo)
    assert result.returncode == 0, result.stdout + result.stderr
    warning = (
        f"warning: {count} tasks (more than 6); consider splitting into two briefs "
        "with real use in between\n"
    )
    assert result.stdout == (warning if count > 6 else "") + f"{count} tasks OK\n"


def test_cli_task_count_warning_keeps_errors(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    data = task_list(task("broken", goal=""), *(task(f"t{i}") for i in range(6)))
    path.write_text(json.dumps(data), encoding="utf-8")
    result = run_check(path, repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert (
        "warning: 7 tasks (more than 6); consider splitting into two briefs "
        "with real use in between\n"
    ) in result.stdout
    assert "task broken, field goal: missing or empty\n" in result.stdout
    assert "tasks OK" not in result.stdout


def test_cli_wide_task_warns_and_passes(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    reason = "One interface must change in all callers together."
    path.write_text(json.dumps(task_list(task(
        "wide", files=[f"src/f{i}.py" for i in range(11)], wide_reason=reason,
    ))), encoding="utf-8")
    result = run_check(path, repo)
    assert result.returncode == 0, result.stdout
    assert "warning: task wide, field files: has 11 paths" in result.stdout
    assert "release files are not counted" in result.stdout
    assert reason in result.stdout
    assert result.stdout.endswith("1 tasks OK\n")


def test_cli_wide_task_without_reason_fails(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    path.write_text(json.dumps(task_list(task(
        "wide", files=[f"src/f{i}.py" for i in range(11)],
    ))), encoding="utf-8")
    result = run_check(path, repo)
    assert result.returncode == 1
    assert "task wide, field files: has 11 paths, the limit is 10" in result.stdout


def test_cli_uses_the_repo_stop_list(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo / "docs" / "briefs" / "0001-tasks.json"
    path.write_text(json.dumps(task_list(task("a", files=["hooks/x.py"]))), encoding="utf-8")
    result = run_check(path, repo)
    assert result.returncode == 1
    assert "task a, field level: is go but its files match stop-files" in result.stdout


def test_cli_bad_json(tmp_path: Path) -> None:
    path = tmp_path / "0001-tasks.json"
    path.write_text("{not json", encoding="utf-8")
    result = run_check(path, tmp_path)
    assert result.returncode == 1
    assert "not valid JSON" in result.stdout


def test_current_briefs_task_list_passes() -> None:
    # Archived go tasks can touch files protected by a later brief's stop rules.
    result = run_check(ROOT / "docs" / "briefs" / "0010-tasks.json", ROOT)
    assert result.returncode == 0, result.stdout
    assert result.stdout.endswith("tasks OK\n")


def test_check_does_not_change_its_input() -> None:
    data = task_list(task("a"))
    before = copy.deepcopy(data)
    check_task_list(data, STOP_FILES)
    assert data == before


def test_stop_file_spelled_another_way_is_still_caught() -> None:
    errors = check_task_list(task_list(task("a", files=["src/../AGENTS.md"])), STOP_FILES)
    assert errors == [
        "task a, field level: is go but its files match stop-files: AGENTS.md (AGENTS.md)"
    ]


@pytest.mark.parametrize(
    "path",
    ["/workspace/sousbot/AGENTS.md", "C:\\work\\sousbot\\AGENTS.md", "c:/x/AGENTS.md",
     "\\\\server\\share\\AGENTS.md", "../other/AGENTS.md", "src/../../AGENTS.md"],
)
def test_paths_outside_the_repo_or_absolute_are_refused(path: str) -> None:
    errors = check_task_list(task_list(task("a", files=["src/x.py", path])), STOP_FILES)
    assert errors == [f"task a, field files: paths must be relative to the repo root: {path}"]



@pytest.mark.parametrize("note", ["", "   ", "\n\t", None, False, 42, [], {}])
def test_pr_note_must_be_a_nonempty_string(note: object) -> None:
    errors = check_task_list(task_list(task("a", pr_note=note)), STOP_FILES)
    assert errors == ["task a, field pr_note: must be a non-empty string"]


@pytest.mark.parametrize("count", [10, 11])
def test_release_files_are_not_counted(count: int) -> None:
    release_files = ["pyproject.toml", "uv.lock", "CHANGELOG.md", ".claude-plugin/plugin.json"]
    files = [f"src/f{i}.py" for i in range(count)] + release_files
    data = task_list(task("a", files=files))
    warnings = []
    errors = check_task_list(data, STOP_FILES, warnings=warnings)
    assert warnings == []
    if count == 10:
        assert errors == []
    else:
        assert errors == [
            "task a, field files: has 11 paths, the limit is 10; release files are not counted"
        ]
        data["tasks"][0]["wide_reason"] = "One interface changes together."
        assert check_task_list(data, STOP_FILES, warnings=warnings) == []
        assert len(warnings) == 1
        assert "has 11 paths" in warnings[0]
        assert "release files are not counted" in warnings[0]
