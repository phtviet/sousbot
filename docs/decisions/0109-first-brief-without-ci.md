# a repo's first brief may start without CI

Decision: The start check lets a repo's first brief start when `main` has no CI at all, with a note in the record. Any later brief with no CI result is refused.
Reason: A new app has no CI yet, and its first brief can set it up. The runner merges a task only when CI passed, so no task of that brief merges by itself before CI exists. Known limit: the check cannot tell a repo without CI from one whose CI has not reported yet. Rejected: refusing, so that CI must be green before the first brief.
Date: 2026-12-28
Decided by: owner
Source: [0013-project-view-and-main-chat.md: Owner decisions](../briefs/0013-project-view-and-main-chat.md#owner-decisions)
