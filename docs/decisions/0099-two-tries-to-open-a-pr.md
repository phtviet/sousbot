# two tries to open a pr

Decision: The runner sends at most two POSTs to open a task's PR: the first and one retry after a pause. After each failed POST it looks for an open PR on the task branch and uses it if there is one. If that look fails, it does not post again. A task branch never gets a second PR. Each failed try is written to the run log. It holds from the merge of the task that builds it (brief 0012, t04).
Reason: A short GitHub fault should not need a planner's restart (#163), and looking before posting again prevents a second PR when only the answer was lost.
Date: 2026-12-24
Decided by: advisor
Source: [0012-runner-upkeep.md: Advisor decisions](../briefs/0012-runner-upkeep.md#advisor-decisions)
