---
name: interview
description: Resolve product and feature decisions with the owner before writing a brief.
---

Read the request and existing files first: AGENTS.md, VISION.md, the map issue if
available, relevant briefs, task lists and the code needed to understand current
behavior. Say when a source is unavailable. Reuse settled decisions and do not
ask the owner for facts the files already answer.

Ask in rounds. In each round ask only the decisions that the rest depend on;
defer dependent questions until their prerequisites are settled. Keep each round
small enough to answer together. For every question include:

- BUSINESS or TECHNICAL, so the owner knows what kind of decision it is.
- The decision, practical options and a recommended answer with a short reason.
- What the answer changes about scope, behavior, risk or acceptance.

BUSINESS covers the problem, intended users, outcome, scope, serious harm and
anything only the owner's domain knowledge can decide. TECHNICAL covers design,
interfaces, dependencies and verification; ground recommendations in existing code.
Use plain words and explain technical tradeoffs in terms of their effect on users.

Always ask the Real-use check as a BUSINESS question: what observable use by a
real person will show this feature is working, and who will check it? Give a
recommended answer, but let the owner decide. Tests alone are not real use.

After each round, record settled answers and remaining decisions. Revisit an
answer only if new evidence changes it. Do not invent the owner's answers or
treat silence as agreement. Stop when no decision is left open, including the
real-use check. Summarize the decisions for to-brief; do not implement code.
