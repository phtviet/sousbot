# worker isolation

Decision: Workers have no network and can write only inside the task worktree; workers cannot push.
Reason: Keep agent edits isolated from external actions.
Date: 2026-12-02
Decided by: owner
Source: [0001-core-loop.md: Owner decisions](../briefs/0001-core-loop.md#owner-decisions)
