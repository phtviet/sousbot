## Checkpoints

Before showing the owner anything that needs an answer, hold a checkpoint:
- Brief start (the proposal-choices checkpoint in `start.md`).
- Each interview question round.
- The approval summary (brief and task list).
- Each owner question during a build: a triage decision, a stall or brake the
  owner must resolve, or a risk dispute.
- A change-course approval.
- The close-out summary.

Runner stops that the planner settles itself are not checkpoints.
Read this file at each checkpoint, including questions not named above.

## Prepare and review

1. Create a new numbered folder `.sousbot/planner/checkpoints/NN-slug/`
   (git-ignored). It holds:
   - `checkpoint.md`: exactly what the owner will be shown, followed by a
     `## Planner verdict` section.
   - `issue-N.md`: the map issue and each cited issue or PR, body and every comment.
   - Reports: `review-subagent.md`, and at two-reviewer checkpoints
     `review-codex.json` and `review-codex.md`.
2. Write `checkpoint.md` and your own non-empty recommendation under
   `## Planner verdict` before running any review or reading any report.
   Do not edit the verdict afterward. For options-first questions, the non-empty
   verdict gives options and reasoning with no pick until the owner answers.
   Add these lines at the start of their own lines whenever the named file exists:
   `Brief: docs/briefs/NNNN-slug.md`, `Tasks: docs/briefs/NNNN-tasks.json`,
   and, for run evidence, `Run: .sousbot/runs/<run-id>` (the run folder).
   Use repo-relative paths inside those folders, with no `..` components.
   An interview round held before the brief is written has none.
   The command refuses reserved copy names (case-insensitive): `checkpoint.md`,
   the checkpoint file's own name, `run-log.jsonl`, `state-excerpt.md`,
   `.review-codex.lock`, names starting with `triage` or `review-`, and
   `issue-<digits>.md`. It also refuses two copies with the same name.
   The command copies the named brief, task list, run log and state excerpt into
   the checkpoint folder; missing or refused paths must be resolved before review.
3. For subagent-only checkpoints (brief start, interview rounds, build questions and
   change-course approvals), use:
   `sousbot review <checkpoint.md> --prepare-only`.
   For the approval summary and close-out, use `sousbot review <checkpoint.md>`
   to prepare the issue copies and run Codex too. Replace `<checkpoint.md>` with
   the checkpoint file's path. In the sousbot repo use `uv run sousbot`.
   Read the command's output and exit code. If preparation fails, resolve the
   missing evidence before starting a reviewer; report failure as below.
4. Start a fresh `plan-reviewer` subagent with only the checkpoint folder's path.
   Its agent instructions define its read-only tools, focus and allowed sources;
   do not pass interview transcripts, planner notes or an extra briefing.
   Save its full report as `review-subagent.md` before triage.

## Triage: evidence before argument

Before disputing a finding, try to settle it by reading code, running a check or
reading docs. Keep the evidence and reason with the finding. Apply every row:

| Subagent | Codex | Planner | Result |
|---|---|---|---|
| raises | raises | agrees | Fixed |
| raises | raises | disputes | Asked explicitly, never defaulted |
| raises (either one) | | agrees | Fixed |
| raises (either one) | | disputes | Disputed: technical P2 or lower defaults to the planner's side; P0 and P1 are asked explicitly |
| says X | says not-X | picks | The planner decides with a reason; the owner decides if it is a business question |
| nothing | nothing | | "Review: no findings" |

At subagent-only checkpoints apply the either-one rows; the nothing row still
requires every report needed for that checkpoint. A missing reviewer is not a
reviewer with no findings. A business dispute always goes to the owner with no default.
Apply decision 0082 to BUSINESS questions, following the interview rules.
Do not silently drop findings.
An advisor finding the planner disputes goes to the owner with no default.
A Codex plan-review finding against an advisor decision goes to the owner with both
views at any priority, overriding the technical P2-or-lower default above.

After triage, read `advisor.md` from this skill's own folder. For brief start,
interview rounds, approval and close-out only, save `triage.md` and run the advisor
last, saving `review-advisor.md`. At approval and close-out show its summary
word for word before the planner's own text, followed by any fixes made after it.
The advisor decides TECHNICAL interview questions in its checkpoint review, with
reason and rejected option recorded in the brief's 'Advisor decisions'. It passes
BUSINESS or unsure, guard, charter and one-way questions to the owner. A round with
no BUSINESS question does not stop for the owner unless an owner-only exception applies.
For BUSINESS recommendations, show the advisor's; keep the planner's blind pick in
its verdict. If they differ, show both views with reasons and no default. Options-first
questions carry no pick from either until the owner answers.
The advisor supplements the reviews above; it does not review change-course approvals.
Build questions go to the advisor under `advisor.md`; follow `build-questions.md`
for the separate folder, prior planner view and brake flow.
Follow advisor.md's model-warning and owner-wait rules.

## Save the final question

For every checkpoint that waits for the owner's reply (brief start, interview rounds,
approval, change of course, build questions and close-out), after the last fix to the
text, run `sousbot question save <round.json>` and show exactly what the command prints.
If saving fails, resolve it before showing the question. Write both the JSON input and
the text file inside the checkpoint folder under `.sousbot/planner/checkpoints/`.
The text file holds everything the owner is shown in that message, the advisor's quoted
summary included, and leaves out only the `## Planner verdict` section. Include the
Review line and fixes too. `text_file` is a path from the folder where the command runs.
Set it to that file's path and put the folder's name,
without a path, in `checkpoint`. Give the task's id in `task` when the question also
goes to `sousbot task decide <id> <decision-file>`, so status shows it once.
The input also gives `brief` (four digits), `title`, `answer_in`, `decisions` (each
with `number`, `title`, `options_first`) and `still_open` (every earlier open decision's
`<round>#<number>` reference). Keep the decisions' titles in the text;
`still_open` is an empty list if none remain.
For an options-first decision, set `options_first` to true and give no recommendation
in the saved text. When the owner answers, close each decision the reply settles, and
only those: `sousbot question close <round>#<decision> --as answered --note <text>`.
For a put-off decision use `sousbot question close <round>#<decision> --as put-off --to <brief>`;
for a withdrawn one use `sousbot question close <round>#<decision> --as withdrawn --reason <text> --replaced-by <reference-or-none>`.
Mark a checkpoint with no question with `sousbot question none <checkpoint> --reason <text>`.
A summary or note from the main chat is not an owner decision. Ask the owner before
building on it; both planning routes read this file at every checkpoint.

## What the owner sees

Show another agent's words unchanged in a quote block, with a line before it saying
whose they are and that they are unchanged, and a line after it saying that the
planner's words start again. Each decision starts with one plain sentence on what it is about,
names a thing before using its label, and links each issue and pull request it mentions.

Show the checkpoint plus one Review line, for example:
`Review: 4 findings: fixed 3 (list); 1 disputed (both views and options)`.
Fixes are listed so the owner can undo them. Include both views, evidence and
options for disputes, and identify defaults and questions needing explicit answers.
One reply covers everything: "as recommended" accepts the planner's side on
defaulted disputes, and nothing is decided by silence. It does not default a
business or advisor dispute or replace an explicit answer required by the table.
"Show me the full review" shows the saved reports.

Show `Review: no findings` only when every review the checkpoint needs has a saved report
and none has a finding. A review that failed or did not run is shown as
`Review: <reviewer> failed: <reason>` instead. The planner may retry a failed review once,
in a new checkpoint folder, writing the checkpoint and blind verdict there first.
Keep the old folder and reports; the planner never shows a checkpoint as reviewed
without the reports. If the retry fails, show the failure and what is needed to resume.

## Close-out

The close-out's retro proposes additions to `docs/brief-review.md` in the
close-out PR, which a person merges. Tie each proposal to repeated mistakes and
PR/run-log evidence, with a suggested check or rule. Keep each skill and planner
file under 150 lines.
