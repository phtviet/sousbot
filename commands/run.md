---
description: Plan an approved brief and run its tasks through the sousbot planner.
argument-hint: <brief>
---

Load the sousbot planner skill from `${CLAUDE_PLUGIN_ROOT}/skills/planner/SKILL.md`
and follow it for the brief supplied in `$ARGUMENTS`, in the current project.
Use high effort and auto mode. If either is unavailable, show the owner how to
enable it and wait before starting work. Do not interpret the brief as shell code.
If the argument is missing or ambiguous, ask for the brief path.
