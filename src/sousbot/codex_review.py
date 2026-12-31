"""Interpret Codex's final-commit review marker (R12 to R15), version 2."""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from dataclasses import dataclass, field

from sousbot.state import parse_iso

BOT = "chatgpt-codex-connector[bot]"
MARKER = "codex-review-state:v1"


@dataclass
class ReviewState:
    status: str
    reason: str = ""
    findings: list[dict] = field(default_factory=list)
    started: bool = False


def _bot(item: dict) -> bool:
    return (item.get("user") or {}).get("login") == BOT


def codex_comment_record(item: dict) -> dict:
    """Return the run-log fields for one Codex inline review comment."""
    body = item.get("body") or ""
    priority = re.search(r"\b(P[0-3])\b", body)
    title = body.splitlines()[0] if body else ""
    title = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", title)
    title = re.sub(r"</?sub>", "", title).replace("**", "").strip()
    return {
        "comment_id": item.get("id"),
        "commit_id": item.get("commit_id"),
        "original_commit_id": item.get("original_commit_id"),
        "priority": priority[1] if priority else "none",
        "title": title,
        "file": item.get("path", ""),
        "line": item.get("line") or item.get("original_line") or 0,
        "url": item.get("html_url", ""),
        "created_at": item.get("created_at"),
    }


def review_state(comments: list[dict], reactions: list[dict], review_comments: list[dict],
                 sha: str, age: float, *, pushed_at: str | None = None,
                 eyes_seen: bool = False, closed_ids: Collection[int] = (),
                 requested_at: str | None = None) -> ReviewState:
    """Only a completed status for this commit approves it, version 2.

    GitHub times order requests and status edits. The local clock only bounds
    waiting. Inline comments identify visible findings, never completion.
    """
    def after_request(item: dict, key: str) -> bool:
        return (not requested_at or bool(item.get(key))
                and parse_iso(item[key]) > parse_iso(requested_at))

    commented_on_head = any(_bot(item) and item.get("original_commit_id") == sha
                            for item in review_comments)
    findings = []
    for item in review_comments:
        if not _bot(item) or item.get("commit_id") != sha:
            continue
        if item.get("id") in closed_ids:
            continue
        match = re.search(r"\b(P[01])\b", item.get("body", ""))
        if match:
            findings.append({"priority": match[1], "title": item["body"].splitlines()[0],
                             "body": item["body"], "file": item.get("path", ""),
                             "line": item.get("line") or 0, "comment_id": item.get("id")})

    saw_marker = False
    current = None
    # GitHub lists comments oldest first. Later current-commit markers replace earlier ones.
    for comment in comments:
        if not _bot(comment) or MARKER not in comment.get("body", ""):
            continue
        if not after_request(comment, "updated_at"):
            continue
        tail = comment["body"].split(MARKER, 1)[1].lstrip(" \t\r\n:")
        try:
            value, _ = json.JSONDecoder().raw_decode(tail)
        except (ValueError, TypeError):
            saw_marker = True
            continue
        # Codex nests the code review's state under "code_review" (beside
        # "security_review"); older markers kept it at the top level.
        if isinstance(value, dict) and isinstance(value.get("code_review"), dict):
            value = value["code_review"]
        if isinstance(value, dict) and "commit_sha" in value and value["commit_sha"] != sha:
            continue
        saw_marker = True
        if isinstance(value, dict) and value.get("commit_sha") == sha:
            current = value
    if current is not None:
        status = current.get("status")
        if status == "failed":
            reason = str(current.get("reason") or current.get("error") or "Codex review failed")
            if requested_at:
                reason = f"Codex review failed after a request: {reason}"
            return ReviewState("failed", reason)
        if status == "completed" and isinstance(current.get("has_unresolved_findings"), bool):
            if findings:
                return ReviewState("findings", findings=findings, started=True)
            if current["has_unresolved_findings"] and (requested_at or not commented_on_head):
                # After a request even settled visible comments might belong to
                # the earlier review. Without one, original-commit visibility
                # is the agreed proxy for the arrival of the whole batch.
                if age >= 1800:
                    reason = ("Codex reviewed the final commit after a request and reports open findings; "
                              "the runner cannot tell whether all are visible" if requested_at else
                              "Codex reported findings that never appeared on the PR")
                    return ReviewState("timeout", reason,
                                       started=True)
                return ReviewState("waiting", started=True)
            return ReviewState("clean")

    started = (eyes_seen or current is not None or
               any(_bot(item) and item.get("content") == "eyes" for item in reactions))
    if findings:
        return ReviewState("findings", findings=findings, started=True)
    if not saw_marker:
        if not requested_at and not started and age >= 600:
            return ReviewState("absent")
    if requested_at and age >= 1800:
        return ReviewState("timeout", "no Codex review after a request", started=started)
    if age >= 1800 and (started or saw_marker):
        return ReviewState("timeout", "Codex review did not complete within 30 minutes", started=True)
    return ReviewState("waiting", started=started)
