# owner fix rounds

Decision: When the owner wants changes on a task stopped at its open PR (no brake, step pr_open, go or stop level), the planner records an owner fix decision through `sousbot task decide`, for changes inside the task's approved goal and done-when only (anything else follows change course); the runner fast-forwards to the PR's head first, keeping hand commits, and refuses without writing anything if it cannot. The round counts toward the 3-round fix limit and the worker-run budget.
Reason: Every brief so far needed hand commits on stop tasks after the runner stopped, outside its recheck and review.
Date: 2026-12-12
Decided by: owner
Source: [0005-stop-task-fixes.md: Owner decisions](../briefs/0005-stop-task-fixes.md#owner-decisions)
