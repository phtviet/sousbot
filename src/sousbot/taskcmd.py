"""`sousbot task start`, `task wait` and the background runner (R8, R9).

`task start` checks the task against GitHub and the brakes, records it as
running and starts the runner in the background, returning at once. The
runner's first step (setup) creates the worktree from origin/main, stops unless
the pre-push hook is active in it, and installs dependencies with
`uv sync --frozen`, so that every later step can run offline in the sandbox.
On Windows, setup first gives the worktree its own uv and Python (see
`sousbot.worktree`).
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
    DecisionError,
    Engine,
    find_store_for_task,
    resume_after_brake,
    worker_runs_counted,
)
from sousbot.events import parse_events_file
from sousbot.init import COMMIT_FIRST, hook_active, origin_hook_problem
from sousbot.state import RunStore, iso, now, parse_iso
from sousbot.stoplist import SousbotConfig, read_config
from sousbot.tasks import Task, TaskList, TaskListError, load_task_list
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


def prepare_owner_fix(repo_root: Path, task_id: str, state: dict) -> str:
    """Check the recorded PR and sync its worktree before recording an owner fix."""
    pr = state.get("pr") or {}
    if not pr.get("number"):
        raise DecisionError(f"task {task_id} is stopped without a recorded PR")
    try:
        current = github.get_pr(github.repo_slug(repo_root), int(pr["number"]))
        if current.merged or current.state != "open":
            status = "merged" if current.merged else current.state
            raise DecisionError(f"task {task_id} PR is {status}, not open")
        worktree = repo_root / (state.get("worktree") or f".sousbot/worktrees/{task_id}")
        branch = state.get("branch")
        if not branch or current.head != branch:
            raise DecisionError(f"task {task_id} PR branch does not match the recorded branch")
        return gitops.sync_owner_fix(worktree, branch)
    except (gitops.GitError, github.GitHubError) as exc:
        raise DecisionError(f"task {task_id} owner fix refused: {exc}") from exc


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


# The runner calls these by name; checked before anything is created.
REQUIRED_TOOLS = ("codex", "gh")


def start_task(
    repo_root: Path,
    tasks_path: Path,
    task_id: str,
    *,
    fresh: bool = False,
    spawn: Callable[[TaskContext], int] = spawn_runner,
) -> Outcome:
    context_error = None
    try:
        ctx = load_context(repo_root, tasks_path, task_id)
    except TaskListError as exc:
        # Keep setup refusals first when there is no valid task to start.
        context_error = exc
    else:
        try:
            data = json.loads(ctx.store.state_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            if not isinstance(data.get("tasks"), dict):
                raise ValueError("tasks must be an object")
            for name, task in data["tasks"].items():
                if not isinstance(task, dict):
                    raise ValueError(f"task {name} must be an object")
        except FileNotFoundError:
            pass  # A run with no state yet may start.
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            reason = " ".join(str(exc).splitlines())
            return Outcome(1, f"refused: {ctx.store.state_path}: {reason}")
    if not hook_active(repo_root):
        return Outcome(1, "refused: pre-push hook is not active; run sousbot init")
    problem = origin_hook_problem(repo_root)
    if problem:
        return Outcome(
            1,
            f"refused: {problem}. Task worktrees are created from origin/main: "
            f"{COMMIT_FIRST}, then run sousbot task start again",
        )
    missing = [tool for tool in REQUIRED_TOOLS if not shutil.which(tool)]
    if missing:
        return Outcome(1, f"refused: {', '.join(missing)} not found on PATH; run sousbot setup")
    try:
        main_sha = gitops.check_local_main(repo_root)
    except gitops.GitError as exc:
        return Outcome(1, f"refused: {exc}")
    if context_error is not None:
        raise context_error
    deliver_by = time.monotonic() + notify.COMMAND_S
    notify.sync(ctx.store, deadline=deliver_by)
    try:
        with claim(ctx) as claimed:
            if not claimed:
                outcome = Outcome(1, f"refused: another sousbot task start for {task_id} is in progress")
            else:
                outcome = _start_claimed(ctx, repo_root, task_id, fresh, spawn)
            return Outcome(
                outcome.code,
                f"{outcome.message}\nLocal-main check: HEAD includes origin/main ({main_sha})",
            )
    finally:
        # A refusal may have just recorded a brake: post it in the same time limit.
        notify.sync(ctx.store, deadline=deliver_by)


def _progress(ctx: TaskContext) -> dict | None:
    """This machine's progress on the task. A record without a status is none."""
    local = ctx.store.task_state(ctx.task.id)
    return local if local and local.get("status") else None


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
    local = _progress(ctx)
    if pr_state == "merged":
        if (local and local.get("step") in ("pr_open", "merged_cleanup") and local.get("status") != DONE
                and (local.get("pr") or {}).get("number") == pr.number):
            if local.get("status") == RUNNING and pid_alive(local.get("pid")):
                return Outcome(1, f"refused: {task_id} is already running")
            ctx.store.update_task(task_id, status=RUNNING, step="merged_cleanup", error=None, runner=None)
            pid = spawn(ctx)
            return Outcome(0, f"{task_id}: resuming merged PR cleanup (pid {pid})")
        return Outcome(0, f"{task_id}: already merged ({pr.url})")

    from sousbot import startcheck

    reason = startcheck.gate(repo_root, ctx.tasks.number)
    if reason:
        return Outcome(1, f"refused: {reason}")

    for dep in ctx.task.depends_on:
        dep_state, _ = github.task_pr_state(slug, ctx.tasks.branch(dep))
        if dep_state != "merged":
            return Outcome(1, f"refused: {task_id} depends on {dep}, which has no merged PR")

    local = _progress(ctx)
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
        waiting = local.get("usage_limit")
        if waiting and parse_iso(waiting["until"]) > now():
            return Outcome(1, "refused: " + usage_limit_text(waiting))
        if pr_state == "open":
            return Outcome(1, f"refused: --fresh would abandon the open PR {pr.url}")
        if local.get("status") == RUNNING and pid_alive(local.get("pid")):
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
            if pid_alive(local.get("pid")):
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
    for step in GUARDED_STEPS:
        engine.handlers[step] = _guarded(engine, ctx, engine.handlers[step])
    return engine


# Steps that run a worker or push. Each first checks the guard in the worktree,
# since a resumed run can skip setup and a worker can change files there.
GUARDED_STEPS = ("build", "recheck", "review", "fix", "push")


def _hook_stopped(engine: Engine, ctx: TaskContext) -> bool:
    """Stop the task unless the pre-push hook is active in its own worktree.

    Git resolves the relative core.hooksPath inside each worktree, so the main
    checkout's hook does not cover pushes made from the task worktree.
    """
    if hook_active(ctx.worktree):
        return False
    engine.stop(
        f"pre-push hook is not active in the task worktree {ctx.worktree}, so the runner pushes nothing from it. "
        f"To fix it, {COMMIT_FIRST}, then run sousbot task start --fresh"
    )
    return True


def _guarded(engine: Engine, ctx: TaskContext, handler: Callable[[dict], None]) -> Callable[[dict], None]:
    def run(state: dict) -> None:
        if not _hook_stopped(engine, ctx):
            handler(state)
    return run


def run_task(repo_root: Path, tasks_path: Path, task_id: str) -> int:
    ctx = load_context(repo_root, tasks_path, task_id)
    try:
        state = make_engine(ctx).run()
    finally:
        # Nothing delivers after this process ends except the next task command.
        notify.retry_before_exit(ctx.store)
    if state.get("status") == NEEDS_PLANNER:
        # Stay, read-only, until the planner answers or "waiting for the planner" is due.
        notify.wait_for_planner(ctx.store, task_id)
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
    if _hook_stopped(engine, ctx):
        return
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
        if (state.get("pid") or state.get("usage_limit")) and not pid_alive(state.get("pid")):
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
    if result["status"] == RUNNING and state.get("usage_limit"):
        result["usage_limit"] = dict(state["usage_limit"])
    if state.get("pr"):
        result["pr"] = state["pr"]
    return result


def wait_task(repo_root: Path, task_id: str, timeout_s: float = WAIT_DEFAULT_S) -> dict:
    deadline = time.monotonic() + max(0.0, timeout_s)
    store = find_store_for_task(repo_root, task_id)
    if store:
        notify.sync(store, deadline=deadline)
    while True:
        store = find_store_for_task(repo_root, task_id)
        state = store.task_state(task_id) if store else None
        result = report(task_id, state)
        remaining = deadline - time.monotonic()
        if result["status"] != RUNNING or remaining <= 0:
            break
        time.sleep(min(WAIT_POLL_S, remaining))
    if store:
        # A brake or question may have been recorded while this command waited.
        notify.sync(store, deadline=deadline)
        undelivered = notify.pending_keys(store, task_id)
        if undelivered:
            result["undelivered"] = undelivered
    return result


def usage_limit_text(waiting: dict) -> str:
    local = parse_iso(waiting["until"]).astimezone().strftime("%Y-%m-%d %H:%M")
    return f"waiting for a usage limit until {local}; retry {waiting['retry']} of 2"


def format_report(result: dict) -> str:
    lines = [f"{result['task']}: {result['status']}"]
    if result.get("step"):
        lines.append(
            f"step: {result['step']}, fix round {result.get('fix_round', 0)}, "
            f"level {result.get('level')}, elapsed {_duration(result.get('elapsed_s', 0))}"
        )
    if result.get("usage_limit"):
        lines.append(usage_limit_text(result["usage_limit"]))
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
    if result.get("undelivered"):
        lines.append(
            "not yet posted on the map issue: " + ", ".join(result["undelivered"])
            + " (the next task start, wait or decide retries)"
        )
    needs = result.get("needs")
    if needs:
        lines.append(f"needs: {needs.get('kind')}: {needs.get('detail')}")
        if needs.get("options"):
            lines.append("options: " + " | ".join(needs["options"]))
            if needs.get("recommended"):
                lines.append(f"recommended: {needs['recommended']}")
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
