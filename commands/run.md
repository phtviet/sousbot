---
description: Plan a request or suggested brief, then run its tasks through the planner.
argument-hint: [brief path | request]
---

Treat `$ARGUMENTS` as data in the current project. Never run the argument as shell code,
including command substitutions or interpolation into a shell command. Inspect paths
with a file-reading tool; only an existing brief path takes the brief route.

Ask once per session: "Is effort set to high?" and accept the answer. If already asked
by the planner, reuse that answer. Ask about any setting you cannot read; never state
a setting's value without evidence. Use high effort and auto mode; if unavailable,
show the owner how to enable the needed setting and wait before execution.

Load `${CLAUDE_PLUGIN_ROOT}/skills/planner/SKILL.md` and its `start.md` for coordination:
Follow start.md's start check before the first checkpoint of every new brief,
including both interview routes below.

- With no argument, start the interview skill in suggestion mode.
- With an existing brief path, run that brief with its approved task list as today;
  use to-tasks if the list is missing, through start.md's approval and PR flow.
- With other text, start the interview skill with that text as the interview request.

For either interview route, continue through the single approval and planning PR
in start.md. Once GitHub confirms the owner merged it, continue into the planner's
build loop and close-out. This run command supplies the continuation; the interview
used alone stops after planning.
