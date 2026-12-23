# stop task wait

Decision: A stop-level task waits for CI and Codex's review as a go task does, sends open Codex P0/P1 findings to the planner as a triage, and stops at "ready for your review" with the CI result and review state where a go task would merge; no Codex review started within 10 minutes stops with "no Codex review started".
Reason: Stop tasks stopped before CI and Codex finished, so a Codex P1 arrived after the stop (#95) and the owner relayed results by hand.
Date: 2026-12-12
Decided by: owner
Source: [0005-stop-task-fixes.md: Owner decisions](../briefs/0005-stop-task-fixes.md#owner-decisions)
Superseded by: [codex-request-every-level](0090-codex-request-every-level.md)
