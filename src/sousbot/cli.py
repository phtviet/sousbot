"""Command-line entry point for sousbot."""

from __future__ import annotations

import argparse
import sys
import time
from importlib.metadata import version
from pathlib import Path

from sousbot import notify
from sousbot.engine import DecisionError, apply_decision, find_store_for_task
from sousbot.stoplist import read_config
from sousbot.tasks import TaskListError, check_task_list, read_json


def find_repo_root(start: Path) -> Path | None:
    """Return the nearest folder at or above `start` that holds `.git`."""
    start = start.resolve()
    for folder in [start, *start.parents]:
        if (folder / ".git").exists():
            return folder
    return None


def cmd_status(args: argparse.Namespace) -> int:
    import json
    from sousbot.status import collect, render

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    data = collect(root)
    print(json.dumps(data, ensure_ascii=False) if args.json else render(data))
    return int(bool(data["unread"]))


def cmd_tasks_check(args: argparse.Namespace) -> int:
    path: Path = args.file
    root = find_repo_root(path.parent if path.parent != Path("") else Path.cwd())
    stop_files = read_config(root).stop_files if root else []
    try:
        data = read_json(path)
    except TaskListError as exc:
        print(exc)
        return 1
    warnings: list[str] = []
    errors = check_task_list(data, stop_files, warnings=warnings)
    for warning in warnings:
        print(warning)
    if errors:
        for error in errors:
            print(error)
        print(f"{len(errors)} error(s) in {path}")
        return 1
    assert isinstance(data, dict)
    print(f"{len(data['tasks'])} tasks OK")
    return 0


def cmd_task_decide(args: argparse.Namespace) -> int:
    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    store = find_store_for_task(root, args.id)
    if store is None:
        print(f"no run has a task {args.id}")
        return 1
    try:
        decision = read_json(args.file)
    except TaskListError as exc:
        print(exc)
        return 1
    if not isinstance(decision, dict):
        print(f"{args.file}: the decision must be a JSON object")
        return 1
    deliver_by = time.monotonic() + notify.COMMAND_S
    try:
        state = apply_decision(store, args.id, decision, deliver_by=deliver_by)
    except DecisionError as exc:
        print(f"decision refused: {exc}")
        return 1
    line = f"{args.id}: {state['status']}"
    if state.get("status") == "running":
        line += f", next step {state['step']}"
        if not args.no_continue:
            from sousbot.taskcmd import load_context, spawn_runner

            ctx = load_context(root, Path(state["tasks_file"]), args.id)
            line += f" (runner pid {spawn_runner(ctx)})"
    if state.get("reason"):
        line += f" ({state['reason']})"
    print(line)
    undelivered = notify.pending_keys(store, args.id)
    if undelivered:
        print("not yet posted on the map issue: " + ", ".join(undelivered)
              + " (the next task start, wait or decide retries)")
    if (state.get("needs") or {}).get("kind") == "owner":
        from sousbot.taskcmd import format_report, report

        print(format_report(report(args.id, state)))
    return 0


def cmd_task_advise(args: argparse.Namespace) -> int:
    from sousbot.advise import (
        AdviseError, merge_task, planner_view, post_review, record_verdict, void_verdict,
    )
    from sousbot.github import GitHubError
    from sousbot.gitops import GitError

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    store = find_store_for_task(root, args.id)
    if store is None:
        print(f"no run has a task {args.id}")
        return 1
    try:
        if args.task_command == "advisor-merge":
            merge_task(store, args.id)
            print(f"{args.id}: advisor merge finished")
        elif args.task_command == "advise":
            record_verdict(store, args.id, args.verdict, head=args.head, reason=args.reason)
            print(f"{args.id}: advisor verdict {args.verdict} on {args.head}")
        elif args.task_command in ("post-review", "planner-view"):
            command = post_review if args.task_command == "post-review" else planner_view
            command(store, args.id, args.file)
            print(f"{args.id}: {args.task_command} recorded")
        else:
            void_verdict(store, args.id, head=args.head, reason=args.reason)
            print(f"{args.id}: advisor verdict on {args.head} voided")
    except (AdviseError, GitHubError, GitError, OSError) as exc:
        print(f"advisor command refused: {exc}")
        return 1
    return 0


def cmd_task_start(args: argparse.Namespace) -> int:
    from sousbot.github import GitHubError
    from sousbot.taskcmd import start_task

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    try:
        outcome = start_task(root, args.tasks_file, args.id, fresh=args.fresh)
    except (TaskListError, GitHubError) as exc:
        print(f"refused: {exc}")
        return 1
    print(outcome.message)
    return outcome.code


def cmd_task_wait(args: argparse.Namespace) -> int:
    from sousbot.taskcmd import format_json, format_report, wait_task

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    result = wait_task(root, args.id, args.timeout)
    print(format_json(result) if args.json else format_report(result))
    return 0


def cmd_task_run(args: argparse.Namespace) -> int:
    from sousbot.taskcmd import run_task

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    return run_task(root, args.tasks_file, args.id)


def cmd_init(args: argparse.Namespace) -> int:
    from sousbot.init import initialize
    from sousbot.gitops import git

    result = git(Path.cwd(), "rev-parse", "--show-toplevel", check=False)
    if result.returncode:
        print("not a git repository")
        return 1
    return initialize(Path(result.stdout.strip()))


def cmd_setup(args: argparse.Namespace) -> int:
    from sousbot.setup import check_setup

    return check_setup(args.plugin_root)


def cmd_hook(args: argparse.Namespace) -> int:
    from sousbot.hooks import run_hook

    return run_hook(args.rule)


def cmd_closeout(args: argparse.Namespace) -> int:
    from sousbot.closeout import CloseoutError, draft_closeout
    from sousbot.github import GitHubError

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    try:
        print(draft_closeout(root, args.tasks_file, args.release_version))
    except (CloseoutError, GitHubError, TaskListError, OSError) as exc:
        print(f"close-out refused: {exc}")
        return 1
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    from sousbot.review import review_checkpoint

    return review_checkpoint(args.checkpoint, prepare_only=args.prepare_only, timeout=args.timeout)


def cmd_question(args: argparse.Namespace) -> int:
    from sousbot.github import GitHubError
    from sousbot.gitops import GitError
    from sousbot.questions import QuestionError, QuestionStore

    root = find_repo_root(Path.cwd())
    if root is None:
        print("not in a repository", file=sys.stderr)
        return 1
    store = QuestionStore(root, lambda message: print(message, file=sys.stderr))
    try:
        if args.question_command in ("save", "show"):
            reconfigure = getattr(sys.stdout, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(newline="")
        if args.question_command == "save":
            round_id, text = store.save(Path(args.file))
            sys.stdout.write(text)
            print(round_id, file=sys.stderr)
        elif args.question_command == "show":
            sys.stdout.write(store.show(args.id))
        elif args.question_command == "close":
            store.close(args.reference, args.close_as, to=args.to, reason=args.reason,
                        replaced_by=args.replaced_by, note=args.note)
        else:
            store.none(args.checkpoint, args.reason)
    except (QuestionError, OSError, RuntimeError, TimeoutError, GitHubError, GitError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


def cmd_start_check(args: argparse.Namespace) -> int:
    from sousbot import startcheck

    root = find_repo_root(Path.cwd())
    if root is None:
        print("refused: not a git repository", file=sys.stderr)
        return 1
    code, lines = startcheck.check(root, args.brief, anyway=args.anyway, drop=args.drop)
    for line in lines:
        print(line, file=sys.stderr if code else sys.stdout)
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sousbot")
    parser.add_argument(
        "--version", action="version", version=f"sousbot {version('sousbot')}"
    )
    commands = parser.add_subparsers(dest="command")

    start_check = commands.add_parser("start-check", help="check whether a brief may start")
    start_check.add_argument("brief")
    start_check.add_argument("--anyway")
    start_check.add_argument("--drop")
    start_check.set_defaults(func=cmd_start_check)

    question = commands.add_parser("question", help="save and read local owner questions")
    question_commands = question.add_subparsers(dest="question_command", required=True)
    save = question_commands.add_parser("save")
    save.add_argument("file")
    show = question_commands.add_parser("show")
    show.add_argument("id")
    close = question_commands.add_parser("close")
    close.add_argument("reference")
    close.add_argument("--as", dest="close_as", choices=["answered", "put-off", "withdrawn"], required=True)
    close.add_argument("--to")
    close.add_argument("--reason")
    close.add_argument("--replaced-by")
    close.add_argument("--note")
    none = question_commands.add_parser("none")
    none.add_argument("checkpoint")
    none.add_argument("--reason", required=True)
    for command in (save, show, close, none):
        command.set_defaults(func=cmd_question)

    review = commands.add_parser("review", help="review a planner checkpoint (R4)")
    review.add_argument("checkpoint", type=Path)
    review.add_argument("--prepare-only", action="store_true", help="copy issues without running Codex")
    review.add_argument("--timeout", type=float, default=540, help="seconds (default 540)")
    review.set_defaults(func=cmd_review)

    closeout = commands.add_parser("closeout", help="draft close-out proposals from GitHub (R23)")
    closeout.add_argument("tasks_file", type=Path)
    closeout.add_argument("--version", dest="release_version", required=True)
    closeout.set_defaults(func=cmd_closeout)

    hook = commands.add_parser("hook", help="check a plugin tool request (R20)")
    hook.add_argument("rule", choices=["protected-push", "secrets", "stop-commands"])
    hook.set_defaults(func=cmd_hook)

    init = commands.add_parser("init", help="initialize this repository (R3)")
    init.set_defaults(func=cmd_init)
    setup = commands.add_parser("setup", help="check local tools and GitHub protection (R2)")
    setup.add_argument("--plugin-root", type=Path, help="plugin folder for CLI install and version checks")
    setup.set_defaults(func=cmd_setup)

    status = commands.add_parser("status", help="show the project from this computer")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    tasks = commands.add_parser("tasks", help="work with task lists")
    tasks_commands = tasks.add_subparsers(dest="tasks_command", required=True)
    check = tasks_commands.add_parser("check", help="check a task list (R6)")
    check.add_argument("file", type=Path)
    check.set_defaults(func=cmd_tasks_check)

    task = commands.add_parser("task", help="run one task")
    task_commands = task.add_subparsers(
        dest="task_command", required=True,
        metavar="{start,wait,decide,advise,advisor-void,advisor-merge,post-review,planner-view}"
    )
    advise = task_commands.add_parser("advise", help="record an advisor verdict without merging")
    advise.add_argument("id")
    advise.add_argument("verdict", choices=["merge", "hold"])
    advise.add_argument("--head", required=True)
    advise.add_argument("--reason", required=True)
    advise.set_defaults(func=cmd_task_advise)

    advisor_void = task_commands.add_parser("advisor-void", help="void a recorded advisor verdict")
    advisor_void.add_argument("id")
    advisor_void.add_argument("--head", required=True)
    advisor_void.add_argument("--reason", required=True)
    advisor_void.set_defaults(func=cmd_task_advise)

    advisor_merge = task_commands.add_parser("advisor-merge", help="merge on a recorded advisor verdict")
    advisor_merge.add_argument("id")
    advisor_merge.set_defaults(func=cmd_task_advise)

    for name, help_text in (
        ("post-review", "post a saved advisor review for the owner without a verdict"),
        ("planner-view", "record the digest of the planner's saved view"),
    ):
        command = task_commands.add_parser(name, help=help_text)
        command.add_argument("id")
        command.add_argument("file", type=Path)
        command.set_defaults(func=cmd_task_advise)

    decide = task_commands.add_parser(
        "decide", help="record a planner decision or an owner fix on a stopped open PR",
        description=("Every decision carries decision; unused fields and wrong types are refused. "
                     "Triage fix: findings, ruling, later; reason only when deferring Codex findings. "
                     "Accept: later; reason required on Codex triage, refused otherwise. "
                     "Retry: ruling (required), later. Stop: reason (required), later. "
                     "Owner question: question, options, recommended, later. "
                     "Owner fix at pr_open: changes, ruling; changes items: title, body, file, line.")
    )
    decide.add_argument("id")
    decide.add_argument("file", type=Path, help="decision JSON using the fields listed above")
    decide.add_argument("--no-continue", action="store_true", help=argparse.SUPPRESS)
    decide.set_defaults(func=cmd_task_decide)

    start = task_commands.add_parser("start", help="start a task in the background (R8)")
    start.add_argument("tasks_file", type=Path)
    start.add_argument("id")
    start.add_argument(
        "--fresh", action="store_true",
        help="remove this task's local worktree, branch and progress, and start again",
    )
    start.set_defaults(func=cmd_task_start)

    wait = task_commands.add_parser("wait", help="wait for a task's status (R9)")
    wait.add_argument("id")
    wait.add_argument("--timeout", type=float, default=540, help="seconds (default 540)")
    wait.add_argument("--json", action="store_true", help="print the status as JSON")
    wait.set_defaults(func=cmd_task_wait)

    run = task_commands.add_parser("_run")
    run.add_argument("tasks_file", type=Path)
    run.add_argument("id")
    run.set_defaults(func=cmd_task_run)
    return parser


def main(argv: list[str] | None = None) -> None:
    # Configure both streams before argparse can print help or errors.
    # In-memory streams used by callers may not support reconfiguration.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        sys.exit(0)
    sys.exit(func(args))
