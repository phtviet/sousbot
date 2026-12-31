# the file that starts the workers is on the stop list

Decision: `src/sousbot/worker.py` is a stop file from the merge of brief 0014's planning PR.
Reason: It holds "no network" and the switches of 0112. Without this, a go task could remove one on CI and Codex's review alone, and change its test too. Rejected: waiting for brief 0015; relying on the test.
Date: 2026-12-30
Decided by: owner
Source: [0014-guards-merges-first.md: Owner decisions](../briefs/0014-guards-merges-first.md#owner-decisions)
