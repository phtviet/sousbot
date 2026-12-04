"""Durable map-issue notifications for questions, reminders and brakes (R15, R17).

The run log is the outbox. A notice is due once its record is in the log (a
brake, an owner question) or, for "waiting for the planner", once a task has
been in needs_planner for 30 minutes. Each post carries a hidden marker made
from the run and the notice's key, and the `notification` record is written
only after the post. A retry reads the map issue first, so a post whose answer
was lost is recorded, never sent twice.

No process stays behind to deliver. Before the runner exits it retries for at
most EXIT_RETRY_S, with growing gaps, and every `task start`, `task wait` and
`task decide` delivers what is due within its own time limit. A notice that is
still undelivered stays pending in the log, and `task wait` lists it.
"""

import hashlib
import time
from datetime import datetime
from typing import Callable

from sousbot import github
from sousbot.state import RunStore, iso, now, parse_iso
from sousbot.stoplist import read_config

REMINDER_S = 30 * 60
# One attempt holds notify.lock for less than state.LOCK_STALE_SECONDS (60), so the
# lock is never taken from a process that is still posting.
ATTEMPT_MAX_S = 45
COMMAND_S = 60  # the most `task start` and `task decide` spend on delivery
EXIT_RETRY_S = 10 * 60
FIRST_GAP_S = 5


def sync(store: RunStore, moment: datetime | None = None, *, deadline: float | None = None) -> None:
    """Post due notices, ending by `deadline` (a time.monotonic() value) at the latest."""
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
            _sync(store, moment, end)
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

    Returns the keys still undelivered; they stay pending for the next task command.
    """
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    started = clock()
    gap = FIRST_GAP_S
    while True:
        remaining = max_s - (clock() - started)
        sync(store, deadline=time.monotonic() + remaining)
        left = pending_keys(store)
        pause = min(gap, max_s - (clock() - started) - FIRST_GAP_S)
        if not left or pause <= 0:
            return left
        sleep(pause)
        gap *= 2


def _owner_question(task_id: str, needs: dict) -> tuple[str, str, str]:
    return (f"owner-{task_id}-{needs.get('since')}", task_id,
            f"{task_id}: {needs['detail']}\nOptions: "
            + " | ".join(needs.get("options", []))
            + f"\nRecommended: {needs.get('recommended', '')}")


def _notifications(store: RunStore, moment: datetime) -> list[tuple[str, str, str]]:
    """Due notices that have no `notification` record yet: (key, task, body)."""
    pending = []
    records = store.read_log()
    for index, record in enumerate(r for r in records if r.get("type") == "brake"):
        pending.append((f"brake-{index}", record.get("task"), f"{record.get('task')}: {record['reason']}"))
    for record in records:
        if record.get("type") == "owner_question":
            pending.append(_owner_question(record["task"], record["needs"]))
    for task_id, state in store.read_state()["tasks"].items():
        needs = state.get("needs") or {}
        if state.get("status") != "needs_planner":
            continue
        since = needs.get("since")
        if needs.get("kind") == "owner":
            pending.append(_owner_question(task_id, needs))
        if since and (moment - parse_iso(since)).total_seconds() >= REMINDER_S:
            pending.append((f"waiting-{task_id}-{since}", task_id, f"{task_id}: waiting for the planner"))
    delivered = {r["key"] for r in records if r.get("type") == "notification"}
    return list({key: (key, task, body) for key, task, body in pending
                 if key not in delivered}.values())


def pending_keys(store: RunStore, task_id: str | None = None, *, moment: datetime | None = None) -> list[str]:
    """Keys of due notices not yet posted, for one task or for the whole run."""
    if read_config(store.repo_root).map_issue is None:
        return []
    return [key for key, task, _ in _notifications(store, moment or now())
            if task_id is None or task == task_id]


def _sync(store: RunStore, moment: datetime | None, end: float) -> None:
    moment = moment or now()
    issue = read_config(store.repo_root).map_issue
    if issue is None:
        return
    pending = _notifications(store, moment)
    if not pending:
        return
    # Keep delivery failures separate from the task's progress. The next sync retries.
    try:
        slug = github.repo_slug(store.repo_root)
        bodies = None
        for key, _, body in pending:
            if time.monotonic() >= end:
                return  # out of time: the rest stay pending
            digest = hashlib.sha256(f"{store.run_id}/{key}".encode()).hexdigest()
            marker = f"<!-- sousbot-notify:{digest} -->"
            if bodies is None:
                bodies = github.comment_bodies(slug, issue, deadline=end)
            if not any(marker in text for text in bodies):
                github.comment(slug, issue, f"{body}\n\n{marker}", deadline=end)
            store.append_log({"type": "notification", "key": key, "at": iso(moment)})
    except (github.GitHubError, OSError) as exc:
        store.append_log({"type": "notification_error", "error": str(exc), "at": iso(moment)})
