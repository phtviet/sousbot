# what the start check counts as closed and as late

Decision: The start check also refuses when any earlier brief's Status line says `checked by brief NNNN's run`, NNNN is lower than the given brief, and that brief's real use is still not confirmed; "start anyway" may skip this. A brief whose Status line on `main` starts with `Status: Stopped` or `Status: Abandoned` counts as closed, and its real-use reason passes with a note. When the owner stops or gives up a brief that is on `main`, the planner in the same step drops its pass, with the owner's words as the reason, when it has one; for a brief with no pass, no more of its tasks are started.
Reason: Looking only at the last brief, the check would let a real-use check that was put off be forgotten once the run it was put off to is over. And a brief that is stopped can never be Done, so without the second rule it would block every later brief, with neither a drop nor "start anyway" as a way out. The Status line alone is not enough: the saved pass would still let the stopped brief's tasks start while the next brief passes the check.
Date: 2026-12-28
Decided by: owner
Source: [0013-project-view-and-main-chat.md: Owner decisions](../briefs/0013-project-view-and-main-chat.md#owner-decisions)
