## Session setup and entry

Ask once per session: "Is effort set to high?" and accept the answer. If run.md or
another planning step already asked, reuse the answer instead of asking again.
Ask about any setting you cannot read; never state a setting's value without evidence.

For no request, use interview in suggestion mode; for other request text, use it as
the interview request. For an existing brief, preserve its existing approved list
and inspect its PRs before resuming. Do not reset existing progress or silently
revise approved scope. If its list is missing, draft it with to-tasks and use the
joint approval below, keeping the brief's settled decisions.

## Approve and record the plan

1. After the interview settles the decisions, use to-brief then to-tasks so the brief
   and task list are drafted together before approval. Validate the task list with
   `sousbot tasks check <tasks-file>`. Fix errors and show every checker warning;
   if validation cannot run or fails, report it and resolve before approval.
2. Show one summary: outcome, real-use check, agent defaults listed separately from
   owner decisions, the entire task list with levels and dependencies, worker-run
   budget, and every checker warning. Explain that the planner opens the documentation
   close-out PR after delivery, without worker runs. Ask for one explicit approval
   covering both the brief and task list. Validation or silence is not approval.
   Wait for that approval; corrections go into both drafts and the revised summary.
3. Create a `plan/NNNN` branch from updated `origin/main`, never main. Commit the brief,
   task list, any decision records and CONTEXT.md changes, and any real-use status
   updates in one planning PR, with the version bump and CHANGELOG entry required by
   the repo. Include Door, Blast radius and Suggested follow-ups in the description.
   Memory files change only in planning PRs. Never merge a planning PR, regardless
   of task levels; the owner always merges it.
4. For a run, confirm on GitHub that the owner merged it before the first task start.
   An existing approved plan also needs its merge confirmed before execution.
   For interview used alone, stop after the planning PR and name
   `/sousbot:run <brief>` as the way to start the build. Do not start tasks there.
