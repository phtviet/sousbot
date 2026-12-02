"""Command-line entry point for sousbot."""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import version
from pathlib import Path

from sousbot.stoplist import read_config
from sousbot.tasks import TaskListError, check_task_list, read_json


def find_repo_root(start: Path) -> Path | None:
    """Return the nearest folder at or above `start` that holds `.git`."""
    start = start.resolve()
    for folder in [start, *start.parents]:
        if (folder / ".git").exists():
            return folder
    return None


def cmd_tasks_check(args: argparse.Namespace) -> int:
    path: Path = args.file
    root = find_repo_root(path.parent if path.parent != Path("") else Path.cwd())
    stop_files = read_config(root).stop_files if root else []
    try:
        data = read_json(path)
    except TaskListError as exc:
        print(exc)
        return 1
    errors = check_task_list(data, stop_files)
    if errors:
        for error in errors:
            print(error)
        print(f"{len(errors)} error(s) in {path}")
        return 1
    assert isinstance(data, dict)
    print(f"{len(data['tasks'])} tasks OK")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sousbot")
    parser.add_argument(
        "--version", action="version", version=f"sousbot {version('sousbot')}"
    )
    commands = parser.add_subparsers(dest="command")

    tasks = commands.add_parser("tasks", help="work with task lists")
    tasks_commands = tasks.add_subparsers(dest="tasks_command", required=True)
    check = tasks_commands.add_parser("check", help="check a task list (R6)")
    check.add_argument("file", type=Path)
    check.set_defaults(func=cmd_tasks_check)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        sys.exit(0)
    sys.exit(func(args))
