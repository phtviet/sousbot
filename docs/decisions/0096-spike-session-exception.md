# spike session exception

Decision: A one-time exception to the rule that the planner does not open sessions. In the #179 spike alongside brief 0012, the planner may try once, on the owner's yes at the time, to open a session: it opens the prefilled VS Code link of the spike's first step from its shell tool, and the owner presses Enter. It covers one try only. A background session is a new question to the owner. It is not a standing permission, and the line in the review checklist stays.
Reason: The spike has to find out whether a session may open another one. It tests VS Code first and stops at the first route that works, so a try kept for a background session might never be used.
Date: 2026-12-24
Decided by: owner
Source: [0012-runner-upkeep.md: Owner decisions](../briefs/0012-runner-upkeep.md#owner-decisions)
