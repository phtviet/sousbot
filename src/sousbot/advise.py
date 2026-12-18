"""Record advisor verdicts and voids without merging, version 1."""

from __future__ import annotations

from sousbot import github, gitops
from sousbot.state import RunStore, atomic_write_json, iso, now


class AdviseError(Exception):
    """The advisor command cannot be applied."""


def record_verdict(
    store: RunStore, task_id: str, verdict: str, *, head: str, reason: str,
) -> dict:
    """Save one verdict per head; all refusals precede persistent writes."""
    if not reason.strip():
        raise AdviseError("reason must not be empty")
    if verdict not in ("merge", "hold"):
        raise AdviseError("verdict must be merge or hold")
    # Serialize the duplicate check and write, including competing CLI processes.
    with store._lock():
        state = store.read_state()
        task = state["tasks"].get(task_id)
        if not task or task.get("status") != "stopped":
            raise AdviseError("task must be stopped")
        pr = task.get("pr")
        if not pr:
            raise AdviseError("task has no PR")
        pr_number = int(pr["number"])
        verdicts = task.get("advisor_verdicts", [])
        if any(record["head"] == head for record in verdicts):
            raise AdviseError("one verdict per head; a verdict is already recorded for this head")
        slug = github.repo_slug(store.repo_root)
        if github.get_pr(slug, pr_number).head_sha != head:
            raise AdviseError("PR head differs from --head")
        try:
            tree = gitops.git(
                store.repo_root, "rev-parse", "--verify", f"{head}^{{tree}}",
            ).stdout.strip()
        except gitops.GitError as exc:
            raise AdviseError("head's git tree cannot be read") from exc
        if not tree:
            raise AdviseError("head's git tree cannot be read")
        record = {"head": head, "tree": tree, "verdict": verdict, "reason": reason, "at": iso(now())}
        task["advisor_verdicts"] = [*verdicts, record]
        task["updated_at"] = record["at"]
        atomic_write_json(store.state_path, state)
        store._append_log({"type": "advisor_verdict", "task": task_id, "pr": pr_number, **record})
    return record


def void_verdict(store: RunStore, task_id: str, *, head: str, reason: str) -> dict:
    """Mark a recorded head unusable, then post the void's explanation once."""
    if not reason.strip():
        raise AdviseError("reason must not be empty")
    with store._lock():
        state = store.read_state()
        task = state["tasks"].get(task_id)
        if not task or not any(r["head"] == head for r in task.get("advisor_verdicts", [])):
            raise AdviseError("head has no recorded verdict")
        pr = task.get("pr")
        if not pr:
            raise AdviseError("task has no PR")
        pr_number = int(pr["number"])
        slug = github.repo_slug(store.repo_root)
        record = {"head": head, "reason": reason, "at": iso(now())}
        task["advisor_voids"] = [*task.get("advisor_voids", []), record]
        task["updated_at"] = record["at"]
        atomic_write_json(store.state_path, state)
        store._append_log({"type": "advisor_void", "task": task_id, "pr": pr_number, **record})
    github.comment(slug, pr_number, f"Advisor verdict on {head} voided: {reason}")
    return record
