"""Task lists (R5) and their checks (R6).

A task list is `docs/briefs/NNNN-tasks.json`:

    {
      "brief": "docs/briefs/NNNN-name.md",
      "worker_run_budget": 24,
      "tasks": [{"id": ..., "goal": ..., "done_when": ..., "files": [...],
                 "depends_on": [...], "level": "go" | "stop",
                 "test_command": ...}]
    }
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from sousbot.stoplist import normalize_path, stop_file_matches

REQUIRED_TEXT_FIELDS = ("id", "goal", "done_when", "test_command")
LEVELS = ("go", "stop")
MAX_FILES = 10
RELEASE_FILES = {"pyproject.toml", "uv.lock", "CHANGELOG.md", ".claude-plugin/plugin.json"}


class TaskListError(Exception):
    """The task list cannot be read."""


@dataclass
class Task:
    id: str
    goal: str
    done_when: str
    files: list[str]
    depends_on: list[str]
    level: str
    test_command: str
    bootstrap: bool = False
    wide_reason: str | None = None
    pr_note: str | None = None
    loosens_guard: bool = True


@dataclass
class TaskList:
    path: Path
    brief: str
    worker_run_budget: int
    tasks: list[Task] = field(default_factory=list)

    @property
    def number(self) -> str:
        """The NNNN part of `NNNN-tasks.json`."""
        match = re.match(r"(\d+)-", self.path.name)
        if not match:
            raise TaskListError(f"{self.path.name}: name must start with NNNN-")
        return match.group(1)

    def get(self, task_id: str) -> Task:
        for task in self.tasks:
            if task.id == task_id:
                return task
        raise TaskListError(f"no task with id {task_id!r} in {self.path.name}")

    def branch(self, task_id: str) -> str:
        return f"task/{self.number}-{task_id}"


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TaskListError(f"{path}: file not found") from exc
    except json.JSONDecodeError as exc:
        raise TaskListError(f"{path}: not valid JSON (line {exc.lineno})") from exc


def load_task_list(path: Path, stop_files: list[str] | None = None) -> TaskList:
    """Load a task list, raising TaskListError if it does not pass the checks."""
    data = read_json(path)
    errors = check_task_list(data, stop_files or [])
    if errors:
        raise TaskListError("\n".join(errors))
    assert isinstance(data, dict)
    tasks = [
        Task(
            id=t["id"],
            goal=t["goal"],
            done_when=t["done_when"],
            files=list(t["files"]),
            depends_on=list(t["depends_on"]),
            level=t["level"],
            test_command=t["test_command"],
            bootstrap=bool(t.get("bootstrap", False)),
            wide_reason=t.get("wide_reason"),
            pr_note=t.get("pr_note"),
            loosens_guard=t.get("loosens_guard", True),
        )
        for t in data["tasks"]
    ]
    return TaskList(
        path=path,
        brief=str(data.get("brief", "")),
        worker_run_budget=data["worker_run_budget"],
        tasks=tasks,
    )


def check_task_list(
    data: object, stop_files: list[str], *, warnings: list[str] | None = None,
) -> list[str]:
    """Return errors and optionally collect warnings, naming the task and field."""
    if not isinstance(data, dict):
        return ["list: the top level must be a JSON object"]
    errors: list[str] = []
    budget = data.get("worker_run_budget")
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 1:
        errors.append("list, field worker_run_budget: must be a whole number above 0")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        errors.append("list, field tasks: missing or empty")
        return errors

    if len(tasks) > 6 and warnings is not None:
        warnings.append(
            f"warning: {len(tasks)} tasks (more than 6); consider splitting into two briefs "
            "with real use in between"
        )

    names: list[str] = []
    ids: set[str] = set()
    for index, task in enumerate(tasks, start=1):
        if isinstance(task, dict) and isinstance(task.get("id"), str) and task["id"].strip():
            name = task["id"]
            if name in ids:
                errors.append(f"task {name}, field id: used by more than one task")
            ids.add(name)
        else:
            name = f"#{index}"
        names.append(name)

    for name, task in zip(names, tasks):
        if not isinstance(task, dict):
            errors.append(f"task {name}: must be a JSON object")
            continue
        errors.extend(_check_task(name, task, ids, stop_files, warnings))

    errors.extend(_check_cycles(tasks))
    return errors


def _check_task(
    name: str, task: dict, ids: set[str], stop_files: list[str],
    warnings: list[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_TEXT_FIELDS:
        value = task.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"task {name}, field {key}: missing or empty")

    if "loosens_guard" in task and not isinstance(task["loosens_guard"], bool):
        errors.append(f"task {name}, field loosens_guard: must be true or false")

    if "pr_note" in task:
        note = task["pr_note"]
        if not isinstance(note, str) or not note.strip():
            errors.append(f"task {name}, field pr_note: must be a non-empty string")

    level = task.get("level")
    if not isinstance(level, str) or not level.strip():
        errors.append(f"task {name}, field level: missing or empty")
    elif level not in LEVELS:
        errors.append(f"task {name}, field level: must be go or stop, not {level!r}")

    files = task.get("files")
    if not isinstance(files, list) or not files:
        errors.append(f"task {name}, field files: missing or empty")
        files = []
    elif not all(isinstance(f, str) and f.strip() for f in files):
        errors.append(f"task {name}, field files: every entry must be a non-empty path")
        files = [f for f in files if isinstance(f, str)]
    elif bad := [f for f in files if not _is_repo_relative(f)]:
        errors.append(
            f"task {name}, field files: paths must be relative to the repo root: "
            + ", ".join(bad)
        )
        files = []
    elif (count := sum(normalize_path(f) not in RELEASE_FILES for f in files)) > MAX_FILES:
        reason = task.get("wide_reason")
        if (not isinstance(reason, str) or not reason.strip()
                or len(reason.splitlines()) != 1):
            errors.append(
                f"task {name}, field files: has {count} paths, the limit is {MAX_FILES}; "
                "release files are not counted"
            )
        elif warnings is not None:
            warnings.append(
                f"warning: task {name}, field files: has {count} paths "
                f"(more than {MAX_FILES}); release files are not counted; "
                f"wide_reason: {reason.strip()}"
            )

    depends_on = task.get("depends_on")
    if not isinstance(depends_on, list):
        errors.append(f"task {name}, field depends_on: missing (use [] for none)")
    else:
        for dep in depends_on:
            if not isinstance(dep, str) or dep not in ids:
                errors.append(f"task {name}, field depends_on: unknown task id {dep!r}")

    if level == "go" and files:
        matches = stop_file_matches(files, stop_files)
        if matches:
            listed = ", ".join(f"{path} ({', '.join(globs)})" for path, globs in matches.items())
            errors.append(
                f"task {name}, field level: is go but its files match stop-files: {listed}"
            )
    return errors


def _is_repo_relative(path: str) -> bool:
    """False for absolute paths (POSIX, Windows drive or UNC) and paths that leave the repo."""
    clean = path.strip().replace("\\", "/")
    if clean.startswith("/") or re.match(r"^[A-Za-z]:", clean):
        return False
    normalized = normalize_path(clean)
    return normalized != ".." and not normalized.startswith("../")


def _check_cycles(tasks: list) -> list[str]:
    graph: dict[str, list[str]] = {}
    for task in tasks:
        if isinstance(task, dict) and isinstance(task.get("id"), str):
            deps = task.get("depends_on")
            graph[task["id"]] = [d for d in deps if isinstance(d, str)] if isinstance(deps, list) else []

    errors: list[str] = []
    seen_cycles: set[frozenset[str]] = set()
    state: dict[str, int] = {}  # 1 = on the current path, 2 = finished
    path: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        path.append(node)
        for dep in graph.get(node, []):
            if dep not in graph:
                continue
            if state.get(dep) == 1:
                cycle = path[path.index(dep):] + [dep]
                key = frozenset(cycle)
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    errors.append(
                        f"task {cycle[0]}, field depends_on: dependency cycle "
                        + " -> ".join(cycle)
                    )
            elif dep not in state:
                visit(dep)
        path.pop()
        state[node] = 2

    for node in graph:
        if node not in state:
            visit(node)
    return errors
