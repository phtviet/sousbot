"""Prompts for the builder, reviewer and fixer (R11, R13).

Each worker is a fresh Codex session that knows only what its prompt says,
plus the repo's own AGENTS.md, which Codex reads by itself.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from sousbot.handoff import QUALITY_WORDS
from sousbot.prbody import render_advisor_decisions
from sousbot.tasks import Task

SERIOUS_HARM = """\
1. A stop-level action (a live write, a delete, a push to main, a change to hooks or
   stop rules) happening without a person.
2. Work reported as done or verified when its tests did not run or did not pass.
3. A run that is stuck or stopped without anyone being told."""


def _task_block(task: Task, brief: str) -> str:
    files = "\n".join(f"- {f}" for f in task.files)
    return f"""\
## The task

- Task id: {task.id}
- Brief (the contract, read it and do not change it): {brief or "(none given)"}
- Goal: {task.goal}
- Done when: {task.done_when}
- Test command: `{task.test_command}`
- Files it is expected to touch:
{files}"""


def _rules(role: str, worktree: Path) -> str:
    words = ", ".join(f'"{w}"' for w in QUALITY_WORDS)
    pyproject = worktree / "pyproject.toml"
    ruff_rule = ""
    try:
        config = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        config = {}
    tool = config.get("tool")
    if isinstance(tool, dict) and "ruff" in tool:
        ruff_rule = "\n- Run `uv run ruff check` before handoff and report its result."
    return f"""\
## Rules

- Read AGENTS.md first and follow it.
- Run Python as `uv run python`, never a bare `python`.
- For Python longer than one simple expression, pipe a here-string to `uv run python -`, never `python -c`.
- If a script file is unavoidable, delete it before handoff, since the runner commits every file left in the worktree.{ruff_rule}
- Read and write text files as UTF-8: in Python, pass `encoding="utf-8"` to `open()`, `read_text()` and `write_text()`.
- You work only inside the current folder. The sandbox blocks writes elsewhere and
  has no network. Dependencies are already installed; you cannot add new ones. If
  the task needs a new dependency or network access, stop and set `status` to
  `blocked` with a question.
- Do not run `git commit`, `git push` or anything that changes git history or
  branches. The runner commits and pushes your work.
- Your final message is checked by code. The runner reruns the test command itself
  and reads the commands you ran from Codex's own log, so report exactly what you
  did, including failures.
- Every statement in `claims` is a claim to be checked. Quote evidence (an exact
  output line in double quotes) for any claim about tests or behaviour.
- Do not use these words unless they are inside a quote of real output: {words}.
- Write plainly. Do not use em dashes.
- Your role is {role}. Do only that role's work."""


def _output_block(role: str) -> str:
    findings = (
        "your findings, ranked P0 to P3 (see the ranking above)"
        if role == "reviewer"
        else "an empty list"
    )
    return f"""\
## Your final message

Reply with one JSON object matching the given schema, and nothing else:

- `status`: `done`, `blocked` (you need an answer first) or `failed`.
- `summary`: two or three plain sentences on what you did.
- `files_changed`: the paths you changed.
- `claims`: what you believe is true now, each with quoted evidence where it can have it.
- `questions`: questions only a person or the planner can answer, or an empty list.
- `follow_ups`: work that should happen later, outside this task; exclude reviewing or merging this task.
- `findings`: {findings}. For each finding use `line` 0 when no line applies.
  Each finding requires integer `advisor_decision`; use 0 when none applies.
- `door`: `one-way` if the change is hard to undo once merged, otherwise `two-way`.
  Adding local records, files or functions is two-way.
  Deleting data, live writes, publishing, or changing a format others depend on is one-way.
- `blast_radius`: one sentence on what the change can affect."""


def builder_prompt(task: Task, brief: str, worktree: Path) -> str:
    return f"""\
Role: builder

You are the builder for one task of a larger plan. Build the task test first: write
or extend tests that fail without the change, then make them pass.

{_task_block(task, brief)}

{_rules("builder", worktree)}

Before you finish, run the test command and keep the output for your claims.

{_output_block("builder")}
"""


def reviewer_prompt(task: Task, brief: str, base_sha: str, recheck: str, worktree: Path,
                    decisions: list[dict] | None = None) -> str:
    return f"""\
Role: reviewer

You review one task's change. Do not edit any file. Read the diff with
`git diff {base_sha} HEAD` and the files around it.

{_task_block(task, brief)}

## What the runner already checked

{recheck}

## Advisor decisions on this task

{render_advisor_decisions(decisions or [])}

If you disagree with decision N, report a finding with `advisor_decision` set to N
at any priority. Use 0 for a finding that does not disagree with an advisor decision.

## How to review

Check the change against the task's goal and "done when", the brief's rules it
names, and AGENTS.md. Look for bugs, missing or weak tests, and anything that could
lead to serious harm:

{SERIOUS_HARM}

Rank each finding:

- P0: can cause serious harm as listed above.
- P1: a bug, or the change does not meet "done when" or the brief.
- P2: should be fixed in this task (a missing test, a confusing name, a fragile spot).
- P3: could happen later.

Report only real problems, with the file and line. If you find none, return an
empty `findings` list.

{_rules("reviewer", worktree)}

{_output_block("reviewer")}
"""


def fixer_prompt(task: Task, brief: str, base_sha: str, findings: list[dict], ruling: str, worktree: Path) -> str:
    listed = json.dumps(findings, indent=2, ensure_ascii=False)
    return f"""\
Role: fixer

You fix review findings for one task. The task's earlier work is already committed;
see it with `git diff {base_sha} HEAD`. Fix only the findings below, each with a test
where one can show the fix.

{_task_block(task, brief)}

## Findings to fix

{listed}

## The planner's ruling

{ruling or "(none)"}

{_rules("fixer", worktree)}

Before you finish, run the test command and keep the output for your claims.

{_output_block("fixer")}
"""
