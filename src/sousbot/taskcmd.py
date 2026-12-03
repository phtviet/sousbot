"""`sousbot task start`, `task wait` and the background runner (R8, R9).

`task start` checks the task against GitHub and the brakes, records it as
running and starts the runner in the background, returning at once. The
runner's first step (setup) creates the worktree from origin/main and installs
dependencies with `uv sync --frozen`, so that every later step can run
offline in the sandbox. On Windows, setup first gives the worktree its own uv
and Python (see `sousbot.worktree`).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from sousbot import gitops, github, notify
from sousbot.background import pid_alive, runner_argv, spawn_detached
from sousbot.brakes import RESUMABLE_BRAKES, budget_reason, stop_file_reason
from sousbot.engine import (
    DONE,
    FAILED,
    NEEDS_PLANNER,
    RUNNING,
    STOPPED,
    Engine,
    find_store_for_task,
    resume_after_brake,
    worker_runs_counted,
)
from sousbot.events import parse_events_file
from sousbot.state import RunStore, iso, now, parse_iso
from sousbot.stoplist import SousbotConfig, read_config
from sousbot.tasks import Task, TaskList, load_task_list
from sousbot.proctree import kill_tree, start_process, stop_process_tree
from sousbot.worker import CodexWorker
from sousbot.worktree import (
    excluded_folders,
    exclude_in_worktree,
    install_uv,
    own_toolchain,
    remove_worktree,
    setup_commands,
    setup_env,
    venv_problem,
)

WAIT_DEFAULT_S = 540
WAIT_POLL_S = 1.0
SYNC_TIMEOUT_S = 20 * 60
MAX_LINES = 20
NOTIFIER_MAX_S = 24 * 60 * 60
# Steps that talk to the network; a failure there can be retried with task start.
RETRYABLE_STEPS = ("setup", "push", "pr", "pr_open", "merged_cleanup")


@dataclass
class Outcome:
    code: int
    message: str


@dataclass
class TaskContext:
    repo_root: Path
    tasks_path: Path
    tasks: TaskList
    task: Task
    config: SousbotConfig
    store: RunStore

    @property
    def branch(self) -> str:
        return self.tasks.branch(self.task.id)

    @property
    def worktree(self) -> Path:
        return self.repo_root / ".sousbot" / "worktrees" / self.task.id


def load_context(repo_root: Path, tasks_path: Path, task_id: str) -> TaskContext:
    config = read_config(repo_root)
    if not tasks_path.is_absolute():
        tasks_path = (Path.cwd() / tasks_path).resolve()
    tasks = load_task_list(tasks_path, config.stop_files)
    task = tasks.get(task_id)
    store = RunStore.for_brief(repo_root, tasks.number)
    return TaskContext(repo_root, tasks_path, tasks, task, config, store)


def spawn_runner(ctx: TaskContext) -> int:
    log = ctx.store.workers_dir / f"{ctx.task.id}-runner.log"
    argv = runner_argv("task", "_run", str(ctx.tasks_path), ctx.task.id)
    pid = spawn_detached(argv, ctx.repo_root, log)
    ctx.store.update_task(ctx.task.id, pid=pid)
    return pid


# task start


CLAIM_STALE_S = 120


@contextmanager
def claim(ctx: TaskContext) -> Iterator[bool]:
    """Only one `task start` at a time may decide about a task and start its runner."""
    ctx.store.ensure()
    path = ctx.store.path / f"start-{ctx.task.id}.lock"
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > CLAIM_STALE_S:
                    path.unlink()
                    continue
            except FileNotFoundError:
                continue
            yield False
            return
    else:
        yield False
        return
    try:
        yield True
    finally:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def start_task(
    repo_root: Path,
    tasks_path: Path,
    task_id: str,
    *,
    fresh: bool = False,
    spawn: Callable[[TaskContext], int] = spawn_runner,
) -> Outcome:
    ctx = load_context(repo_root, tasks_path, task_id)
    try:
        with claim(ctx) as claimed:
            if not claimed:
                return Outcome(1, f"refused: another sousbot task start for {task_id} is in progress")
            return _start_claimed(ctx, repo_root, task_id, fresh, spawn)
    finally:
        if notify.pending_keys(ctx.store, task_id):
            if not (ctx.store.task_state(task_id) or {}).get("tasks_file"):
                ctx.store.update_task(task_id, tasks_file=str(ctx.tasks_path))
            ensure_notifier(ctx.store, task_id)


def _start_claimed(
    ctx: TaskContext,
    repo_root: Path,
    task_id: str,
    fresh: bool,
    spawn: Callable[[TaskContext], int],
) -> Outcome:
    reason = stop_file_reason(repo_root)
    if reason:
        ctx.store.append_log({"type": "brake", "task": task_id, "brake": "stop_file",
                              "reason": reason, "at": iso(now())})
        return Outcome(1, f"refused: {reason}")

    slug = github.repo_slug(repo_root)
    pr_state, pr = github.task_pr_state(slug, ctx.branch)
    local = ctx.store.task_state(task_id)
    if pr_state == "merged":
        if (local and local.get("step") in ("pr_open", "merged_cleanup") and local.get("status") != DONE
                and (local.get("pr") or {}).get("number") == pr.number):
            if local.get("status") == RUNNING and runner_alive(local):
                return Outcome(1, f"refused: {task_id} is already running")
            ctx.store.update_task(task_id, status=RUNNING, step="merged_cleanup", error=None, runner=None)
            pid = spawn(ctx)
            return Outcome(0, f"{task_id}: resuming merged PR cleanup (pid {pid})")
        return Outcome(0, f"{task_id}: already merged ({pr.url})")

    for dep in ctx.task.depends_on:
        dep_state, _ = github.task_pr_state(slug, ctx.tasks.branch(dep))
        if dep_state != "merged":
            return Outcome(1, f"refused: {task_id} depends on {dep}, which has no merged PR")

    local = ctx.store.task_state(task_id)
    if pr_state == "open":
        ours = local is not None and (local.get("pr") or {}).get("number") == pr.number
        if (
            not ours
            and local is not None
            and local.get("step") == "pr"
            and pr.head_sha
            and pr.head_sha == local.get("pushed_sha")
        ):
            # This run opened it, but the answer was lost before it was recorded.
            ctx.store.update_task(task_id, pr={"number": pr.number, "url": pr.url})
            ours = True
        if not ours:
            return Outcome(
                1, f"refused: an open PR for this task already exists from another run: {pr.url}"
            )

    used = worker_runs_counted(ctx.store)
    reason = budget_reason(used, ctx.tasks.worker_run_budget)
    finishing = (local is not None and not fresh and local.get("step") in ("push", "pr", "pr_open")
                 and local.get("status") in (RUNNING, FAILED))
    if reason and not finishing:
        ctx.store.append_log({"type": "brake", "task": task_id, "brake": "budget",
                              "reason": reason, "at": iso(now())})
        return Outcome(1, f"refused: {reason}")

    if local is not None and fresh:
        if pr_state == "open":
            return Outcome(1, f"refused: --fresh would abandon the open PR {pr.url}")
        if local.get("status") == RUNNING and runner_alive(local):
            return Outcome(1, f"refused: {task_id} is running (pid {local.get('pid')})")
        other = _foreign_worktree_branch(ctx)
        if other is not None:
            return Outcome(
                1,
                f"refused: {ctx.worktree} is on {other!r}, which is not this task's branch "
                f"{ctx.branch!r}; --fresh never removes another task's worktree",
            )
        if local.get("worker_pid"):
            stop_process_tree(int(local["worker_pid"]))  # a dead runner's worker
        left = _remove_local_work(ctx)
        if left:
            return Outcome(
                1,
                f"failed: could not remove all of {ctx.worktree}; left in place: "
                + "; ".join(left)
                + f". The branch {ctx.branch} and the task's progress were kept. Remove what is "
                "left by hand, run git worktree prune, then run sousbot task start --fresh again.",
            )
        local = None
        # The owner abandons this attempt: remember its remote commit, the only one
        # the next push may replace.
        remote = gitops.git(
            ctx.repo_root, "ls-remote", "origin", f"refs/heads/{ctx.branch}", check=False
        ).stdout.split()
        abandoned_remote_sha = remote[0] if remote else None
    else:
        abandoned_remote_sha = None

    if local is not None:
        status = local.get("status")
        if status == RUNNING:
            if runner_alive(local):
                return Outcome(1, f"refused: {task_id} is already running (pid {local.get('pid')})")
            if local.get("worker_pid"):
                # The dead runner's worker may still be running in the worktree.
                stop_process_tree(int(local["worker_pid"]))
                ctx.store.update_task(task_id, worker_pid=None)
            pid = spawn(ctx)
            return Outcome(0, f"{task_id}: the runner had ended; continuing at step {local.get('step')} (pid {pid})")
        if status == NEEDS_PLANNER:
            return Outcome(1, f"refused: {task_id} is waiting for the planner: use sousbot task decide")
        if status == FAILED and local.get("step") in RETRYABLE_STEPS:
            # GitHub or the network failed; the work itself is done, so carry on.
            ctx.store.update_task(task_id, status=RUNNING, error=None, runner=None)
            pid = spawn(ctx)
            return Outcome(
                0, f"{task_id}: continuing at step {local.get('step')} after: {local.get('error')} (pid {pid})"
            )
        if status == STOPPED and local.get("brake") in RESUMABLE_BRAKES:
            state = resume_after_brake(ctx.store, task_id)
            pid = spawn(ctx)
            return Outcome(0, f"{task_id}: resumed at step {state['step']} (pid {pid})")
        detail = local.get("reason") or local.get("error") or ""
        return Outcome(
            1,
            f"refused: {task_id} is {status}: {detail}. "
            "Use --fresh to start it again from the beginning.",
        )

    ctx.store.replace_task(task_id, {
        "status": RUNNING,
        "step": "setup",
        "fix_round": 0,
        "level": ctx.task.level,
        "branch": ctx.branch,
        "worktree": str(ctx.worktree.relative_to(repo_root).as_posix()),
        "tasks_file": str(ctx.tasks_path),
        "started_at": iso(now()),
        "abandoned_remote_sha": abandoned_remote_sha,
    })
    pid = spawn(ctx)
    return Outcome(0, f"{task_id}: started on {ctx.branch} in {ctx.worktree} (pid {pid})")


def _foreign_worktree_branch(ctx: TaskContext) -> str | None:
    """The branch of an existing worktree at the task's path, if it is not ours."""
    if not ctx.worktree.exists():
        return None
    result = gitops.git(ctx.worktree, "rev-parse", "--abbrev-ref", "HEAD", check=False)
    current = result.stdout.strip() if result.returncode == 0 else "(unknown)"
    return None if current == ctx.branch else current


def _remove_local_work(ctx: TaskContext) -> list[str]:
    """Remove the task's worktree, branch and progress. Returns what could not be
    removed; then the branch and progress are kept."""
    left = remove_worktree(ctx.repo_root, ctx.worktree)
    if left:
        return left
    if gitops.git(ctx.repo_root, "rev-parse", "--verify", "--quiet", f"refs/heads/{ctx.branch}", check=False).returncode == 0:
        gitops.git(ctx.repo_root, "branch", "-D", ctx.branch)
    ctx.store.replace_task(ctx.task.id, {"status": "removed"})
    return []


# the background runner


def make_engine(ctx: TaskContext) -> Engine:
    engine = Engine(
        repo_root=ctx.repo_root,
        tasks=ctx.tasks,
        task=ctx.task,
        store=ctx.store,
        config=ctx.config,
        worktree=ctx.worktree,
        worker=CodexWorker(),
    )
    engine.handlers["setup"] = lambda state: step_setup(engine, ctx)
    return engine


def runner_alive(state: dict) -> bool:
    pid = state.get("pid")
    return pid != state.get("notifier_pid") and pid_alive(pid)


def ensure_notifier(store: RunStore, task_id: str) -> int | None:
    """Start a delivery-only process when this task has no live notifier."""
    store.ensure()
    with store._lock(store.path / f"notifier-{task_id}.lock"):
        state = store.task_state(task_id) or {}
        if pid_alive(state.get("notifier_pid")):
            return state["notifier_pid"]
        if not notify.pending_keys(store, task_id):
            return None
        argv = runner_argv("task", "_run", state["tasks_file"], task_id, "--notify-only")
        pid = spawn_detached(argv, store.repo_root, store.workers_dir / f"{task_id}-notifier.log")
        store.update_task(task_id, notifier_pid=pid)
        return pid


def watch_notifications(store: RunStore, task_id: str) -> None:
    """Retry delivery without advancing the task, for at most 24 hours."""
    store.ensure()
    lock = store.path / f"notifier-{task_id}.lock"
    pid = os.getpid()
    with store._lock(lock):
        state = store.task_state(task_id) or {}
        other = state.get("notifier_pid")
        if other != pid and pid_alive(other):
            return
        store.update_task(task_id, notifier_pid=pid)
    deadline = time.monotonic() + NOTIFIER_MAX_S
    try:
        while True:
            notify.sync(store)
            store.write_summary()
            # Coordinate exit with task decide starting a replacement watcher.
            with store._lock(lock):
                pending = notify.pending_keys(store, task_id)
                if not pending or time.monotonic() >= deadline:
                    if pending:
                        store.append_log({"type": "notification_abandoned", "task": task_id,
                                          "keys": pending, "at": iso(now())})
                    store.update_task(task_id, notifier_pid=None)
                    return
            time.sleep(WAIT_POLL_S)
    finally:
        with store._lock(lock):
            if (store.task_state(task_id) or {}).get("notifier_pid") == pid:
                store.update_task(task_id, notifier_pid=None)


def run_task(
    repo_root: Path, tasks_path: Path, task_id: str, *,
    watch_planner: bool = False, notify_only: bool = False,
) -> int:
    ctx = load_context(repo_root, tasks_path, task_id)
    if notify_only:
        watch_notifications(ctx.store, task_id)
        return 0
    state = make_engine(ctx).run()
    if watch_planner:
        watch_notifications(ctx.store, task_id)
    return 0 if state.get("status") in (DONE, STOPPED, NEEDS_PLANNER) else 1


def _run_tracked(
    engine: Engine, argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float
) -> tuple[int | None, str]:
    """Run a setup command in its own process group, recorded so that `task start`
    can stop it if this runner dies. Returns (exit code or None on timeout, output tail)."""
    with tempfile.TemporaryFile() as output:
        process = start_process(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=output,
            stderr=subprocess.STDOUT,
        )
        engine.update(worker_pid=process.pid)
        code: int | None = None
        try:
            code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            kill_tree(process)
            engine.update(worker_pid=None)
        output.seek(0)
        text = output.read().decode("utf-8", errors="replace").strip()
    return code, "\n".join(text.splitlines()[-5:])


def step_setup(engine: Engine, ctx: TaskContext) -> None:
    """Create the worktree from origin/main and install dependencies (online, once)."""
    worktree = ctx.worktree
    if worktree.exists():
        current = gitops.git(worktree, "rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip()
        if current != ctx.branch:
            engine.update(
                status=FAILED,
                error=(
                    f"setup: {worktree} is on {current or 'no branch'!r}, not {ctx.branch!r}; "
                    "remove that worktree first (git worktree remove)"
                ),
            )
            return
    else:
        last = ""
        for attempt in range(3):
            result = gitops.git(ctx.repo_root, "fetch", "-q", "origin", "main", check=False)
            if result.returncode == 0:
                break
            last = result.stderr.strip()
            time.sleep(2 * (attempt + 1))
        else:
            raise gitops.GitError(f"git fetch origin main failed: {last}")
        gitops.git(ctx.repo_root, "worktree", "add", "-q", "-b", ctx.branch, str(worktree), "origin/main")
    for pattern in excluded_folders():
        exclude_in_worktree(worktree, pattern)
    if (worktree / "uv.lock").exists():
        uv = shutil.which("uv")
        if not uv:
            engine.update(status=FAILED, error="setup: uv not found on PATH")
            return
        if own_toolchain():
            # The sandbox cannot read the owner's uv or Python: use copies in the worktree.
            try:
                uv = str(install_uv(worktree, Path(uv)))
            except OSError as exc:
                engine.update(status=FAILED, error=f"setup: could not copy uv into {worktree}: {exc}")
                return
        env = setup_env(worktree)
        for args in setup_commands():
            label = "uv " + " ".join(args)
            code, tail = _run_tracked(engine, [uv, *args], worktree, env, SYNC_TIMEOUT_S)
            if code is None:
                engine.update(status=FAILED, error=f"setup: {label} timed out")
                return
            if code != 0:
                engine.update(status=FAILED, error=f"setup: {label} failed: {tail}")
                return
        problem = venv_problem(worktree) if own_toolchain() else None
        if problem:
            engine.update(status=FAILED, error=f"setup: {problem}")
            return
    engine.update(step="build", attempt=0, base_sha=gitops.head_sha(worktree))


# task wait


def _elapsed(state: dict) -> float:
    started = state.get("started_at")
    return (now() - parse_iso(started)).total_seconds() if started else 0.0


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m {secs:02d}s"


def activity(state: dict) -> dict:
    worker = state.get("worker") or {}
    info: dict = {"step": state.get("step"), "fix_round": state.get("fix_round", 0)}
    if worker:
        events = Path(worker.get("events", ""))
        summary = parse_events_file(events)
        age = time.time() - events.stat().st_mtime if events.exists() else None
        info.update({
            "worker": worker.get("role"),
            "worker_run": worker.get("name"),
            "events": summary.event_count,
            "last_event": summary.last_event_type,
            "last_event_age_s": round(age, 1) if age is not None else None,
            "running_commands": summary.running[-3:],
        })
    else:
        info["last_update"] = state.get("updated_at")
    return info


def report(task_id: str, state: dict | None) -> dict:
    if state is None:
        return {"task": task_id, "status": FAILED, "error": f"no run has a task {task_id}"}
    status = state.get("status")
    result = {
        "task": task_id,
        "status": status,
        "step": state.get("step"),
        "level": state.get("level"),
        "fix_round": state.get("fix_round", 0),
        "elapsed_s": round(_elapsed(state)),
    }
    if status == RUNNING:
        if state.get("pid") and not runner_alive(state):
            result["status"] = FAILED
            result["error"] = (
                f"the runner process ended during step {state.get('step')}; "
                "run sousbot task start again to continue"
            )
        else:
            result["activity"] = activity(state)
    elif status == NEEDS_PLANNER:
        result["needs"] = state.get("needs")
    elif status == STOPPED:
        result["reason"] = state.get("reason")
        result["brake"] = state.get("brake")
    elif status == FAILED:
        result["error"] = state.get("error")
    if state.get("pr"):
        result["pr"] = state["pr"]
    return result


def wait_task(repo_root: Path, task_id: str, timeout_s: float = WAIT_DEFAULT_S) -> dict:
    deadline = time.monotonic() + max(0.0, timeout_s)
    store = find_store_for_task(repo_root, task_id)
    if store and notify.pending_keys(store, task_id):
        ensure_notifier(store, task_id)
    while True:
        store = find_store_for_task(repo_root, task_id)
        state = store.task_state(task_id) if store else None
        result = report(task_id, state)
        if result["status"] != RUNNING:
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return result
        time.sleep(min(WAIT_POLL_S, remaining))


def format_report(result: dict) -> str:
    lines = [f"{result['task']}: {result['status']}"]
    if result.get("step"):
        lines.append(
            f"step: {result['step']}, fix round {result.get('fix_round', 0)}, "
            f"level {result.get('level')}, elapsed {_duration(result.get('elapsed_s', 0))}"
        )
    act = result.get("activity")
    if act:
        if act.get("worker"):
            age = act.get("last_event_age_s")
            when = f"{_duration(age)} ago" if age is not None else "not yet"
            lines.append(
                f"worker: {act['worker']} ({act.get('worker_run')}), {act.get('events', 0)} events, "
                f"last {act.get('last_event') or 'none'} {when}"
            )
            for command in act.get("running_commands", []):
                lines.append(f"running: {command[:150]}")
        else:
            lines.append(f"last update: {act.get('last_update')}")
    needs = result.get("needs")
    if needs:
        lines.append(f"needs: {needs.get('kind')}: {needs.get('detail')}")
        if needs.get("options"):
            lines.append("options: " + " | ".join(needs["options"]))
            lines.append(f"recommended: {needs.get('recommended')}")
        for index, finding in enumerate(needs.get("findings", [])):
            place = f" ({finding['file']}:{finding['line']})" if finding.get("file") else ""
            lines.append(f"  {index}. {finding['priority']} {finding['title']}{place}")
        lines.append(f"decide with: sousbot task decide {result['task']} <file>")
    if result.get("reason"):
        lines.append(f"reason: {result['reason']}")
    if result.get("error"):
        lines.append(f"error: {result['error']}")
    if result.get("pr"):
        lines.append(f"pr: {result['pr'].get('url')}")
    out = [line.replace("\n", " ") for line in lines]
    if len(out) > MAX_LINES:
        out = out[: MAX_LINES - 1] + [f"... {len(out) - MAX_LINES + 1} more lines; use --json"]
    return "\n".join(out)


def format_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)
