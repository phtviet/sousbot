# brief reports

Decision: Each close-out adds `docs/reports/NNNN.md`, one plain report per brief for a reader who has never seen the repo. `sousbot closeout` stays read-only and prints a draft filled from the tasks file, run log and GitHub; the planner writes the file on the close-out branch with the advisor's notes. The runner records every Codex inline comment on a task PR in the run log once, on any commit, and the close-out lists every one with whether the run log has it; the go-task merge rule (no open P0 or P1 on the head commit) does not change. No reports are backfilled for briefs 0001 to 0008, and release notes from reports wait for the next release.
Reason: A brief's story was spread across PRs, the map issue, the run log and outside chats, and Codex's P2 on #148 was merged with no record anywhere.
Date: 2026-12-18
Decided by: owner
Source: [0009-reports-and-handbook.md: Owner decisions](../briefs/0009-reports-and-handbook.md#owner-decisions)
