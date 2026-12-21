"""The title and description of a task's PR, built from its handoffs.

The description follows AGENTS.md: a Door line, a Blast radius line and a
Suggested follow-ups section. Worker statements stay labelled as claims.
"""

from __future__ import annotations

import json
import re

from sousbot.tasks import Task, TaskList

TITLE_LIMIT = 72


def pr_title(task: Task) -> str:
    first = re.split(r"(?<=[.!?])\s", task.goal.strip(), maxsplit=1)[0].rstrip(".")
    title = f"{task.id}: {first}"
    if len(title) > TITLE_LIMIT:
        cut = TITLE_LIMIT - 3
        boundary = title.rfind(" ", 0, cut + 1)
        # Keep part of an over-long first word rather than just the task id.
        if boundary > len(f"{task.id}:"):
            cut = boundary
        title = title[:cut].rstrip() + "..."
    return title


def _unique(items: list[str], *, normalize: bool = False) -> list[str]:
    seen: list[str] = []
    keys: set[str] = set()
    for item in items:
        key = " ".join(item.split()).casefold().removesuffix(".") if normalize else item
        if key and key not in keys:
            keys.add(key)
            seen.append(item)
    return seen


def advisor_decisions(records: list[dict], task_id: str | None = None) -> list[dict]:
    """Advisor decisions in log order, optionally for one task."""
    return [r for r in records if r.get("type") == "decision" and r.get("decided_by") == "advisor"
            and (task_id is None or r.get("task") == task_id)]


def render_advisor_decisions(decisions: list[dict]) -> str:
    """Public decision text, excluding the saved report's local path."""
    entries = []
    for number, decision in enumerate(decisions, 1):
        text = []
        for key in ("ruling", "reason", "question", "options", "recommended", "later", "changes"):
            if key in decision:
                value = decision[key]
                text.append(f"{key}: " + (value if isinstance(value, str)
                                          else json.dumps(value, ensure_ascii=False)))
        task = f"Task `{decision['task']}`: " if decision.get("task") else ""
        entries.append(f"{number}. {task}{decision.get('decision', '')}\n\n"
                       + "\n\n".join(text)
                       + f"\n\nReason: {decision['advisor_reason']}"
                       + f"\n\nRejected option: {decision['advisor_rejected']}")
    return "\n\n".join(entries) if entries else "None."


def pr_body(task: Task, tasks: TaskList, handoffs: list[dict], state: dict,
            decisions: list[dict] | None = None) -> str:
    makers = [h for h in handoffs if h["role"] in ("builder", "fixer")]
    reviews = [h for h in handoffs if h["role"] == "reviewer"]
    last_maker = makers[-1] if makers else None

    lines = [
        f"Task `{task.id}` of `{tasks.brief}`, built by sousbot's runner.",
        "",
        f"Goal: {task.goal}",
        "",
        f"Done when: {task.done_when}",
        "",
    ]
    if task.pr_note is not None:
        lines += ["## Note from the brief", "", task.pr_note, ""]
    lines += ["## Summary (worker's claims)", ""]
    for handoff in makers:
        label = "Build" if handoff["role"] == "builder" else "Fix"
        if "fix_round" not in handoff:
            label += f" (attempt {handoff['attempt']})"
        elif handoff["role"] == "fixer":
            label += f" (fix round {handoff['fix_round']})"
        lines.append(f"- {label}: {handoff['summary']}")
    if not makers:
        lines.append("- None.")

    lines += ["", "## Verification", ""]
    lines.append(f"Reviewed tree: {state.get('reviewed_tree') or '(not recorded)'}")
    if last_maker is not None:
        lines.append(
            f"- Runner's own test run of `{task.test_command}`: exit code "
            f"{last_maker['test_exit_code']}, sandboxed: {last_maker['recheck_sandboxed']}. "
            f"Verified by runner: {last_maker['verified_by_runner']}."
        )
    lines.append(f"- Reviews: {len(reviews)}. Fix rounds: {state.get('fix_round', 0)}.")
    if reviews and reviews[-1]["findings"]:
        lines.append(
            f"- The last review had {len(reviews[-1]['findings'])} finding(s); the planner accepted "
            "the work and listed them under follow-ups."
        )
    stop_files = _unique([f for h in makers for f in h["stop_files_changed"]])
    level = state.get("level", task.level)

    # Reviewers assess reversibility too; any one-way call makes the PR one-way.
    source = next((h for h in handoffs if h["door"] == "one-way"), None)
    door = "two-way"
    level_note = ""
    if source is not None:
        label = source["role"]
        if "fix_round" in source:
            label += f", fix round {source['fix_round']}"
        door = f"one-way (set by the {label})"
        level = "stop"
        level_note = f" One-way door set by the {label}."
    lines.append(f"- Level: {level}." + level_note
                 + (f" Stop files changed: {', '.join(stop_files)}." if stop_files else ""))
    blast = " ".join(_unique([h["blast_radius"] for h in makers])) if makers else "Unknown."
    lines += ["", f"Door: {door}", f"Blast radius: {blast}", "", "## Suggested follow-ups", ""]
    follow_ups = _unique(
        [f for h in handoffs for f in h["follow_ups"]]
        + [f"Later finding: {item}" for item in state.get("later", []) or []],
        normalize=True,
    )
    lines += [f"- {item}" for item in follow_ups] or ["- None."]
    lines += ["", "## Advisor decisions", "", render_advisor_decisions(decisions or [])]
    lines += ["", "Each handoff is posted below as a comment."]
    return "\n".join(lines) + "\n"
