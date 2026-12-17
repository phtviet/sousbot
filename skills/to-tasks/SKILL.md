---
name: to-tasks
description: Draft a checked task list for joint approval with its brief.
---

Read the draft brief or approved brief, AGENTS.md, VISION.md and relevant code and tests.
Resolve open decisions through interview, then draft the task list before approval.
Write `docs/briefs/NNNN-tasks.json`, using the brief's number. Preserve an existing
approved list and run state; propose revisions for renewed approval rather than
silently replacing them.

Use this JSON shape, replacing the illustrative task and paths with the actual plan:

```json
{
  "brief": "docs/briefs/NNNN-name.md",
  "worker_run_budget": 4,
  "tasks": [
    {
      "id": "t01-example",
      "goal": "Implement the brief's first required behavior (R1).",
      "done_when": "The acceptance cases for R1 pass, including the error case.",
      "files": ["src/example.py", "tests/test_example.py"],
      "depends_on": [],
      "level": "go",
      "test_command": "uv run pytest"
    }
  ]
}
```

Each task needs a unique stable id, a bounded goal tied to requirements, observable
done_when, expected repo-relative files, depends_on ids (or []), go or stop level,
and the exact test_command. Order dependencies before their dependents, with no
unknown ids or cycles. Cover every required behavior and acceptance case. Builders
write a failing test first, then implement the change. Do not implement code here.
Use an optional non-empty string `pr_note` when the brief requires text in a task's
PR description; the runner shows it verbatim under `## Note from the brief`.

Keep tasks small and reviewable, normally no more than 10 files. If a wider task
cannot be split, add a one-line `wide_reason` and show the owner the warning.
Each task carries a fixed overhead: worktree set-up, re-check, review and CI.
Put related small low-risk changes in one task rather than several, while keeping
tasks small enough to review.
The release files are not counted toward the 10-file limit: `pyproject.toml`,
`uv.lock`, `CHANGELOG.md` and `.claude-plugin/plugin.json`. Keep them in `files`.
Compare files with AGENTS.md's stop-files globs and planned commands with its
stop-commands. Mark matching tasks stop, including hook or stop-rule changes and
one-way or live-write work that needs a person. Do not weaken rules to make a task go.
Include version and CHANGELOG updates where the repo requires them.

Set the top-level worker_run_budget to 4 times the number of tasks the runner
will build, giving each task four worker runs in the shared run budget. Only the
owner raises an approved budget. Do not add bootstrap flags unless the owner has
explicitly identified work built by hand outside the runner.

From the project root, run this command with the actual numbered path:

```sh
sousbot tasks check docs/briefs/NNNN-tasks.json
```

Read the output. Fix errors and rerun until exit 0; show any warnings and their
reasons. For more than 6 tasks, the checker prints:
`warning: N tasks (more than 6); consider splitting into two briefs with real use in between`.
Show the warning and suggest a cut point into two briefs with real use in between.
Explain what usable outcome the first brief delivers and how to check it in real use
before starting the second brief.
If the checker is unavailable or fails, report that and do not claim the
list is validated. Hand the checked task list, budget and every warning with the
draft brief to `../planner/start.md` relative to this skill's base directory for
one summary. Do not ask for separate approval: one explicit approval covers both drafts there.
Validation or silence is not approval. Do not start tasks yourself.
