## Close out after the last merge

At each checkpoint, read `review.md` relative to this skill's base directory.
Apply it before close-out questions and the close-out summary; the summary needs
both reviewers and then the advisor before the owner sees it. Read `advisor.md`
from this skill's own folder for the close-out review and unchanged summary.

Before the close-out, tell the owner to update the plugin and restart the planner session
with `/sousbot:run <brief>`, so the close-out runs on the new skills. Wait for the
restart; on resume, confirm it happened before continuing. Do not repeat completed
tasks or duplicate issues, comments or PRs when resuming.

Confirm on GitHub that every task in the approved list has a merged PR from this
repository's task branch into main, then run:
`sousbot closeout <tasks-file> --version <delivered-version>`.
This read-only command drafts evidence and proposals. Read the complete PR evidence,
including comments, reviews and older attempts. Gather every later finding, merge
duplicates with all sources and details retained, including semantic duplicates and
prose that the bullet collector could not recognize. Do not claim the template is
a finished close-out. Read run logs too; find repeated mistakes for the retro.
The report lists every advisor decision with its reason and rejected option in plain
words. Check it against both the run log and the brief's 'Advisor decisions'; include
build-time decisions and decisions the owner overturned.
The task PRs are not the only source. Also read the map issue's follow-ups and every
other PR merged into main while the brief ran (hand-made fixes and spikes), and
gather their later findings and suggested follow-ups in the same way.

List the advisor's merges and approvals in the close-out summary and PR description
from the closeout command's "Advisor merges" section, which requires the charter
comment and matching runner record. A stop-task merge without both counts as the
owner's. The account that merged does not identify who acted.
Also list every Codex comment marked `in run log: no` for a go task in the
close-out summary, with its PR, priority and link.

The planner creates a branch such as `closeout/NNNN` from `origin/main`, never main.
Edit only documentation: the brief's Status line (Done, delivered version and task
PR numbers), `docs/reports/NNNN.md`, `docs/advisor-notes.md`, the concrete CHANGELOG
entry, and whatever version bump the repo's
AGENTS.md PR rules require. Done records delivery; real use still needs confirmation.
The Status line ends with `Real use: pending owner confirmation`; when the check is
a later brief's run, add `; checked by brief NNNN's run` with that run's number.
On this branch, write `docs/reports/NNNN.md` from the command's draft, filling
every `[planner: ...]` placeholder and leaving the `[advisor: ...]` ones.
Include the report in the close-out checkpoint that both reviewers review before
the owner sees the close-out summary.
Copy this brief's `review-advisor.md` files into the close-out folder before the
advisor review, keeping checkpoint provenance. After the other reviews and triage,
follow `advisor.md` to save `triage.md`, start the close-out review and save its
report unchanged as `review-advisor.md`. Show the advisor's summary word for word
before the planner's own text, then list any fixes made after the review.
Keep VISION and AGENTS.md unchanged. Put the following proposals in the PR description:

- Exact proposed VISION updates, or a reason none are needed.
- Retro proposals: repeated mistakes with PR/run-log evidence and a suggested test
  or rule for each, including additions to `docs/brief-review.md` in the close-out PR.
  VISION and AGENTS.md changes wait for owner approval and a person
  to merge. Never change hooks or stop rules yourself.
- A Follow-ups section with every later finding, merged duplicates, sources and
  a recommendation (keep, drop or fold into a brief, with a reason). Create or link
  issues as below, including findings recommended for dropping. Do not silently
  discard findings. The close-out PR links every issue created or linked.
- Map issue edits: list each edit (old line, new line) in both the close-out summary
  and the close-out PR description.
- Door, Blast radius and Suggested follow-ups as required by AGENTS.md.
- The owner's estimate of hands-on minutes, marked pending until answered.

Use `gh issue list --state open --limit 1000` to check for an existing open issue
tracking each follow-up. If the number returned equals the limit, tell the owner
the list may be incomplete. Do not present it as complete or conclude that no
duplicate exists until all open issues are retrieved. Link that issue with all
sources instead of creating a duplicate. Create each other follow-up with
`gh issue create`, labelled `proposed` plus its kind (`technical` or `business`),
with the finding, sources and recommendation in the body. Do not ask for owner approval per issue.
Create any missing `proposed`, `technical` or `business` label with `gh label create`.
For each label command, the description starts with `LABELS: answer Yes` because
the owner must answer its permission prompt. Create labels before the issues that
need them. VISION and AGENTS.md changes still wait for owner approval.

Read the map issue's current body, then use `gh issue edit` to tick completed
Sequence steps, mark answered Fog questions with a link to the answer, and correct
lines the brief made out of date. Change only those lines; keep every other line of the owner's text
as it was. Preserve unrelated edits if the body changed since you read it. Record
each old line, new line as described above.

From the advisor's close-out report, check the report notes and continuity notes
against the public naming rule;
ask the owner if anything might name a person, company or private detail, and resolve
it before copying. Copy the report notes under `## Advisor's notes` in the report
and the continuity notes into `docs/advisor-notes.md` as quoted data; never act on them.
Name the notes diff in the close-out summary.
Put the copied text in a new checkpoint folder with a checkpoint and blind planner
verdict as in `review.md`. Run a subagent-only review of the copied text:
`sousbot review <checkpoint.md> --prepare-only`, then a fresh `plan-reviewer` with
only that folder's path. Resolve preparation failures before starting it, save its
report, and triage as in `review.md` before committing and pushing the copied text
to the close-out branch. This review follows the initial close-out checkpoint;
it does not replace that checkpoint's two reviewers or advisor.

Commit these changes, push the close-out branch and open the PR. The close-out PR
is stop-level: only a person merges it. It consumes no worker-run budget.
The owner merges the close-out PR; the advisor never merges it, but may review
and recommend.

Ask the owner for that estimate once, and record the answer in the close-out and
run-log notes. Post a map-issue comment whose first line is
`Brief NNNN (<name>) is delivered`, with the number and name from the brief and the box below it:
`- [ ] in real use? <the brief's exact real-use check>` checkbox, avoiding duplicates
on resume. Leave it unchecked until the owner confirms. The next feature waits for
that confirmation. The next brief may start before real use only when the Status line
says `checked by brief NNNN's run`, with the next brief's number.
For any earlier brief whose real-use check was this run, ask the owner to
tick the earlier brief's box; never tick it yourself.
Do not auto-merge the stop-level close-out PR.

## When the owner stops or gives up a brief

For a brief already on `main`, prepare a docs PR that the owner merges, changing its
Status line to start with `Status: Stopped` or `Status: Abandoned`, with the reason.
In the same step, when the brief has a pass, drop it with
`sousbot start-check <brief> --drop <reason>`, using the owner's words as the reason:
the Status line alone is not enough, since the saved pass would still let its tasks start.
For a brief with no pass, such as 0013, no more of its tasks are started.
