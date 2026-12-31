# the runner waits out a usage limit by itself

Decision: When a worker run ends on its tool's usage limit, the runner waits for the stated time and goes on by itself, at most twice for one task. A reset more than 6 hours away, a time that is missing or cannot be read, and the third limit stop the task with a stop that can be continued from the same step; after the owner's go the two retries begin anew. Each limit counts as one worker run. A limit is recognised only from the tool's own error events. The waiting, counting and limits know nothing about the tool; each worker tool has its own small reader, and only Codex's is built.
Reason: On 2026-12-28 two runs ended on the limit within seconds, the task could not be continued, and about 22 minutes of finished work were built again (#241). Rejected: waiting without a bound; treating the limit as a bad report, as before.
Date: 2026-12-31
Decided by: owner
Source: [0014-guards-merges-first.md: Owner decisions](../briefs/0014-guards-merges-first.md#owner-decisions)
