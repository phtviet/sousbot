---
brief: NNNN
title: Brief title
status: done                 # done | stopped | abandoned
version: X.Y.Z
closed: YYYY-MM-DD
worker_runs: 0               # used, of the budget
budget: 0
fix_rounds: 0
owner_fix_rounds: 0
stops: 0
hand_commits: 0              # commits not made by the runner, excluding main updates
findings: {codex: 0, plan_reviewer: 0, advisor: 0}
owner_minutes: {active: 0, relay: 0}
---

# Brief NNNN report: Brief title

<!-- Written at the close-out, in the close-out PR. The planner drafts it from the run
log; the advisor reviews it and adds what the run log can't see. Blameless: describe
what happened and what the system now does about it, never who was at fault. Plain
words, no dramatic language. Every claim links to its evidence (PR, issue, commit,
run log line). Aim for a two-minute read; link long material rather than pasting it. -->

## Summary

Two or three sentences: what the brief set out to do, whether it worked, and the one
thing a reader should take away.

*sousbot is an agentic coding framework: a planner breaks work into briefs and tasks,
Codex workers build and review each task as a PR, and the owner decides at the start
and end. [VISION.md](../../VISION.md) has the details.*

## What shipped

What changed, in terms a user of sousbot would notice, with the PR for each part.

## What went wrong

One entry per problem that reached a stop, a fix round, a hand commit or a P0/P1
finding, broke a guard, or repeated from an earlier brief. Anything smaller goes under
Follow-ups as one line.

### Problem title

- **Impact:** what it did or would have done, with a number where there is one. A
  well-informed estimate is better than none.
- **Root cause:** the long-standing weakness that allowed it.
- **Trigger:** what set it off this time.
- **Caught by:** which layer noticed it (a test, CI, the runner, Codex, the plan
  reviewer, the advisor or the owner), and how late.
- **Fix:** what changed in the system so it can't recur. Prefer structure or a check
  over a rule (structure, then a check, then a rule).
- **Repeat?** If it happened in an earlier brief, link that brief and say why the
  earlier fix didn't hold.

## Where we got lucky

Problems that were caught by chance rather than by a layer designed to catch them.
These are the next things to build a check for.

## What went well

Specific things worth keeping, with evidence.

## Who decided what

| Decision or merge | Decided by | Evidence |
|---|---|---|
| | owner / advisor under the charter / planner / runner | link |

## Follow-ups

| Issue | Type | Priority | Done when |
|---|---|---|---|
| #N | prevent / detect / mitigate / repair | P0 to P3 | a verifiable end state |

Each follow-up has a tracking issue and an end state that can be checked. Avoid
"improve" or "make better".

## Waiting on the owner

Real-use boxes to tick, business questions, anything on the owner-only list.

## Terms worth knowing

One to three terms that came up, each in a sentence, linked to
[CONTEXT.md](../../CONTEXT.md).

## What's next

The next brief in the map issue's Sequence, in one line.
