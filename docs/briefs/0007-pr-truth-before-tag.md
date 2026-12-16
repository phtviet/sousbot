Status: Done | Version: 0.0.86 | Task PRs: #134, #135, #136, #137 | Real use: pending owner confirmation

# Brief: PR text and one-way doors before the tag

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
Brief 0006 made the runner's PR text more accurate, but three things still go wrong
before the 0.1.0 tag:

- **A one-way door can merge without the owner.** The runner merges a go task even when
  its handoffs say `Door: one-way`, because the level comes only from stop files. Seen on
  #122 (brief 0006) and #31 (brief 0001). VISION non-goal 2 says sousbot is "not
  unattended for one-way doors", and the advisor charter keeps one-way doors with the
  owner (#130).
- **The PR description goes stale after a fix round.** The runner writes it once, when
  it opens the PR. After a fix round on an open PR (an owner fix, or a fix of findings
  after the push) it still says `Fix rounds: 0`, has no fix line in its summary and
  keeps only the builder's follow-ups. Seen on #126. A fixer's handoff also lists every
  file on the branch (8 on #126) instead of the files it changed (2). This is why brief
  0006's real-use part 1 failed as written (#127).
- **Workers repeat two mistakes.** They try a bare `python` first, which fails in Codex's
  Windows sandbox (six handoffs in four briefs), and they list this task's own review or
  merge as a "Suggested follow-up" (seven handoffs in three briefs) (#128).

### Outcome
- A task whose handoffs say `Door: one-way`, from any role and round, stops at "ready for
  your review" with the reason, and only the owner merges it.
- After any fix round on an open PR, the PR description shows `Fix rounds: N`, a
  `Fix (fix round N)` line in its summary and every handoff's follow-ups.
- A fixer's handoff lists only the files that fix round changed. The stop level still
  reads the whole branch, and the handoff's stop-files list says it covers the branch.
- The worker prompt says to run Python as `uv run python`, to read and write text files
  as UTF-8, and that follow-ups exclude reviewing or merging this task.
- The 0.1.0 tag follows this brief.

### Real-use check
Real-use check: brief 0007's own run from t02 on, and brief 0008's run. The owner checks.
A **qualifying PR** is a task PR with a fix round after it opened, run by a runner that
`task start` launched from a checkout whose local main already included t02 and t03 (the
runner's code is fixed when it starts, so t02's and t03's own PRs never qualify).
Evidence:
1. **PR text after a fix round (brief 0006's part 1, rerun).** At t04's "ready for your
   review" stop the owner asks for one small change as an owner fix, so t04's PR
   qualifies. Each qualifying PR's description shows `Fix rounds: N` and a
   `Fix (fix round N)` line; its title ends at a whole word within 72 characters; its fix
   handoffs are headed by role and fix round; its Door line matches the handoffs; and its
   fixer's handoff, under "Files changed in this round", lists exactly the files in that
   fixer's `<task>: fixer (fix round N)` commit. The "Stop files changed on the branch"
   section covers the whole branch and is not part of this item. Any qualifying PR
   missing any item fails. One qualifying PR is enough (this lowers brief 0006's two-PR
   threshold for this rerun). If t04 gets no owner fix (for example, its three fix rounds
   are used up before its stop), this part is inconclusive.
2. **One-way doors stop (#130).** Every task run by a runner that included t01 and has a
   handoff saying `Door: one-way` stops at "ready for your review" with the one-way
   reason, and no such PR is merged by the runner or carries the advisor's merge comment.
   Any such merge fails. With no such task in t02 to t04 or brief 0008's run, this part is
   inconclusive.
3. **Worker prompt (#128).** In brief 0008's run, no worker handoff shows a failed bare
   `python` command or a `UnicodeDecodeError`, and no `follow_ups` entry asks to review
   or merge that task itself. Any such handoff fails; a run with no worker runs is
   inconclusive.

Parts 2 and 3 need brief 0008's run, so brief 0008 starts before this brief's box is
ticked, as briefs 0003 to 0006 did. Brief 0006's real-use check is part 1 of this brief's
run, so this brief starts before that box is ticked; at this brief's close-out the owner
is asked to tick brief 0006's box if part 1 passes.

### Serious harm
1. A PR or handoff tells the owner something false about a task: a fix-round count, a
   round's files, a Door line or a level.
2. A task with a one-way handoff merged by the runner or the advisor; or a change that
   makes the stop level stop seeing the whole branch's diff.
3. Work reported done or merged when it is not: tests that did not run or pass, or a task
   counted done whose PR was not merged into main.
4. A stop task merged by anyone other than the owner or the advisor under the charter,
   or a guard-loosening change merged without the owner's explicit OK.

R1 touches harms 1, 2 and 4. R2 and R3 touch harm 1, and R3 harm 2. R4 touches harm 3
only through what workers report.

### Owner decisions
All answered by the owner on 2026-12-16 at this brief's interview.
- Effort is set to high for this session.
- Proposed-issue review at this brief's start: #127, #128 and #130 folded into this
  brief; #129 dropped and closed with its reason; #131 (advisor continuity) kept for
  brief 0008.
- Scope: #130, #127 (PR description and a fixer's own files) and #128. The request said
  three tasks at most; the owner folded #130 in as a fourth, stop-level task.
- **One-way doors (#130), option (a).** Any handoff that says `Door: one-way`, from the
  builder, the reviewer or a fixer, in any round, makes the task stop-level. The runner
  never merges it. Under the advisor charter the owner keeps one-way doors, so the owner
  merges it, not the advisor. VISION non-goal 2 and the charter stay as written.
- **A fixer's own files (#127's second part):** in scope.
- **Real-use check:** as above, option (ii): the last task (t04, the worker prompt) is
  raised to stop-level so the owner can make a deliberate owner fix on it inside this
  brief; one qualifying PR is enough for part 1.
- **The tag.** Tag 0.1.0 after this brief's close-out is merged, whether or not brief
  0006's and brief 0007's real-use boxes are ticked by then, except that if brief 0006's
  part 1 fails or is inconclusive in this run, the close-out asks the owner before
  tagging (the inconclusive case was answered at approval). Versions stay on
  0.0.x patch bumps until the tag. This supersedes decision 0065 (tag after brief 0006).
  The owner tags; the map issue's Freeze gate line changes to "(after brief 0007)" at
  this brief's close-out (decision 0056).
- **Brief 0008** is the GitHub inbox (#106), brief reports (#104) and the advisor
  handbook (#131), after the tag.
- Brief 0005's real-use box is ticked on the map issue; its Status line becomes
  `Real use: confirmed 2026-12-16` in the planning PR.

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- **The one-way rule is built first (t01).** t02 to t04 then run on a runner that stops a
  one-way task, so no task in this brief can merge a one-way door unattended. t01 itself
  is stop-level (it changes `merge.py`), so it waits for a person either way.
- **The runner owns the PR description.** Each time the PR step runs on an open PR it
  rewrites the whole description from all handoffs and the task state. A hand edit to the
  description is replaced; the owner comments instead.
- **The description is sent through `gh api`** as a PATCH of the pull with a JSON body
  file, as every other free text is (`src/sousbot/github.py:1-8`), not with `gh pr edit`.
  Source: GitHub REST "Update a pull request",
  https://docs.github.com/en/rest/pulls/pulls#update-a-pull-request.
- **A round's files** are the diff from the HEAD the runner records just before the
  round's first worker run (after any owner commits are brought in) to HEAD after the
  runner's commit. A builder's round starts at the task base, so its list is the branch.
  The handoff's stop-files list stays the whole branch and is headed "Stop files changed
  on the branch". The run log's `actual_files` stays the whole branch. No handoff schema
  change: adding a schema field is what made #122 one-way.
- **Where the one-way rule lives.** The runner raises the task's level to stop when it
  saves a handoff that says one-way (never lowered), so the PR description's Level line
  already says stop and names the handoff. `step_merge` also checks the saved handoffs
  before any go merge, so a level saved before this change is covered.
- **Threat model for the one-way rule:** like the plugin hooks, it guards against honest
  mistakes, not deliberate evasion. It trusts the `door` value the worker reports (a
  schema enum). A worker that under-calls a one-way door is not caught by this rule; the
  runner's reviewer and Codex read the diff for that. Reviews rate bypasses that need a
  worker to misreport its Door as P2 or lower.
- **t01 and t04 are marked "loosens a guard: no"** (t01 tightens a guard; t04 changes
  prompt text). The advisor may merge either under the charter, unless one of that
  task's own handoffs says one-way, which leaves it to the owner.
- Order t01, t02, t03, t04, each depending on the one before: t01 to t03 all edit
  `engine.py`, and real-use parts 1 and 2 need the later tasks to run on the earlier
  fixes.
- **Worker-run budget 18:** 4 per task, plus 2 for the planned owner fix on t04 (a fixer
  and a reviewer).

### Not in scope
- #104 (brief reports), #106 (GitHub inbox) and #131 (advisor handbook): brief 0008.
- #129: closed.
- Tagging 0.1.0 and the README's early-release note: after this brief, by the owner.
- First-app readiness (#38, #43, #54, #69), after the tag.
- Rewording VISION non-goal 2 or the charter.
- Catching a worker that under-calls a one-way door.
- Changing the PR title after it opens.
- Any other open issue.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this.

### Required behavior

**One-way doors (`engine.py`, `merge.py`, `prbody.py`, planner skill)**

1. **A one-way handoff makes the task stop-level (#130).** When the runner saves a
   handoff whose `door` is `one-way`, from any role and round, it sets the task's level
   to `stop` (never lowered afterward, as with stop files). The PR description's Level
   line then reads, for example, `Level: stop. One-way door set by the reviewer, fix
   round 1.` `step_merge` (`src/sousbot/merge.py`) treats a task as stop-level when its
   state level is stop or any of its saved handoffs says one-way, so it never merges such
   a task. Its "ready for your review" stop reason names the one-way door, for example
   `one-way door (set by the builder); the owner merges; ready for your review`, followed
   by the usual PR, CI and Codex parts. A task with no one-way handoff and no stop file
   behaves as today. `skills/planner/SKILL.md`'s `stopped` handling says a task stopped
   for a one-way door waits for the owner, not the advisor; the file stays under 150
   lines.

**PR description (`engine.py`, `github.py`)**

2. **Description stays current (#127).** When the PR step runs on an existing open PR
   (`step_pr` in `src/sousbot/engine.py`, after a fix round or on a resume), after
   posting any unposted handoffs it replaces the PR's description with `pr_body(...)`
   built from all the task's handoffs and current state. A new helper in
   `src/sousbot/github.py` sends it through `gh_api` as
   `PATCH repos/{slug}/pulls/{number}` with payload `{"body": ...}`, never on the command
   line. Source: GitHub REST "Update a pull request", `body` parameter,
   https://docs.github.com/en/rest/pulls/pulls#update-a-pull-request. A failed update
   fails the step the way a failed handoff comment does; the PATCH is safe to resend.
   The PR's title is not changed. A closed or merged PR is not edited (today's stop
   stays).

**A round's files (`engine.py`, `handoff.py`)**

3. **A fixer lists its own files.** Before a builder or fixer round's first worker run,
   the runner records HEAD in the task state as that round's base (a retry of an invalid
   run in the same round keeps it). The handoff's `files_changed` is the diff from that
   base to HEAD after the runner's commit, empty when the round made no commit; with no
   recorded round base (older run state) it stays the whole branch. The handoff's
   `stop_files_changed`, the task level (`apply_level`) and the run log's `actual_files`
   keep using the whole branch's diff from the task base. The rendered handoff headings
   say "Files changed in this round (from git)" and "Stop files changed on the branch".
   No handoff schema field is added or changed.

**Worker prompt (`prompts.py`)**

4. **Two prompt rules (#128).** In `src/sousbot/prompts.py`, `_rules` tells workers to
   run Python as `uv run python` (never a bare `python`) and to read and write text files
   as UTF-8. `_output_block`'s `follow_ups` line says follow-ups exclude reviewing or
   merging this task. Both appear in the builder, reviewer and fixer prompts.

**Planning PR (not a task)**

5. Decision records `docs/decisions/0073-freeze-after-0007.md` (supersedes 0065, which
   gains `Superseded by:`) and `docs/decisions/0074-one-way-door-stops.md`; CONTEXT.md's
   "go/stop level" entry says a one-way handoff also raises the level and links 0074;
   brief 0005's Status line.
6. The folded issues (#127, #128, #130) get a comment linking this brief once the
   planning PR exists.

### Chosen design
- **One-way rule first (R1):** the other tasks then cannot merge a one-way door
  unattended while this brief runs.
- **Raise the level when the handoff is saved, and check again at merge (R1)** over a
  merge-time check alone: the PR description's Level line would otherwise say go while
  the task stops, which is harm 1.
- **Honest-mistake threat model (R1):** the rule trusts the worker's reported Door, as
  the plugin hooks trust an agent's intent (AGENTS.md review guidelines). Catching an
  under-called Door is the reviewer's and Codex's job, not this rule's.
- **Rewrite the whole description (R2)** over appending a fix-round section: `pr_body`
  already builds the full text from handoffs and state, so the description cannot drift
  from it. Cost: a hand edit to the description is lost.
- **`gh_api` PATCH (R2)** over `gh pr edit --body`: the module sends all free text as a
  JSON file so Windows quoting cannot break it, and the fake gh handles only `gh api`.
- **Per-round files without a schema change (R3)** over a new `round_files` field: the
  handoff schema has `additionalProperties: false`, and adding `fix_round` to it is what
  made #122 one-way.

### Constraints for the future
- The stop level and stop-file list always read the whole branch's diff from the task
  base.
- A task with any one-way handoff is never merged by the runner or the advisor. The rule
  guards honest mistakes; bypasses that need a worker to misreport its Door rate P2 or
  lower.
- The PR description always matches `pr_body` for the task's current handoffs and state
  after the PR step runs.
- Free text to GitHub goes through `gh_api` with a JSON body file.

### Tests (red/green, offline)
- **R1:** `tests/test_merge.py`: a go task with a reviewer handoff saying one-way stops
  with the one-way reason and is not merged; a go task whose state level is go but whose
  saved handoff says one-way (state from before the change) also stops; a two-way go
  task merges as today. `tests/test_pr_step.py` or `tests/test_engine.py`: saving a
  one-way handoff sets the level to stop and the Level line names the source.
  `tests/test_plugin.py`: `SKILL.md` names the one-way door waiting for the owner and
  stays under 150 lines.
- **R2:** `tests/test_pr_step.py` with the fake gh (`tests/fakes/fake_gh.py` gains a
  PATCH handler for `pulls/<n>` that updates the stored body): an owner fix round on an
  open PR leaves a description with `Fix (fix round 1)` and `Fix rounds: 1` and the
  fixer's follow-ups; a closed PR is not edited. `tests/test_github.py`: the helper sends
  the body in a JSON input file with method PATCH.
- **R3:** `tests/test_engine.py` (or `tests/test_handoff.py`): a fixer round that changes
  2 of a branch's 8 files lists the 2; a fixer round with no changes lists none; its
  `stop_files_changed` and the task level still reflect a stop file changed only by the
  builder; the run log's `actual_files` stays the branch's files; the rendered headings
  are the new ones.
- **R4:** `tests/test_worker.py`: the builder, reviewer and fixer prompts contain
  `uv run python`, UTF-8, and the follow-ups exclusion.
- **R5:** `tests/test_decisions.py` passes on the new records and supersede pair, and
  `CONTEXT.md` keeps the required terms.

Manual checks (not tests):
- The real-use check above, including the owner fix on t04.
- Brief 0006's real-use part 1, as part 1 above.

### Tasks
See [0007-tasks.json](0007-tasks.json).
