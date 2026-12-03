"""Durable map-issue notifications for questions, reminders and brakes."""

import hashlib
from datetime import datetime

from sousbot import github
from sousbot.state import RunStore, iso, now, parse_iso
from sousbot.stoplist import read_config


def sync(store: RunStore, moment: datetime | None = None) -> None:
    store.ensure()
    try:
        with store._lock(store.path / "notify.lock"):
            _sync(store, moment)
    except TimeoutError:
        return  # another notifier is still delivering; a later sync retries


def _owner_question(task_id: str, needs: dict) -> tuple[str, str, str]:
    return (f"owner-{task_id}-{needs.get('since')}", task_id,
            f"{task_id}: {needs['detail']}\nOptions: "
            + " | ".join(needs.get("options", []))
            + f"\nRecommended: {needs.get('recommended', '')}")


def _notifications(
    store: RunStore, moment: datetime, *, include_future: bool = False,
) -> list[tuple[str, str, str]]:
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
        if since and (include_future or (moment - parse_iso(since)).total_seconds() >= 1800):
            pending.append((f"waiting-{task_id}-{since}", task_id, f"{task_id}: waiting for the planner"))
    delivered = {r["key"] for r in records if r.get("type") == "notification"}
    return list({key: (key, task, body) for key, task, body in pending
                 if key not in delivered}.values())


def pending_keys(store: RunStore, task_id: str) -> list[str]:
    """Undelivered posts and the current pause's reminder, even before it is due."""
    if read_config(store.repo_root).map_issue is None:
        return []
    return [key for key, task, _ in _notifications(store, now(), include_future=True)
            if task == task_id]


def _sync(store: RunStore, moment: datetime | None = None) -> None:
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
            digest = hashlib.sha256(f"{store.run_id}/{key}".encode()).hexdigest()
            marker = f"<!-- sousbot-notify:{digest} -->"
            if bodies is None:
                bodies = github.comment_bodies(slug, issue)
            if not any(marker in text for text in bodies):
                github.comment(slug, issue, f"{body}\n\n{marker}")
            store.append_log({"type": "notification", "key": key, "at": iso(moment)})
    except (github.GitHubError, OSError) as exc:
        store.append_log({"type": "notification_error", "error": str(exc), "at": iso(moment)})
