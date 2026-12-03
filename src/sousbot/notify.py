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


def _sync(store: RunStore, moment: datetime | None = None) -> None:
    moment = moment or now()
    issue = read_config(store.repo_root).map_issue
    if issue is None:
        return
    pending = []
    records = store.read_log()
    for index, record in enumerate(r for r in records if r.get("type") == "brake"):
        pending.append((f"brake-{index}", f"{record.get('task')}: {record['reason']}"))
    for task_id, state in store.read_state()["tasks"].items():
        needs = state.get("needs") or {}
        if state.get("status") != "needs_planner":
            continue
        since = needs.get("since")
        if needs.get("kind") == "owner":
            pending.append((f"owner-{task_id}-{since}",
                            f"{task_id}: {needs['detail']}\nOptions: "
                            + " | ".join(needs.get("options", []))
                            + f"\nRecommended: {needs.get('recommended', '')}"))
        if since and (moment - parse_iso(since)).total_seconds() >= 1800:
            pending.append((f"waiting-{task_id}-{since}", f"{task_id}: waiting for the planner"))
    if not pending:
        return
    # Keep delivery failures separate from the task's progress. The next sync retries.
    try:
        delivered = {r["key"] for r in records if r.get("type") == "notification"}
        pending = [(key, body) for key, body in pending if key not in delivered]
        if not pending:
            return
        slug = github.repo_slug(store.repo_root)
        bodies = None
        for key, body in pending:
            if key in delivered:
                continue
            digest = hashlib.sha256(f"{store.run_id}/{key}".encode()).hexdigest()
            marker = f"<!-- sousbot-notify:{digest} -->"
            if bodies is None:
                bodies = github.comment_bodies(slug, issue)
            if not any(marker in text for text in bodies):
                github.comment(slug, issue, f"{body}\n\n{marker}")
            store.append_log({"type": "notification", "key": key, "at": iso(moment)})
    except (github.GitHubError, OSError) as exc:
        store.append_log({"type": "notification_error", "error": str(exc), "at": iso(moment)})
