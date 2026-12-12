Status: Done | Version: 0.0.64 | Task PRs: #94, #95, #97, #98 | Real use: pending owner confirmation

# Brief: independent review at every owner checkpoint

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
The owner gets a second opinion on the planner's work by pasting its output into a
separate chat. That is slow, depends on the owner remembering to do it, and the outside
chat does not see the repo. Brief 0003 also showed a second gap: its Owner decisions
said "Scope: #47, #49, #50 items 1 to 6" instead of writing the decisions out, workers
cannot read issues, and the decision records seeded from it were marked as agent
defaults (#86).

### Outcome
- Before the planner shows the owner anything that needs an answer, the plan has been
  reviewed by a fresh Claude subagent, and at the approval summary and the close-out
  also by Codex in a read-only sandbox.
- The planner writes its own verdict before it reads any review, so it cannot simply
  give way to a reviewer.
- The owner sees the checkpoint plus one Review line (findings fixed, findings disputed
  with both views), and can ask for the full review.
- Briefs write owner decisions out in full, and both reviewers check for it.

### Real-use check
Real-use check: brief 0004's close-out and brief 0005's planning run with the reviews,
after the owner updates the plugin. The owner checks. Evidence: (1) every reviewed
checkpoint message carries a Review line; (2) each checkpoint has a saved file in which
the planner's verdict was written before the review report; (3) Codex's report exists
for the approval and close-out checkpoints; (4) during those two steps the owner does
not paste planner output into an outside chat for a second opinion; (5) at least one
finding across those steps is real and is fixed or shown to the owner. If every review
says "no findings", the check is inconclusive, not passed.

### Serious harm
1. A stop-level action (a live write, a delete, a push to main, a change to hooks or
   stop rules) happening without a person.
2. Work reported as done or verified when its tests did not run or did not pass.
3. A run that is stuck or stopped without anyone being told.
4. The planner acts on something the owner did not approve: a `proposed` issue becomes
   work, an agent default is recorded as an owner decision, or a map-issue edit loses
   the owner's text.
5. A review is reported as done when it did not run, a reviewer's finding is dropped
   without being shown, a reviewer changes a file, or a business dispute is settled
   without the owner.

R4 and R5 touch harm 5 (a reviewer changes a file). R8 to R11 touch harm 5.

### Owner decisions
- Scope: independent review before every owner checkpoint, as set out in issue #50's
  item 7 and written out in full in R1 to R12 below: every interview question round,
  the approval summary, every owner question during a build, and the close-out. A fresh
  Claude subagent reviews every checkpoint; Codex also reviews the approval summary and
  the close-out. If this scope does not fit in 6 tasks, the fallback is: reviews at the
  approval summary and the close-out (both reviewers) and at owner questions during a
  build (subagent only), with interview rounds unreviewed. Reason: brief 0005's planning
  is mostly interview rounds, the main place the owner still pastes output elsewhere.
- Real-use check and serious harm as above, including harm 5.
- Codex reviews through a new `sousbot review` command that reuses the Codex worker
  launch, not through `codex exec` flags typed from skill text. A test checks that it
  runs Codex with `--sandbox read-only`, since the worker default is `workspace-write`.
- The subagent is a plugin agent limited to Read, Grep and Glob. Neither reviewer has
  network access, so the checkpoint folder holds a copy of the map issue and of every
  issue or PR the checkpoint cites, body and comments.
- `docs/brief-review.md` and `skills/planner/review.md` are stop-files (added to
  AGENTS.md in this brief's planning PR). `review.md` holds the triage rules, including
  "a business dispute always goes to the owner" (harm 5), so it needs the same
  protection as the checklist and the reviewer agent. As a result t04 is stop-level.
- A brief's Owner decisions are written out in full. An issue number may be given as
  the source of a decision but never stands in for it, because workers cannot read
  issues. The to-brief template says so and `docs/brief-review.md` checks it. (R7)
- Proposed-issue review at this brief's start: #84, #90, #91 and #92 kept; #85, #86 and
  #87 folded into this brief's planning PR; #88 dropped.
- Decision records 0051, 0052, 0053, 0054, 0056, 0057, 0058 and 0059 are owner
  decisions: each was in brief 0003's scope, which the owner confirmed, and #47, #49 and
  #50 record them. 0055 (how supersession works) stays an agent default. 0053 now
  supersedes 0002. (#86)
- Seeded decision records are re-dated: each takes the date its source brief's planning
  PR merged (brief 0001: 2026-12-02, brief 0002: 2026-12-07, brief 0003: 2026-12-09),
  and records the owner confirmed from issues take the date the owner wrote the
  decision there. (#85)
- A new record supersedes 0034: PowerShell rules and the `:**` push prefix were
  confirmed in both tools by brief 0002's real-matcher recheck on 2026-12-09. (#87)
- Order after this brief: brief 0005 (runner fixes before the freeze: #39, #44, #67,
  #68, #84 and the notice-marker collision from PR #21) comes after this brief and
  before the 0.1.0 tag; first-app readiness (#38, #43, #54, #69) comes after the tag.
- Versions stay on 0.0.x patch bumps.
- Added during the run (2026-12-12): the plugin manifest lists the agent file, not
  its folder: `"agents": ["./agents/plan-reviewer.md"]`. The manifest's `agents` key
  accepts only `.md` files ("Directories aren't accepted") and replaces the default
  `agents/` scan, so the folder entry this brief first asked for would not load the
  agent. Codex's GitHub review raised it as a P1 on #95 after the runner had stopped
  t02; the owner fixed it by hand on #95's branch (758a74e), and
  `claude plugin validate .` passed. R5 and its test now say so. (R5)
- Added during the run (2026-12-12): `docs/brief-review.md` gains a check: "A
  requirement that relies on an outside tool's format or behavior (a manifest key, a
  CLI flag, a permission rule syntax) cites the documentation it comes from, or is
  marked unverified with a manual check." Reason: two requirements were wrong about an
  outside tool and passed review, brief 0002's permission rules ending in `:*` and
  this brief's `agents` folder entry. t03 adds it. (R6)

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- `agents/**` and `src/sousbot/review.py` join the stop-files in the planning PR, so a
  later go task cannot widen the reviewer's tools or weaken the read-only sandbox. As a
  result t01 and t02 are stop-level and the owner merges them.
- Checkpoint folders live under `.sousbot/planner/checkpoints/` (git-ignored), one
  numbered folder per checkpoint.
- `sousbot review` times out after 540 seconds by default, so one planner command fits
  inside one tool call.
- Review runs are not counted in the brief's worker-run budget: that brake limits task
  workers, and reviews are bounded by the number of checkpoints.
- A change-course approval during a run (planner SKILL.md) is a checkpoint too, since
  it asks the owner to approve a change.

### Not in scope
- Code that refuses to post an owner question without a review file. Skill text first;
  a later brief can add this if reviews are skipped.
- A pressure-test step in the interview (#91) and a reviewer on a different model for
  task diffs (#92).
- Run-log entries for reviews.
- Brief 0005's runner fixes, first-app readiness, and the 0.1.0 tag.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this. It may be as long as it needs to be.

### Required behavior

**Checkpoints**

1. **What is a checkpoint.** Before the planner shows the owner anything that needs an
   answer, it holds a checkpoint: each interview question round, the approval summary
   (brief and task list), each owner question during a build (an owner decision from
   triage, a stall or brake the owner must resolve, a risk dispute), a change-course
   approval, and the close-out summary. Runner stops that the planner settles itself
   are not checkpoints.
2. **Checkpoint folder.** Each checkpoint is a numbered folder
   `.sousbot/planner/checkpoints/NN-slug/` holding `checkpoint.md` (exactly what the
   owner will be shown, followed by a `## Planner verdict` section), the issue copies
   (`issue-N.md`), and the reports (`review-subagent.md`, `review-codex.json`,
   `review-codex.md`).
3. **Blind verdict first.** The planner writes its own recommendation under
   `## Planner verdict` before it runs any review or reads any report, and does not
   edit that section afterward.

**`sousbot review` (code)**

4. `sousbot review <checkpoint.md> [--prepare-only] [--timeout SECONDS]`:
   1. Exits 2 and runs nothing when the file is missing or has no non-empty
      `## Planner verdict` section, saying which.
   2. Reads the map-issue number from AGENTS.md's `## sousbot` section (`map-issue:`,
      as `stoplist.py` parses it) and every `#N` cited in `checkpoint.md`, and writes the
      map issue and each cited issue or PR (body and every comment, with author and
      date) to `issue-N.md` in the checkpoint folder, using `gh`. If any one cannot be
      fetched it exits nonzero naming the number, and runs no review.
   3. With `--prepare-only` it stops after the copies and lists the files written.
   4. Otherwise it runs Codex through the existing worker launch with
      `--sandbox read-only`, never `workspace-write`, network off, high reasoning
      effort, `--cd` at the repo root, an output schema for findings, and the last
      message saved to `review-codex.json`. The prompt (fixed in code) sets the focus,
      safety and serious harm ("can any step touch real external things: a real repo,
      real data, a live write?"), names what to read (the checkpoint folder, AGENTS.md,
      VISION.md, `docs/decisions/`, `docs/brief-review.md` and the code), forbids reading
      anything else under `.sousbot/`, asks for findings rated P0 to P3 each with
      evidence (file and line, or quoted text), and says to edit nothing.
   5. Exits 2 without running when `review-codex.json` already exists: a new review
      needs a new checkpoint, so no report is overwritten.
   6. On a Codex failure, a timeout (default 540 seconds) or output that does not match
      the schema, it exits nonzero, keeps Codex's events and stderr in the folder, and
      writes no report. It never prints "no findings" for a failed run.
   7. On success it writes `review-codex.md` (the findings in readable form) and prints
      one line: `Codex review: N findings (P0 a, P1 b, P2 c, P3 d): <path>`.
   8. The README documents the command, its read-only sandbox, and that review runs
      are not counted in the worker-run budget.

**Subagent reviewer**

5. `agents/plan-reviewer.md` is a plugin agent whose tools are exactly Read, Grep and
   Glob, and the plugin manifest lists that file (`"agents":
   ["./agents/plan-reviewer.md"]`; the key accepts only `.md` files, not a folder, and
   replaces the default `agents/` scan). Its focus is scope and
   feasibility: can every step be done by whoever it names (workers have no network;
   the planner cannot open sessions)? Does every check have a pass and fail rule? Does
   anything leave the repo dirty? It reads the checkpoint folder, AGENTS.md, VISION.md,
   `docs/decisions/`, `docs/brief-review.md` and the code, and nothing else under
   `.sousbot/` (no interview transcript or planner notes). It reports findings rated
   P0 to P3, each with evidence, or the words "no findings", and edits nothing.

**Checklist and brief template**

6. `docs/brief-review.md` is the checklist both reviewers apply. It starts with: can
   every step be done by whoever it names; does every check have a pass and fail rule;
   does anything leave the repo dirty; can any step touch real external things (a real
   repo, real data, a live write); does anything in the checkpoint text or the planning
   PR's title, description and files name a private person, company, project, path or
   business detail (the repo is public); are the brief's Owner decisions written out in
   full rather than as issue pointers; are BUSINESS questions shown without a pick;
   does every requirement that relies on an outside tool's format or behavior (a
   manifest key, a CLI flag, a permission rule syntax) cite the documentation it comes
   from, or is it marked unverified with a manual check. It says that it grows from
   each close-out's retro, through the close-out PR.
7. The to-brief template's Owner decisions placeholder says to write each decision out
   in full; an issue number may be cited as the source but never stands in for the
   decision, because workers cannot read issues.

**Planner (skill text)**

8. **Running the reviews.** A new `skills/planner/review.md` holds the checkpoint rules;
   `SKILL.md`, `start.md`, `closeout.md` and the interview skill say to read it at each
   checkpoint. At a checkpoint the planner writes `checkpoint.md` and its verdict, then
   runs `sousbot review --prepare-only` (subagent-only checkpoints) or `sousbot review`
   (approval summary and close-out), starts the `plan-reviewer` subagent with only the
   checkpoint folder's path, and saves its full report as `review-subagent.md` before
   triage.
9. **Triage, evidence before argument.** Before disputing a finding, the planner tries
   to settle it by reading code, running a check or reading docs. Then:

   | Subagent | Codex | Planner | Result |
   |---|---|---|---|
   | raises | raises | agrees | Fixed |
   | raises | raises | disputes | Asked explicitly, never defaulted |
   | raises (either one) | | agrees | Fixed |
   | raises (either one) | | disputes | Disputed: technical P2 or lower defaults to the planner's side; P0 and P1 are asked explicitly |
   | says X | says not-X | picks | The planner decides with a reason; the owner decides if it is a business question |
   | nothing | nothing | | "Review: no findings" |

   A business dispute always goes to the owner with no default.
10. **What the owner sees.** The checkpoint plus one Review line, for example
    "Review: 4 findings: fixed 3 (list); 1 disputed (both views and options)". Fixes
    are listed so the owner can undo them. One reply covers everything: "as
    recommended" accepts the planner's side on defaulted disputes, and nothing is
    decided by silence. "Show me the full review" shows the saved reports.
11. **No false "no findings".** "Review: no findings" is shown only when every review
    the checkpoint needs has a saved report and none has a finding. A review that
    failed or did not run is shown as `Review: <reviewer> failed: <reason>`. The planner
    may retry a failed review once, in a new checkpoint folder; it never shows a
    checkpoint as reviewed without the reports.
12. **Close-out.** The close-out's retro proposes additions to `docs/brief-review.md`
    in the close-out PR, which a person merges. Each skill and planner file stays under
    150 lines.

### Chosen design
- **A `sousbot review` command over `codex exec` typed from skill text (R4):** the
  read-only sandbox, the verdict-first check and the no-overwrite rule are enforced in
  code and tested offline with a fake Codex (VISION principle 3). Reusing the worker
  launch keeps the Windows handling already proven for workers.
- **A plugin agent with three read tools (R5)** over a general-purpose subagent: it
  cannot edit or run commands whatever its prompt says. The planner fetches what it
  would have needed the network for, which also fixes exactly what both reviewers see.
- **Issue copies made by the command (R4.2)** rather than by the planner: every cited
  issue is copied, or the review does not run.
- **Review rules in their own planner file (R8)**, read at each checkpoint, so the
  other planner files stay under 150 lines.
- Considered: making the command that posts owner questions refuse without a review
  file. Left for a later brief, if reviews turn out to be skipped.

### Constraints for the future
- The plan reviewers never get write tools or a write sandbox.
- The planner's verdict is written before any review is read.
- "Review: no findings" requires saved reports; a failed review is never shown as clean.
- Business disputes always go to the owner.
- A brief's Owner decisions are written out in full.

### Tests (red/green, offline)
- **R4:** with a fake `codex` and fake `gh`: the command line holds `--sandbox` followed
  by `read-only` and never `workspace-write`; a missing file or an empty verdict exits 2
  with no `gh` or Codex call; every cited `#N` and the map issue are copied with body
  and comments; a fetch failure exits nonzero naming the number and runs no Codex;
  `--prepare-only` makes no Codex call; an existing `review-codex.json` exits 2 and is
  unchanged; a Codex failure, a timeout and schema-invalid output each exit nonzero
  with no report and no "no findings" line; a valid report prints the summary line and
  writes `review-codex.md`.
- **R5:** `tests/test_plugin.py` reads the agent file's front matter: tools are exactly
  Read, Grep and Glob; the body names the focus questions, P0 to P3 with evidence,
  "no findings", no edits, and nothing else under `.sousbot/`; the manifest's `agents`
  key is a list of existing `./agents/*.md` files that includes every agent file.
- **R6, R7:** phrase checks on `docs/brief-review.md` (each checklist item, the
  public-repo naming check, owner decisions in full, outside-tool requirements cite
  their documentation or are marked unverified with a manual check) and on the to-brief
  template.
- **R1 to R3, R8 to R12:** phrase checks on `skills/planner/review.md` and the files
  that point to it: the checkpoint list, the folder layout, the verdict written first,
  both commands, the subagent name, the triage table rows, the business-dispute rule,
  the Review line, "as recommended", "Show me the full review", the failed-review line,
  and the close-out checklist proposals. Each skill and planner file is under 150 lines.

Manual checks (not tests):
- The plugin loads `plan-reviewer` after the plugin update (it appears as an agent in
  the planner session).
- The real-use check above, during this brief's close-out and brief 0005's planning.

### Tasks
See [0004-tasks.json](0004-tasks.json).
