# powershell rule format

Decision: Use PowerShell(...) for the shell tool's permission rules; keep undocumented matching unconfirmed until the real-matcher check. Never end a rule in :*. Use fixed colon prefixes :task/*, :plan/*, :closeout/* and :refs/heads/*, with :** only a candidate; narrow push allows to task/*, plan/* and closeout/*.
Reason: The owner-recorded real check found that a final :* is read as a trailing wildcard and did not block a delete.
Date: 2026-12-07
Decided by: owner
Source: [0002-app-safety.md: Owner decisions](../briefs/0002-app-safety.md#owner-decisions)
Superseded by: [powershell-rules-confirmed](0061-powershell-rules-confirmed.md)
