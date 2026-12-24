# codex request for a head

Decision: On every poll, before it judges Codex's review, the runner looks for a request for the PR's current head: first a recorded one, then a comment on the PR. A comment counts when its body, trimmed of whitespace, is exactly `@codex review` and, where the PR has a handoff comment from the runner, it is by the same account as the latest one and later than it (by `created_at`, then by comment id). With no handoff comment, every comment with that body counts. If several count, the earliest is the request. The runner records a found request with the comment's GitHub time and posts nothing. It posts a request only when none is found and the review is absent, failed or timed out. It holds from the merge of the task that builds it (brief 0012, t02).
Reason: One rule covers an interruption and a lost answer (#189, #190), it compares two of GitHub's times, and the same PR gives the same result whether or not a record was lost.
Date: 2026-12-24
Decided by: advisor
Source: [0012-runner-upkeep.md: Advisor decisions](../briefs/0012-runner-upkeep.md#advisor-decisions)
