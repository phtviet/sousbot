## Close out after the last merge

Confirm on GitHub that every task in the approved list has a merged PR from this
repository's task branch into main, then run:
`sousbot closeout <tasks-file> --version <delivered-version>`.
This read-only command drafts evidence and proposals. Read the complete PR evidence,
including comments, reviews and older attempts. Gather every later finding, merge
duplicates with all sources and details retained, including semantic duplicates and
prose that the bullet collector could not recognize. Do not claim the template is
a finished close-out. Read run logs too; find repeated mistakes for the retro.
The task PRs are not the only source. Also read the map issue's follow-ups and every
other PR merged into main while the brief ran (hand-made fixes and spikes), and
gather their later findings and suggested follow-ups in the same way.

The planner creates a branch such as `closeout/NNNN` from `origin/main`, never main.
Edit only documentation: the brief's Status line (Done, delivered version and task
PR numbers), the concrete CHANGELOG entry, and whatever version bump the repo's
AGENTS.md PR rules require. Done records delivery; real use still needs confirmation.
Keep VISION and AGENTS.md unchanged. Put the following proposals in the PR description:

- Exact proposed VISION updates, or a reason none are needed.
- Retro proposals: repeated mistakes with PR/run-log evidence and a suggested test
  or rule for each. VISION and AGENTS.md changes wait for owner approval and a person
  to merge. Never change hooks or stop rules yourself.
- A Follow-ups section with every later finding, merged duplicates, sources and
  a reasoned issue-or-skip proposal. Ask for owner approval before creating GitHub
  issues. Create approved issues only; keep the skip reason for each skipped item
  and link approved issues in the close-out. Do not silently discard findings.
- Door, Blast radius and Suggested follow-ups as required by AGENTS.md.
- The owner's estimate of hands-on minutes, marked pending until answered.

Commit these changes, push the close-out branch and open the PR. The close-out PR
is stop-level: only a person merges it. It consumes no worker-run budget.

Ask the owner for that estimate once, and record the answer in the close-out and
run-log notes. Post a map-issue
`- [ ] in real use? <the brief's exact real-use check>` checkbox, avoiding duplicates
on resume. Leave it unchecked until the owner confirms. The next feature waits for
that confirmation. Do not auto-merge the stop-level close-out PR.
