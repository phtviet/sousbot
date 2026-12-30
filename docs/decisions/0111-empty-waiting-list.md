# what `sousbot status` prints when nothing is listed

Decision: Under an empty `Waiting for you`, `status` prints: "Found nothing in the saved questions, tasks and pull requests it could read. A question asked only in a chat does not show here." With open real-use boxes it adds: "Open real-use boxes are listed below."
Reason: An empty heading can be read as "nothing waits", which `status` never says (0100). The sentence says what was read and what cannot show there. Rejected: leaving it empty; a sentence that also spoke for the real-use boxes, which would be false while one is open.
Date: 2026-12-30
Decided by: owner
Source: [0014-guards-merges-first.md: Owner decisions](../briefs/0014-guards-merges-first.md#owner-decisions)
