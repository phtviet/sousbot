# advisor checks module

Decision: The checks on the advisor's decisions move into a small module on the stop list (#200), together with `src/sousbot/prompts.py` and `skills/planner/build-questions.md`. It is built in the brief that fixes #203 and #204, not in brief 0012. Until then the planner proposes `level: stop` for every task that changes a check on the advisor's decisions.
Reason: Those checks live in files outside the stop list, so a go task could change them without the owner's read; one small module puts them on the list without making every change to the larger files a stop task.
Date: 2026-12-22
Decided by: owner
Source: [0012-runner-upkeep.md: Owner decisions](../briefs/0012-runner-upkeep.md#owner-decisions)
