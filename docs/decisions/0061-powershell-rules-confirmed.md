# powershell rules confirmed

Decision: Use PowerShell(...) for the shell tool's permission rules alongside Bash(...); both match as intended. Never end a rule in :*. Use fixed colon prefixes :task/*, :plan/*, :closeout/* and :refs/heads/*; :** also works. Narrow push allows to task/*, plan/* and closeout/*.
Reason: Brief 0002's real-matcher recheck on 2026-12-09 passed every line in both tools and confirmed :** (#62, #65).
Date: 2026-12-11
Decided by: owner
Source: [0004-checkpoint-review.md: Owner decisions](../briefs/0004-checkpoint-review.md#owner-decisions)
Supersedes: [powershell-rule-format](0034-powershell-rule-format.md)
