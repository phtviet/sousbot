# codex review request

Decision: When a stop task's Codex review on the current head is missing, failed or timed out, the runner posts `@codex review` once for that head in its merge step and waits up to 30 minutes from the request before the task stops for the owner. One verdict per head stays. This reverses the map issue's rule that the main agent reads Codex's review and does not trigger it, from the merge of the task that builds it. The owner chose option C of #177 at brief 0011's start with the planner posting the request, and agreed in the interview's second round that the runner posts it instead.
Reason: A Codex outage on one PR should not move a stop task's review to the owner when one request starts a review (#173); the runner's code is testable and needs no planner attention, and the task still fails closed when no review comes.
Date: 2026-12-21
Decided by: owner
Source: [0011-advisor-duties-in-session.md: Owner decisions](../briefs/0011-advisor-duties-in-session.md#owner-decisions)
Superseded by: [codex-request-every-level](0090-codex-request-every-level.md)
