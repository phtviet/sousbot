Status: Done | Version: 0.0.70 | Task PRs: #107, #108, #109, #110 | Real use: pending owner confirmation

# Brief: stop tasks finish in the runner

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
A stop-level task ends at "ready for your review" as soon as its PR is open, before CI
or Codex's GitHub review has finished. When the owner then wants a change, the runner
has no way to send the PR back to a fixer: `sousbot task decide` only answers a task
that is waiting for the planner, and `task start --fresh` refuses while the PR is open.
So the change is made by hand on the task branch, outside the runner's recheck and
review. That has happened in every brief so far (#21, #62, #83), and on 3 of the 4
tasks in brief 0004 (#95, #97, #98). On #95 a Codex P1 arrived after the runner had
stopped. In two of brief 0004's hand fixes (#97, #98) skill text asked for something
the code or another skill refused, and neither the phrase tests nor the runner's
reviewer saw it.

### Outcome
- A stop task waits for CI and Codex's review like a go task, sends open Codex P0/P1
  findings to the planner as a triage, and stops at "ready for your review" with the CI
  result and the review state in its message, instead of merging.
- When the owner wants a change on a task stopped at its PR, the planner records an
  owner fix decision and the runner does the change: fixer, recheck, review, push, the
  wait for CI and Codex, and a new stop. Commits the owner pushed by hand are kept.
- Offline contract tests catch skill text that names a `sousbot` command, flag or
  `task decide` input the code refuses.

### Real-use check
Real-use check: brief 0006's run needs no hand commits on its task PRs. Every change
the owner wants on a stop task goes through an owner fix decision and the runner, and
every "ready for your review" stop of a stop-level task gives CI's result and Codex's
review state. The owner checks. Evidence: (1) each commit on each brief 0006 task PR
has the runner's title format `<task id>: <role> (fix round N)`; a commit that only
brings a PR up to date with main (out of scope) is listed with its reason and not
counted; any other hand commit fails the check; (2) the run log has a decision record
for each owner-requested fix; (3) each "ready for your review" stop comment of a
stop-level task on map issue #1 names the CI result and the review state; a part that
says `not checked` passes only when the same stop reason says why the step did not read
it (for example, the PR head differs from the runner's last push). If no stop task in
brief 0006 needs a change, the fix-path part is inconclusive, not passed.

Brief 0005 is therefore done only after brief 0006 has run, so brief 0006 may start
before this box is ticked, as briefs 0003 and 0004 did.

### Serious harm
1. A stop task is merged by the runner, or by anything other than the owner.
   (Decision 0007, go/stop levels.)
2. An owner fix round skips the 3-round fix limit, the brief's worker-run budget or the
   STOP file. (Decision 0004 and brief 0001's brakes.)
3. The runner overwrites or drops a commit the owner pushed to a task branch by hand.
   (New in this brief.)
4. A stop task waits without end (CI never finishes, Codex never reviews) instead of
   stopping with the reason. (New in this brief.)

R1 and R2 touch harms 1 and 4. R3 to R6 touch harms 2 and 3.

### Owner decisions
All answered by the owner on 2026-12-12 at this brief's interview, unless a date says
otherwise.
- Proposed-issue review at this brief's start: #99 dropped and closed (the verdict
  check guards honest mistakes, and the owner's t01 ruling rates such syntax bypasses
  P2 or lower and records them); #100 folded into this brief; #101 kept for the first
  app's first brief.
- Scope: this brief is the stop-task path (from #37) and the contract tests (from
  #100), written out in R1 to R10. The runner output and start-check fixes (from #39,
  #84, #44, #67 and #68) are brief 0006. First-app readiness comes after the 0.1.0 tag.
- The 0.1.0 tag comes after brief 0006, not after brief 0005. Reason: brief 0006's
  tasks are mostly stop-level, so they get the new stop-task path before the freeze.
  This supersedes decision 0036, which put the tag after brief 0004. The notice-marker
  collision the map lists for brief 0005 was fixed by #55 in brief 0002; map-issue edits
  for both wait for this brief's close-out (decision 0056).
- Real-use check and serious harm as above.
- An owner fix round counts toward the 3-round fix limit; past the limit it becomes a
  recorded fix-rounds brake, as a triage fix does today (owner approval of #37,
  2026-12-07). It also draws on the brief's worker-run budget, as every worker run
  does, and costs at least two runs (a fixer and a reviewer). Brief 0006's planning
  sizes its budget with that in mind. (R5)
- How an owner fix starts: `sousbot task decide` accepts a `fix` decision for a task
  that is stopped with no brake, at step `pr_open`, whose PR is still open on GitHub.
  The decision carries the owner's requested changes. Every other stopped state is
  refused with the reason, including a planner `stop` decision and any brake. (R3, R4)
- Both go and stop tasks stopped at `pr_open` qualify. After the fix round a go task
  follows go rules, so the runner may merge it; a stop task stops again. (R3)
- The owner's hand commits: before recording anything, `task decide` fetches the PR
  branch and fast-forwards the task worktree to it. If that is not a fast-forward, it
  refuses with the reason; no decision record is written and no fix round is used. (R6)
- An owner fix is for changes inside the task's approved goal and done-when, on its
  open, unmerged PR. A change outside that, or to a task already merged, follows the
  planner's change-course procedure (an owner-merged planning PR and a new task). (R7)
- Waiting on a stop task: the go-task path, stopping where a go task would merge. Open
  Codex P0/P1 findings go to the planner as a triage. If no Codex review has started 10
  minutes after the push (the same limit as go tasks), the task stops with "ready for
  your review; no Codex review started" and the CI result. A failed review, a 30-minute
  review timeout, or CI still pending 30 minutes after the push each stop with the
  reason. (R1, R2)
- Contract tests, all offline (R8 to R10): every `sousbot` command named in `skills/`
  and `commands/` parses; every input shape a skill tells the planner to pass to
  `task decide` is accepted; checklist item 7's exceptions match the interview skill's
  allowed picks; phrase tests pin checklist items 9 to 11. A named command is a code
  span or code-block line that starts with `sousbot ` or `uv run sousbot `, or the
  `sousbot` part of a `uvx --from <path> sousbot ...` command in `commands/*.md` or
  `hooks/hooks.json`, with placeholders in angle brackets replaced by a sample value;
  each is parsed, never run.
  The tests guard against honest drift between text and code, not deliberate evasion;
  a later miss is rated P2 or lower and recorded, not fixed in the task.
- Versions stay on 0.0.x patch bumps until the 0.1.0 tag.

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- t02 (the owner fix decision) is stop-level although `engine.py`, `taskcmd.py` and
  `cli.py` are not stop files: it changes which state transitions the runner allows,
  and harms 2 and 3 depend on it.
- The owner's requested changes go in a `changes` list in the decision file (each with
  `title` and `body`, optional `file` and `line`), not in `findings`, which a triage fix
  uses for indexes. The runner stores each as a finding with priority `owner` so the
  fixer prompt and the triage report show it without a new format.
- The stop message of a stop-level task at the merge step always has a `CI:` part and a
  `Codex:` part, saying `not checked` for a part the step had not read when it stopped.
- The contract tests live in a new `tests/test_contracts.py`; the checklist phrase
  tests stay in `tests/test_plugin.py`.
- t03 also corrects `skills/planner/review.md` line 27, whose code span
  `sousbot review --prepare-only` lacks the required checkpoint argument and would fail
  R8, to `sousbot review <checkpoint.md> --prepare-only`. `review.md` is a stop file, so
  t03 is stop-level.
- After R6's fast-forward, the task's diff base moves to the merge-base of
  `origin/main` and the new head, so a commit that brings the PR up to date with main
  does not make main's other changes look like the task's own (recheck, stop-file
  level, secrets scan, reviewer and fixer prompts, planned versus actual files).
- Recording an owner fix is not a checkpoint: the planner asks the owner no question,
  it writes down the change the owner asked for. Deciding that a request is outside the
  task's scope leads to a change-course approval, which is a checkpoint.

### Not in scope
- Bringing a stopped task's PR up to date with main when it conflicts (seen once,
  #62). A follow-up issue if wanted.
- Starting a fix round from a GitHub PR comment. The owner asks in the planner session
  and the planner writes the decision.
- Raising the fix-round limit or the budget for a task that has used them up; that
  stays an owner budget change.
- Brief 0006's items (runner PR output, `task_pr_state` base check, the local-main
  check, the `gh repo delete` deny rule, the fast-forward allow rules) and the 0.1.0 tag.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this. It may be as long as it needs to be.

### Required behavior

**Stop tasks wait for CI and Codex (`src/sousbot/merge.py`)**

1. `step_merge` no longer stops a stop-level task as soon as its PR is open. A stop-level
   task runs the same checks as a go task, in the same order (PR merged by someone,
   PR closed, head differs from the runner's last push, unknown push time, last recheck
   not verified, Codex review failed or timed out, CI failed, CI pending 30 minutes after
   the push, open Codex P0/P1 findings sent to the planner as a triage, still waiting).
   Where a go task would merge (CI passed, and the review clean, settled or absent), a
   stop-level task stops instead and is never merged by the runner. A stop-level task
   posts no "no Codex review" PR comment. Go-task behavior does not change.
2. **Stop message.** Every stop of a stop-level task in `step_merge` gives the PR URL,
   the words `ready for your review` (except "PR was closed without merging"), a
   `CI:` part (`passed`, `failed: <reason>`, `pending 30 minutes after the push` or
   `not checked`) and a `Codex:` part (`reviewed the latest commit`, `findings settled`,
   `no Codex review started`, the failed or timeout reason, or `not checked`). When no
   Codex review started within 10 minutes of the push and CI passed, the message
   contains `ready for your review; no Codex review started`. The stop is recorded and
   posted on the map issue as today.

**Owner fix decision on a stopped task (`engine.py`, `taskcmd.py`, `cli.py`)**

3. **Who qualifies.** `sousbot task decide <id> <decision-file>` accepts
   `{"decision": "fix", "changes": [...], "reason": "..."}` for a task whose status is
   `stopped`, whose `brake` is empty, whose `step` is `pr_open`, and whose PR (the
   task's recorded PR number) is open on GitHub. Level does not matter. Each change has
   a non-empty `title` and `body`, and may have `file` and `line`; `changes` must be a
   non-empty list. After the decision the task runs the fix step, then recheck, review,
   push, PR comments and `step_merge` (R1), as for a triage fix. A go task may then be
   merged under go rules; a stop task stops again.
4. **Refusals.** `task decide` refuses with exit 1 and a reason naming the state, and
   writes no decision file, no run-log record and no state change, when: the task is
   stopped by any brake (budget, STOP file, fix rounds, secret, invalid handoff); its
   step is not `pr_open` (including a planner `stop` decision made at another step); its
   PR is merged or closed; `changes` is missing, empty or has an item without a title or
   body; or the decision kind is not `fix`. Decisions for a task waiting for the planner
   work exactly as today.
5. **Limits.** The owner fix uses the existing fix-round code: `fix_round` goes up by
   one, and past the limit the decision is recorded and the task stops with the
   fix-rounds brake (as `engine.py` does for a triage fix today). Every worker run of the
   round counts toward the worker-run budget, and the budget and STOP-file brakes apply
   as for any worker run. The decision record and run-log `decision` record say
   `needs: owner_fix`.
6. **Hand commits kept.** Before writing anything, `task decide` fetches the task branch
   from origin and, if the remote head is not already in the task worktree's history,
   fast-forwards the worktree to it (`git merge --ff-only`). If the worktree is missing,
   has uncommitted changes, or cannot fast-forward (histories diverged), it refuses as in
   R4 and changes nothing. The fixer then builds on the remote head, and the push is a
   normal push (the existing check in `engine.py` treats a remote head already in HEAD's
   history as the runner's own). The runner never force-pushes a branch with an open PR.
   After the fast-forward, `task decide` fetches `main` and sets the task's `base_sha` to
   `git merge-base origin/main HEAD`, so the recheck, level, secrets scan and worker
   prompts diff only the task's own changes when the owner has merged main into the
   branch.
   Git behavior relied on: `git merge --ff-only` "resolve[s] the merge as a fast-forward
   when possible. When not possible, refuse[s] to merge and exit[s] with a non-zero
   status" (https://git-scm.com/docs/git-merge); `git merge-base --is-ancestor` exits 0
   when the first commit is an ancestor of the second and 1 if not, and plain
   `git merge-base` prints the best common ancestor
   (https://git-scm.com/docs/git-merge-base). The R3 to R6 tests run real `git` against a
   local bare remote, so they check this behavior offline.

**Planner (skill text)**

7. `skills/planner/SKILL.md`, in the `stopped` handling: when a task stopped at "ready
   for your review" and the owner asks for changes, the planner writes the changes into
   a decision file (`decision`, `changes` with `title` and `body`, `reason`) and runs
   `sousbot task decide <id> <decision-file>`, then returns to the wait loop. It says
   that this counts as a fix round and uses the worker-run budget, that the owner's hand
   commits are kept (a refusal names diverged histories), and that the stop message
   gives the CI result and review state. It says an owner fix is only for changes
   inside the task's goal and done-when on its open PR; anything outside that, or to a
   merged task, follows "Change course at a task boundary". The existing line "For ready
   for your review, wait for the person to merge" gains "or, if the owner asks for
   changes, record an owner fix". The file stays under 150 lines.
   `skills/planner/review.md` line 27's code span becomes
   `sousbot review <checkpoint.md> --prepare-only` (it lacks the required argument
   today, `src/sousbot/cli.py:187`, and would fail R8).

**Contract tests (offline)**

8. **Named commands parse.** A test collects every code span (single backticks) and
   every line inside a fenced code block in `skills/**/*.md` and `commands/*.md` that
   starts with `sousbot ` or `uv run sousbot `, plus the `sousbot ...` part of every
   `uvx --from <path> sousbot ...` command in `commands/*.md` and `hooks/hooks.json`. It
   replaces each `<placeholder>` and `"${...}"` value with a sample value and passes the
   arguments to the CLI's argument parser only (nothing runs). Each must parse; a
   `SystemExit(0)` from `--version` counts as parsed. The test fails naming the file and
   the command.
9. **Decision shapes accepted.** A test builds each `task decide` input shape the
   planner skill describes, against a fake run state in the matching status: accept; fix
   with finding indexes; retry with a reason; stop with a reason; an owner decision with a
   question and two options, with and without a recommended option; and the owner fix of
   R3. The validator accepts each. A test also fails if the planner skill stops naming
   any of these shapes.
10. **Rules agree.** A test checks that checklist item 7's exceptions in
    `docs/brief-review.md` (suggestion mode, the size check, a pick the owner asks for)
    each appear in `skills/interview/SKILL.md`'s allowed picks. `tests/test_plugin.py`
    pins checklist items 9 to 11 by their key phrases, as it does items 1 to 8.

### Chosen design
- **Extend `task decide` (R3)** over a new `task fix` command: one command the skills
  already name, and the existing fix-round limit code applies unchanged. Considered a new
  command (more surface for the skills and contract tests) and reopening the stop as a
  triage (the run log's stop and decision records would not match).
- **Fast-forward inside `task decide` (R6)** rather than in the runner after the
  decision: a refusal then leaves no decision record and uses no fix round. Moving the
  diff base to the merge-base with `origin/main` keeps a main update out of the task's
  diff; leaving the old base would be safe but would turn go tasks into stop tasks and
  send other tasks' code to the reviewer. Considered
  refusing whenever the PR head differs from the last push (safe, but the owner would
  have to choose between a hand fix and a runner fix).
- **The go-task wait for stop tasks (R1)** over listing Codex findings in the stop
  message: #95's P1 would have reached a fixer, and the triage code already exists.
- **Contract tests read the real skill files (R8 to R10)**, so drift fails CI.

### Constraints for the future
- The runner never merges a stop-level task.
- An owner fix round obeys the fix-round limit, the worker-run budget and the STOP file.
- The runner never replaces commits on a task branch with an open PR.
- Every `sousbot` command named in skill text parses; a skill never asks for a
  `task decide` input the validator refuses.

### Tests (red/green, offline)
- **R1, R2** (`tests/test_merge.py`, fake gh): a stop task with CI passed and a clean
  review stops with `ready for your review`, `CI: passed` and the Codex part, and no
  merge call is made; with an open Codex P1 it goes to needs_planner triage; with no
  review started after 10 minutes and CI passed it stops with `ready for your review; no
  Codex review started` and posts no PR comment; CI failed, CI pending 30 minutes and a
  review timeout each stop with their reason and both parts; a stop on head-differs has
  `not checked` parts; go-task tests are unchanged.
- **R3 to R6** (`tests/test_engine.py`, `tests/test_cli.py`, fake gh and a local bare
  remote): an owner fix on a stop task stopped at `pr_open` runs fixer, recheck, review,
  push and stops again with the PR still open; the same on a go task ends in a merge
  under go rules; each refusal in R4 exits 1 and leaves the decisions folder, run log and
  state unchanged; at fix round 3 the decision records a fix-rounds brake; a budget
  brake stops the round; with the remote one owner commit ahead, the worktree
  fast-forwards, the fixer's commit sits on top of it and the push is not forced; with
  diverged histories `decide` refuses and changes nothing; with the owner having merged
  a newer main into the branch, `base_sha` becomes that main commit and a stop file
  changed only on main does not raise the task's level or appear in its diff.
- **R7:** phrase checks on `skills/planner/SKILL.md` (the changes file, `task decide`,
  fix round and budget, hand commits kept, CI and review in the stop message, owner fix
  only inside the task's goal and done-when, otherwise change course); the file is under
  150 lines. `skills/planner/review.md` contains
  `sousbot review <checkpoint.md> --prepare-only` and no `sousbot review --prepare-only`
  span without the checkpoint argument.
- **R8 to R10** (`tests/test_contracts.py`, `tests/test_plugin.py`): each test first
  fails on a deliberately broken sample (an unknown subcommand in a sample skill text,
  an owner decision shape the validator refuses, a missing exception) and passes on the
  real files.

Manual checks (not tests):
- The real-use check above, during brief 0006's run.

### Tasks
See [0005-tasks.json](0005-tasks.json).
