---
name: to-brief
description: Write an owner-readable brief and testable contract from settled decisions.
---

Read AGENTS.md, VISION.md, the request, interview answers and existing briefs first.
If a decision remains open, use interview before completing the draft brief.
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
<Write each owner decision out in full, including the requirements it affects.
An issue number may be cited as a source but never stands in for the decision,
because workers cannot read issues.>

### Advisor decisions
<Write each advisor decision in full with its reason and rejected option, or None.>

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

Check the draft brief against the settled answers and product vision. Pass it to
to-tasks to draft the task list before approval. Feed both into one summary through
`../planner/start.md` relative to this skill's base directory.
Do not ask for separate approval: one explicit approval
covers both drafts there. Validation or silence is not approval. Leave both as drafts
until approved; open questions and proposed choices are not approval.
Do not start implementation.
