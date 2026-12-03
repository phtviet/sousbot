"""Interpret Codex's commit-specific review marker and legacy reactions (R16)."""

from __future__ import annotations

import json
import re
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


def review_state(comments: list[dict], reactions: list[dict], review_comments: list[dict],
                 sha: str, age: float, *, pushed_at: str | None = None,
                 eyes_seen: bool = False) -> ReviewState:
    """Current or malformed markers take precedence over emoji.

    A marker for another commit cannot approve this commit. Remembering eyes
    prevents a removed reaction from being mistaken for a review that never ran.
    """
    findings = []
    for item in review_comments:
        if not _bot(item) or item.get("commit_id") != sha:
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
        tail = comment["body"].split(MARKER, 1)[1].lstrip(" \t\r\n:")
        try:
            value, _ = json.JSONDecoder().raw_decode(tail)
        except (ValueError, TypeError):
            saw_marker = True
            continue
        if isinstance(value, dict) and "commit_sha" in value and value["commit_sha"] != sha:
            continue
        saw_marker = True
        if isinstance(value, dict) and value.get("commit_sha") == sha:
            current = value
    if current is not None:
        status = current.get("status")
        if status == "failed":
            return ReviewState("failed", str(current.get("reason") or current.get("error") or "Codex review failed"))
        if status == "completed":
            if current.get("has_unresolved_findings") is False:
                return ReviewState("clean")
            if current.get("has_unresolved_findings") is True:
                # The marker still blocks merging when inline comments are delayed.
                return ReviewState("findings", findings=findings or [{
                    "priority": "P1", "title": "Codex reports unresolved findings",
                    "body": "Read Codex's review on the PR before fixing.", "file": "", "line": 0}])

    usable = []
    for reaction in reactions:
        if not _bot(reaction):
            continue
        if pushed_at and reaction.get("created_at"):
            if parse_iso(reaction["created_at"]) < parse_iso(pushed_at):
                continue
        usable.append(reaction.get("content"))
    started = eyes_seen or "eyes" in usable or current is not None
    if not saw_marker:
        if findings:
            return ReviewState("findings", findings=findings, started=True)
        if "+1" in usable:
            return ReviewState("clean")
        if not started and age >= 600:
            return ReviewState("absent")
    if age >= 1800 and (started or saw_marker):
        return ReviewState("timeout", "Codex review did not complete within 30 minutes", started=True)
    return ReviewState("waiting", started=started)
