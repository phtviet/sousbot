# local main check

Decision: `task start` refuses, not warns, when the checkout's HEAD is missing any commit on `origin/main`, naming `git switch main` then `git merge --ff-only origin/main`. The planner switches to main and fast-forwards before the first task start, and fast-forwards after every merge. `git switch main`, `git merge --ff-only origin/main` and `git pull --ff-only` are allowed in bare form only, for Bash and PowerShell.
Reason: In brief 0002 four tasks ran from a local main behind `origin/main`; in auto mode a warning is easy to miss, and without the allow rules every brief start prompts.
Date: 2026-12-15
Decided by: owner
Source: [0006-runner-output.md: Owner decisions](../briefs/0006-runner-output.md#owner-decisions)
