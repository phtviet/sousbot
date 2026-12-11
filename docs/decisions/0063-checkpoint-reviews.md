# checkpoint reviews

Decision: Before every owner checkpoint (each interview question round, the approval summary, each owner question during a build, the close-out) a fresh read-only Claude subagent reviews the plan; Codex in a read-only sandbox also reviews the approval summary and the close-out. The planner writes its verdict first; business disputes always go to the owner.
Reason: Replace the second opinion the owner got by pasting planner output into a separate chat; interview rounds are where that happens most.
Date: 2026-12-11
Decided by: owner
Source: [0004-checkpoint-review.md: Owner decisions](../briefs/0004-checkpoint-review.md#owner-decisions)
