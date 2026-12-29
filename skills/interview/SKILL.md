---
name: interview
description: Resolve product and feature decisions with the owner before writing a brief.
---

Read CONTEXT.md and docs/decisions/ before asking anything. Read the request and
existing files: AGENTS.md, VISION.md, the map issue, relevant briefs, task lists
and the code needed to understand current behavior. Say when a source is
unavailable. Reuse settled decisions; ask only about what is new or changed.
When an owner's term is ambiguous or missing from CONTEXT.md, ask for a definition.

Read `../planner/start.md` relative to this skill's base directory for the start check
before the first checkpoint of every new brief, including suggestion mode.

## Suggestion mode

With no request, enter suggestion mode. Read open issues, the map issue's follow-ups
and Fog, VISION and the last close-out's retro. In an app repo, read the app's own
map issue too. Propose two or three candidate briefs, each with what it is, why now
and its rough size. Give the options first without a pick, then the recommendation
after the owner answers (decision 0082). The owner picks one or says none; continue
the interview from that answer, or wait for a new direction.

## Questions

At each checkpoint, read `../planner/review.md` relative to this skill's base directory.
Apply it before showing each interview question round or other question needing
an owner answer. Use its folder, blind verdict, review and triage rules.

Ask in rounds. In each round ask only the decisions that the rest depend on;
defer dependent questions until their prerequisites are settled. Keep each round
small enough to answer together. For every question include:

- BUSINESS or TECHNICAL, so the owner knows what kind of decision it is.
- The decision and practical options, following the rules below.
- What the answer changes about scope, behavior, risk or acceptance.

BUSINESS covers the problem, intended users, outcome, scope, serious harm and
anything only the owner's domain knowledge can decide. TECHNICAL covers design,
interfaces, dependencies and verification; ground recommendations in existing code.
Use plain words and explain technical tradeoffs in terms of their effect on users.
TECHNICAL interview questions are decided by the advisor in its checkpoint review
and recorded under the brief's 'Advisor decisions', with reason and rejected option.
A round with no BUSINESS question does not stop for the owner, except that a question
that changes a guard, the charter or a one-way door goes to the owner whatever its label.
Treat a question as BUSINESS when unsure.

For BUSINESS questions, apply decision 0082: give each decision with a recommendation,
the reason in a full sentence and any risk, never cutting what could change the decision.
For one-way doors and direction-setting choices (which brief to run next, charter or guard
changes), give the options first without a pick and the recommendation after the owner answers.
For a BUSINESS question that takes a recommendation, the owner sees the advisor's
recommendation; the planner's blind pick stays in its verdict section. Where they
differ, show both views with no default, with their reasons. Options-first questions
carry no pick from either until the owner answers.
When the owner asks "what would you pick?", answer at once. Give your own view and
push back if it differs. TECHNICAL questions in the advisor's review keep the
recommendation first, with a short reason grounded in the code. Suggestion mode
follows the options-first exception; the size check keeps its pick: you may say which option you would start with.

For anything the files or earlier answers settle (outcome, real-use check, serious
harm, not in scope, task split, levels), draft an answer with its source and ask the
owner to confirm or correct it. Ask open questions only for what you cannot infer.
When the owner says "you decide", pick, give your reason and record an agent default.

Always ask the Real-use check as a BUSINESS question: what observable use by a
real person will show this feature is working, and who will check it? If settled by
the files, draft it for confirmation; otherwise apply decision 0082 above.
Tests alone are not real use.

Before drafting the brief, check for one outcome covered by a single real-use check.
If it does not fit, propose a split into two briefs and say which to do first.

## Memory

Write new or changed durable answers (users, usual real-use check, risk appetite,
brief size and terms) as memory only in the planning PR, never in a task or a direct
commit. CONTEXT.md lists each term with its definition, synonyms across systems and
a link to the decision behind it where there is one.

Use docs/decisions/NNNN-slug.md for each decision record with these lines:

```text
Decision: the choice
Reason: why
Date: YYYY-MM-DD
Decided by: owner
Source: the brief and section, or the interview's planning PR
```

Use `Decided by: owner` only for an answer the owner gave, including an inferred
draft the owner confirmed. For "you decide", use `Decided by: agent default`.
Durable advisor decisions use `Decided by: advisor`, with `Source:` naming the brief's
Advisor decisions or a planning or change-course PR. Record them only through a
planning or change-course docs PR. If the owner overturns one, move it to Owner decisions.
A changed decision gets a new record with `Supersedes:` naming the old record.
Add `Superseded by:` to the old record and otherwise keep it.

Silence is not agreement. Never show or record an agent default as an owner decision.

After each round, record settled answers and remaining decisions. Revisit an
answer only if new evidence changes it. Do not invent the owner's answers.
When no decision is left open, including the real-use check, summarize the decisions
for to-brief and to-tasks. Follow `../planner/start.md` relative to this skill's base
directory for the single approval and planning PR, including memory changes.
Do not implement code.
When used alone as `/sousbot:interview`, stop after the planning PR. Do not start tasks;
tell the owner to merge that PR and use `/sousbot:run <brief>` to start the build.
When invoked by `/sousbot:run`, return to that command for its build continuation.
