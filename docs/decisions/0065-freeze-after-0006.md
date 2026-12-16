# freeze after brief 0006

Decision: Keep 0.0.x patch bumps and tag 0.1.0 after brief 0006 (runner output and start checks), which follows brief 0005 (stop tasks finish in the runner).
Reason: Brief 0006's tasks are mostly stop-level, so building brief 0005 first gives them the runner's stop-task path before the freeze.
Date: 2026-12-12
Decided by: owner
Source: [0005-stop-task-fixes.md: Owner decisions](../briefs/0005-stop-task-fixes.md#owner-decisions)
Supersedes: [freeze-gate](0036-freeze-gate.md)
Superseded by: [freeze-after-0007](0073-freeze-after-0007.md)
