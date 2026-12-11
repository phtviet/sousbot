# protected push

Decision: Enable a committed pre-push hook with core.hooksPath; refuse task starts without it and let the runner push only task branches.
Reason: The guard must cover runner pushes as well as planner commands.
Date: 2026-12-02
Decided by: owner
Source: [0001-core-loop.md: Owner decisions](../briefs/0001-core-loop.md#owner-decisions)
