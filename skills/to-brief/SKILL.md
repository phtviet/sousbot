---
name: to-brief
description: Write an owner-readable brief and testable contract from settled decisions.
---

Read AGENTS.md, VISION.md, the request, interview answers and existing briefs first.
If a decision remains open, use interview before treating the brief as approved.
Reuse the project's numbering; write `docs/briefs/NNNN-name.md` without overwriting
another brief. Keep an existing brief's number when revising it.

Use the template below. Keep the owner summary readable in about 15 minutes;
put implementation detail in the contract. Replace placeholders with concrete
decisions. Number required behavior so tasks and tests can cite requirements.
Include the owner's Real-use check line; ask a BUSINESS question if it is missing.
Do not substitute passing tests for real use. Distinguish decisions from proposals.

```markdown
Status: Planned | Target version: X.Y.Z

# Brief: <name>

## Owner summary

### Problem
<Who has the problem, what happens today and why it matters.>

### Outcome
<What changes for the user, with observable acceptance criteria.>

### Real-use check
Real-use check: <Owner-decided real use, who checks it and what evidence counts.>

### Serious harm
<What must not happen; use this to triage findings.>

### Owner decisions
<Settled choices and the requirements they affect.>

### Not in scope
<Explicit boundaries.>

### Open questions for the owner
<Unresolved decisions with recommendations, or None.>

## Contract

### Required behavior
1. <Testable behavior including errors and boundaries.>

### Chosen design
<Approach, alternatives considered and reasons.>

### Constraints for the future
<Interfaces or invariants later work must keep.>

### Tests (red/green, offline)
<Cases that fail before implementation and pass afterward; separate manual checks.>

### Tasks
(Filled in when the brief is broken into tasks.)
```

Check the draft against the settled answers and product vision. Show the owner
the brief and ask them to approve it. Leave it as a draft until they do; open
questions and proposed choices are not approval. Do not start implementation.
