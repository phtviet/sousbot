"""Durable map-issue notifications for questions, reminders, brakes, stops and failures (R15, R17).

The run log is the outbox. A notice is due once its record is in the log (a
brake, an owner question) or, for "waiting for the planner", once a task has
been in needs_planner for 30 minutes. Each post carries a hidden marker made
from the local outbox id, run id and notice key, and the `notification` record is written
only after the post. A retry reads the map issue first, so a post whose answer
was lost is recorded, never sent twice.

No process stays behind to deliver. Before the runner exits it retries for at
most EXIT_RETRY_S, with growing gaps, and every `task start`, `task wait` and
`task decide` delivers what is due within its own time limit. A notice that is
still undelivered stays pending in the log, and `task wait` lists it.

A runner whose task paused for the planner stays until the pause is REMINDER_S
old, only reading whether it is still open (`wait_for_planner`). If the pause
changes while the task stays needs_planner, it restarts the clock at most twice.
If the task leaves needs_planner it exits quietly; otherwise it records the
reminder in the log and delivers it with the same retries. So the reminder is
posted even when no planner session is left to run a task command.
"""

import hashlib
import os
import sys
import time
from datetime import datetime
from typing import Callable

from sousbot import github
from sousbot.state import RunStore, iso, now, parse_iso
from sousbot.stoplist import read_config

REMINDER_S = 30 * 60
PAUSE_POLL_S = 5  # how often the waiting runner checks whether the pause is still open
# Caps how long a runner waits for the planner. Unset means REMINDER_S; the test suite
# sets 0 for runners it starts as real processes, which cannot use a virtual clock.
PLANNER_WAIT_ENV = "SOUSBOT_PLANNER_WAIT_S"
# One attempt holds notify.lock for less than state.LOCK_STALE_SECONDS (60), so the
# lock is never taken from a process that is still posting.
ATTEMPT_MAX_S = 45
COMMAND_S = 60  # the most `task start` and `task decide` spend on delivery
EXIT_RETRY_S = 10 * 60
FIRST_GAP_S = 5


def sync(
    store: RunStore, moment: datetime | None = None, *, deadline: float | None = None,
) -> github.GitHubError | OSError | None:
    """Post due notices by `deadline`; return any recorded delivery error."""
    end = time.monotonic() + ATTEMPT_MAX_S
    if deadline is not None:
        end = min(end, deadline)
    if read_config(store.repo_root).map_issue is None or not pending_keys(store, moment=moment):
        return
    wait = end - time.monotonic()
    if wait <= 0:
        return
    store.ensure()
    try:
        with store._lock(store.path / "notify.lock", timeout_s=wait):
            return _sync(store, moment, end)
    except TimeoutError:
        return  # another process is delivering; a later sync retries


def retry_before_exit(
    store: RunStore,
    max_s: float = EXIT_RETRY_S,
    *,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> list[str]:
    """The runner's last job: retry due notices with growing gaps for at most `max_s`.

    HTTP 4xx errors end retries immediately, except rate limits.
    Returns the keys still undelivered; they stay pending for the next task command.
    """
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    started = clock()
    gap = FIRST_GAP_S
    while True:
        remaining = max_s - (clock() - started)
        error = sync(store, deadline=time.monotonic() + remaining)
        left = pending_keys(store)
        if isinstance(error, github.GitHubError) and github._is_client_error(str(error)):
            issue = read_config(store.repo_root).map_issue
            print(f"error: map issue #{issue}: {error}", file=sys.stderr)
            return left
        pause = min(gap, max_s - (clock() - started) - FIRST_GAP_S)
        if not left or pause <= 0:
            return left
        sleep(pause)
        gap *= 2


def planner_wait_cap() -> float:
    """The most a runner waits for the planner, from PLANNER_WAIT_ENV or REMINDER_S."""
    raw = os.environ.get(PLANNER_WAIT_ENV)
    if raw is None:
        return float(REMINDER_S)
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{PLANNER_WAIT_ENV} must be a number of seconds, not {raw!r}") from None
    if value < 0:
        raise ValueError(f"{PLANNER_WAIT_ENV} must not be negative, not {raw!r}")
    return value


def _open_pause(store: RunStore, task_id: str) -> str | None:
    """The `since` of the task's current needs_planner pause, or None."""
    state = store.task_state(task_id) or {}
    if state.get("status") != "needs_planner":
        return None
    return (state.get("needs") or {}).get("since")


def wait_for_planner(
    store: RunStore,
    task_id: str,
    *,
    sleep: Callable[[float], None] | None = None,
    retry: Callable[[RunStore], list[str]] | None = None,
) -> bool:
    """The runner's wait for a paused task (R15). Returns True if it recorded the reminder.

    It stays until the pause is REMINDER_S old, checking only whether the pause is
    still open: it never applies decisions or changes the task. A new pause since
    restarts the reminder clock and wait cap, at most twice. A third change or a
    task leaving needs_planner returns at once. At REMINDER_S it records the
    reminder in the log and delivers it with `retry_before_exit`. The clock is
    `now()`, so tests can make it virtual.
    """
    sleep = sleep or time.sleep
    retry = retry or retry_before_exit
    since = _open_pause(store, task_id)
    if since is None or read_config(store.repo_root).map_issue is None:
        return False
    due = parse_iso(since).timestamp() + REMINDER_S
    give_up = now().timestamp() + planner_wait_cap()
    restarts = 0
    while True:
        current = _open_pause(store, task_id)
        if current != since:
            if current is None or restarts >= 2:
                return False
            since = current
            restarts += 1
            due = parse_iso(since).timestamp() + REMINDER_S
            give_up = now().timestamp() + planner_wait_cap()
        moment = now().timestamp()
        if moment >= due:
            break
        if moment >= give_up:
            return False  # capped (tests only); the next task command posts it
        sleep(max(0.0, min(PAUSE_POLL_S, due - moment, give_up - moment)))
    store.append_log({"type": "planner_reminder", "task": task_id, "since": since, "at": iso(now())})
    retry(store)
    return True


def _owner_question(task_id: str, needs: dict) -> tuple[str, str, str]:
    body = f"{task_id}: {needs['detail']}\nOptions: " + " | ".join(needs.get("options", []))
    if needs.get("recommended"):
        body += f"\nRecommended: {needs['recommended']}"
    return (f"owner-{task_id}-{needs.get('since')}", task_id, body)


def _reminder(task_id: str, since: str) -> tuple[str, str, str]:
    return (f"waiting-{task_id}-{since}", task_id, f"{task_id}: waiting for the planner")


def _notifications(store: RunStore, moment: datetime) -> list[tuple[str, str, str]]:
    """Due notices that have no `notification` record yet: (key, task, body)."""
    pending = []
    records = store.read_log()
    for index, record in enumerate(r for r in records if r.get("type") == "brake"):
        pending.append((f"brake-{index}", record.get("task"), f"{record.get('task')}: {record['reason']}"))
    for record in records:
        if record.get("type") == "owner_question":
            pending.append(_owner_question(record["task"], record["needs"]))
        elif record.get("type") == "planner_reminder":
            pending.append(_reminder(record["task"], record["since"]))
    # Every other stop or failure too, so a task never ends unseen. Only records
    # marked `notify` count, so a run log from an older version is not replayed.
    for index, record in enumerate(r for r in records if r.get("type") == "stop" and r.get("notify")):
        pending.append((f"stop-{index}", record.get("task"),
                        f"{record.get('task')}: stopped: {record['reason']}"))
    for index, record in enumerate(r for r in records if r.get("type") == "failed" and r.get("notify")):
        pending.append((f"failed-{index}", record.get("task"),
                        f"{record.get('task')}: failed: {record['error']}"))
    for task_id, state in store.read_state()["tasks"].items():
        needs = state.get("needs") or {}
        if state.get("status") != "needs_planner":
            continue
        since = needs.get("since")
        if needs.get("kind") == "owner":
            pending.append(_owner_question(task_id, needs))
        if since and (moment - parse_iso(since)).total_seconds() >= REMINDER_S:
            pending.append(_reminder(task_id, since))
    delivered = {r["key"] for r in records if r.get("type") == "notification"}
    return list({key: (key, task, body) for key, task, body in pending
                 if key not in delivered}.values())


def pending_keys(store: RunStore, task_id: str | None = None, *, moment: datetime | None = None) -> list[str]:
    """Keys of due notices not yet posted, for one task or for the whole run."""
    if read_config(store.repo_root).map_issue is None:
        return []
    return [key for key, task, _ in _notifications(store, moment or now())
            if task_id is None or task == task_id]


def _sync(store: RunStore, moment: datetime | None, end: float) -> github.GitHubError | OSError | None:
    moment = moment or now()
    issue = read_config(store.repo_root).map_issue
    if issue is None:
        return
    pending = _notifications(store, moment)
    if not pending:
        return
    # Keep delivery failures separate from the task's progress. The next sync retries.
    try:
        outbox_id = store.outbox_id()
        slug = github.repo_slug(store.repo_root)
        bodies = None
        for key, _, body in pending:
            if time.monotonic() >= end:
                return  # out of time: the rest stay pending
            digest = hashlib.sha256(f"{outbox_id}/{store.run_id}/{key}".encode()).hexdigest()
            marker = f"<!-- sousbot-notify:{digest} -->"
            if bodies is None:
                bodies = github.comment_bodies(slug, issue, deadline=end)
            if not any(marker in text for text in bodies):
                github.comment(slug, issue, f"{body}\n\n{marker}", deadline=end)
            store.append_log({"type": "notification", "key": key, "at": iso(moment)})
    except (github.GitHubError, OSError) as exc:
        store.append_log({"type": "notification_error", "error": str(exc), "at": iso(moment)})
        return exc
