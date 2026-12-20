# advisor rulings

Decision: Advisor rulings during a run reach the planner only as the owner's relay, and the planner records them where planner rulings are: a decision through `sousbot task decide` (run log) and a PR comment naming the advisor. A ruling that sets a durable rule becomes a decision record only through a planning or change-course docs PR, with `Decided by: agent default` and `Source:` that PR's URL.
Reason: The advisor is an agent, and memory files change only in planning PRs; the existing `Decided by` values cover it without a new format.
Date: 2026-12-15
Decided by: owner
Source: [0006-runner-output.md: Owner decisions](../briefs/0006-runner-output.md#owner-decisions)
Superseded by: [advisor-duties-in-session](0085-advisor-duties-in-session.md)
