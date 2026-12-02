"""The title and description of a task's PR, built from its handoffs.

The description follows AGENTS.md: a Door line, a Blast radius line and a
Suggested follow-ups section. Worker statements stay labelled as claims.
"""

from __future__ import annotations

import re

from sousbot.tasks import Task, TaskList

TITLE_LIMIT = 72


def pr_title(task: Task) -> str:
    first = re.split(r"(?<=[.!?])\s", task.goal.strip(), maxsplit=1)[0].rstrip(".")
    title = f"{task.id}: {first}"
    if len(title) > TITLE_LIMIT:
        title = title[: TITLE_LIMIT - 3].rstrip() + "..."
    return title


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
    return seen


def pr_body(task: Task, tasks: TaskList, handoffs: list[dict], state: dict) -> str:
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
        "## Summary (worker's claims)",
        "",
    ]
    for handoff in makers:
        label = "Build" if handoff["role"] == "builder" else "Fix"
        lines.append(f"- {label} (attempt {handoff['attempt']}): {handoff['summary']}")
    if not makers:
        lines.append("- None.")

    lines += ["", "## Verification", ""]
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
    lines.append(f"- Level: {level}." + (f" Stop files changed: {', '.join(stop_files)}." if stop_files else ""))

    # Reviewers assess reversibility too; any one-way call makes the PR one-way.
    doors = [h["door"] for h in makers + reviews]
    door = "one-way" if "one-way" in doors else (doors[-1] if doors else "two-way")
    blast = last_maker["blast_radius"] if last_maker else "Unknown."
    lines += ["", f"Door: {door}", f"Blast radius: {blast}", "", "## Suggested follow-ups", ""]
    follow_ups = _unique(
        [f for h in handoffs for f in h["follow_ups"]]
        + [f"Later finding: {item}" for item in state.get("later", []) or []]
    )
    lines += [f"- {item}" for item in follow_ups] or ["- None."]
    lines += ["", "Each handoff is posted below as a comment."]
    return "\n".join(lines) + "\n"
