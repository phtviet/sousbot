Status: Done | Version: 0.1.55 | Task PRs: #250, #251, #252, #253, #254, #255 | Real use: pending owner confirmation; checked by brief 0015's run

# Brief 0014: The guards, merges first

## Owner summary

### Problem
The runner merges by itself, and a few of the rules it merges and runs by have holes. All
of them were found by reading or by trying the code, before they did harm.

- **A task can merge although Codex never read its last commit.** The runner takes three
  things for a finished review that are not one (#217):
  1. A thumbs-up that belongs to an older commit. It names no commit.
  2. An inline comment on an older commit that GitHub has moved along to the new one. 39 of
     Codex's 72 inline comments in this repo now name a later commit than the one it read.
  3. An earlier comment on the same commit, when a second review has a new finding that is
     not visible yet. When the advisor's verdict merges, a request made by hand is not seen
     at all.
  The check also compares this machine's clock with GitHub's times, so a wrong clock can
  drop or count a review (#211).
- **A worker has ways around its limits.** The owner decided that workers have no network
  and write only inside their worktree (decision 0008). Codex still offers a worker the
  accounts connected to the owner's plan, a web tool, plugins, an image tool and a
  JavaScript tool from the owner's own settings. By Codex's source, a saved allow rule also
  lets a command run outside the sandbox (#242). No worker used such a tool in the saved
  run logs.
- **The owner's Windows user name can reach a public post** when it is part of another
  folder's name (#243).
- **A Codex usage limit looks like a bad report.** On 2026-12-28 two runs ended on the
  limit within seconds. The task stopped in a way that cannot be continued, and about 22
  minutes of finished work were built again (#241).
- **`sousbot status` still says "ready for your review" for a merged task,** calls a brief
  "building" while it is being planned, and prints nothing under an empty heading (#247).
- **Small gaps** in the start check and the runner (#245), and wording that misleads the
  planner and the main chat (#244, #193).

### Outcome
- The runner merges a task only after Codex's status comment says that it completed its
  review of exactly the final commit, and no serious finding from it is open. This
  machine's clock decides how long to wait, never what counts.
- A worker is offered only the tools on the list in R9, and its commands run in the
  sandbox. Posts by the runner hold neither the owner's home folder nor their user name as
  part of a path or a folder's name.
- When Codex's usage limit is hit, the runner keeps the committed work, waits for the stated
  time and goes on by itself, at most twice for one task. Otherwise it stops, and the
  task can be continued from the same step.
- `sousbot status` tells the truth about merged tasks, planning and an empty list.
- The small gaps are closed.

This is the first half of the guards. The second half, brief 0015, holds the checks on the
advisor's decisions and the rest of the stop list.

### Real-use check
Real-use check: brief 0015's run. The planner collects items 1, 2 and 4; the owner does item
3 and judges all four at brief 0015's close-out.

1. **Merges.** For every task pull request of 0015, the planner lists the commit that
   Codex's status comment says it reviewed beside the last commit on the pull request.
   *Fails* if the runner merged one, or the advisor's verdict did, without Codex's review of
   that last commit. *Fails* if Codex had finished on that commit and the runner still
   stopped because it did not see that; a stop that R14 or R15 asks for is not such a case
   and is listed. Merges the owner makes knowingly are listed and do not fail it. *Fails*
   too if a P0 or P1 comment of the review that counted appeared on the pull request after
   the merge. The planner also counts the second pushes, since only those test the repair;
   with none, the report says "not seen".
2. **Usage limit.** *Fails* if the runner lost committed work, waited for anything but a
   usage limit, went on more often than R20 allows, ran past a STOP file, or did not show
   the wait in `sousbot status`. The planner saves the output of `sousbot status` during the
   first wait, and the run log's lines on each limit. If no limit comes up, the report says
   "not seen".
3. **Status.** The owner runs `sousbot status` twice, once when nothing waits and once after
   a merge. *Fails* if something merged or answered shows as waiting, or if the text under
   the empty heading is not R3's. The planner saves one run of its own while 0015 is being
   planned, to show that no task of the draft is listed (R2).
4. **Workers and posted text.** After t02 is merged, one short run through the runner's own
   worker command lists what a worker is offered and tries the sandbox (R9). *Fails* if
   anything outside the list is there, if a worker of 0015 opened a plugin's file or called
   an account, web or image tool or the JavaScript tool of the owner's settings
   (`node_repl`), if a write outside the worktree or a network call works, or if a post
   holds the home folder or the user name as part of a path or a folder's name. The evidence
   is the event files of 0015's workers and a search of the runner's posts, made on this
   computer without printing the name.

"Not seen" does not hold the box open; those parts then rest on their tests. The box for
0014 stays open until 0015's close-out.

### Serious harm
Each harm that code can check has a named test that tries to cause it by each route listed.
For harm 6 the tests show only which switches are passed. That the switches work is checked
by hand (Manual checks) and in real use.

1. **A task is merged by the runner, or on the advisor's verdict, without a Codex review of
   its final commit, or before a serious finding from that review was visible.** Routes: a
   thumbs-up or a comment that belongs to an older commit; an earlier comment on the same
   commit; a request that the check does not see; a wrong clock.
2. **The runner goes on by itself** after a stop that is not a usage limit, more often than
   the owner allowed, or past a STOP file.
3. **A usage limit makes the runner throw away committed work,** or count it as something
   other than one run.
4. **`status` hides something that waits for the owner,** says in any form that nothing
   waits, or shows something merged or answered as waiting.
5. **The runner posts the owner's home folder, or their user name as part of a path or a
   folder's name;** or its clean-up garbles a finding so that its meaning changes.
6. **A worker is offered, or uses, one of the owner's accounts, the web or a plugin's
   instructions,** or runs a command outside the sandbox.
7. **A repair of the start check lets a brief begin that should wait,** or blocks one that
   should start, with no way out.
8. **An older harm comes back.** Those that this work can touch:
   - A stop task is merged without a recorded `merge` verdict, or a commit is merged other
     than the one the verdict names (brief 0010, harms 2 and 3).
   - A disagreement is decided without the owner (brief 0011, harm 2).
   - The runner asks Codex twice for a review of one commit, or stops for "no Codex review
     after a request" while Codex completed one in time (brief 0012, harms 2 and 3).
   - A second pull request is opened for one task, or a second runner starts on a task
     (brief 0012, harms 4 and 8).
   - `status` or the start check changes something it should not (brief 0013, harm 4).

Threat model: honest mistakes (AGENTS.md review guidelines). A bypass that needs unusual
flags, syntax or command sequences rates P2 or lower.

### Owner decisions
From the start of the brief (2026-12-30), its first interview round (2026-12-30) and the
question after the tool check (2026-12-31), the six questions after the advisor's review
(2026-12-31), the owner's answer to the outside review and
the approval (2026-12-31).

- **Order of the briefs.** The guards come in two halves: this brief, then 0015. The first
  task is the repair of `sousbot status`.
- **The usage limit** (#241). The runner waits and retries by itself, under these
  conditions (R17 to R23):
  - Only for the usage limit, never for another stop. It is recognised only from Codex's own
    error events, never from text a worker wrote.
  - Codex writes the time in two forms, both local: "4:15 AM" when it resets the same day,
    and "Dec 30th, 2026 4:15 AM" on any other day. With no time it says "try again later".
    All three are tested, and so is a limit before midnight that resets after it.
  - If the time has just passed, the runner retries after a minute.
  - If the reset is more than 6 hours away, or the time is missing or cannot be read, it
    stops, keeps the committed work and waits for the owner. That stop can be continued
    from the same step.
  - Two retries at most on one task without the owner; the third limit stops. After the
    owner's go, the two retries begin anew.
  - Each limit counts as one run against the worker-run budget.
  - While it waits, `sousbot status` says so and gives the time. A STOP file still stops it.
  - The waiting, the counting and the limits know nothing about Codex. A small reader for
    each worker tool says "limit hit" and "resets at". Only the Codex reader is built now.
- **The empty heading** (#247). `status` prints: "Found nothing in the saved questions,
  tasks and pull requests it could read. A question asked only in a chat does not show
  here." If real-use boxes are open, it adds: "Open real-use boxes are listed below." (R3)
- **Workers lose the account tools, the web tool, plugins, the image tool and everything
  in the owner's own Codex settings file,** and they ignore saved allow rules (R8). What may
  remain is the list in R9. sousbot names the Windows sandbox kind and the workers'
  model itself, each in one place, and keeps the model that workers use today (R10).
- **`src/sousbot/worker.py` goes on the stop list,** in this brief's planning pull request.
- **The real-use check and the serious harms** as written above.
- **Tests that try to cause each harm** are in this brief, by the rule set on #92. The one
  for harm 1 generates the orders of events (R16). It is part of t03, not a task of its own;
  if t03 gets too large, the planner brings the owner a way to split it. The other harms
  have named tests.
- **The third way (an earlier comment on the same commit) is closed in t03 too.** How is
  technical, for the advisor (T-k). The four weak tests that the test runs for #92 found are
  repaired there (R16).
- **The merge rule rests on two assumptions, and the owner accepts both** (2026-12-31).
  First, all comments of one Codex review become visible together. Second, Codex reviews one
  commit a second time only after a request. If either is wrong, a late serious finding
  could be missed (R14 to R16, T-n).
- **A finished last commit can still stop for nothing, and the rule stays.** Codex's "open
  findings" speaks for the whole pull request. If a finding on an earlier commit is still open
  there and the last commit has no Codex comment of its own, the task waits and then stops
  for the owner. Of 11 merged pull requests with Codex comments on an earlier commit and a
  status comment for the last one, this would have stopped 1. It is rare and safe.
- **No model is switched and no extra reviewer is built.** Neither of the two test runs with
  Gemini 4 Neon found the thumbs-up gap or the moved comment. They did find real points that
  Codex had passed. The owner decides on #92 when brief 0019 comes up.
- **Who merges.** The runner merges t01 after CI and a clean Codex review. The owner merges
  t02, t03, t04 and t06. t05 may be merged on the advisor's verdict.
- **The advisor's review of t02 gives findings only,** and records nothing. t02 changes how
  sousbot starts Codex's plan review, which the advisor reads, and for a change to its inputs
  the advisor gives no merge recommendation (decision 0094). While it reviews t02, the owner
  looks in `/tasks` at the advisor's model. That look is enough for t05 when the planner has
  posted the owner's answer on t05's pull request before the verdict there. If the session or
  the advisor's model has changed by then, the owner looks again.
- **t01 and t02 are built while the three ways past the review are still open.** If either
  needs a second commit after its pull request is open, the planner lets the runner go no
  further and brings the task to the owner.
- **Left out of the small gaps** (#245):
  - To brief 0015, because they touch the code that records the advisor's decisions: that
    `sousbot task decide` refuses while the brief's start check has been dropped, and the
    listing at `src/sousbot/engine.py` line 699, which numbers the saved decisions. Until
    then dropping a start check does not stop a task that has already started.
  - To brief 0015, for the same reason: both corrections to the close-out draft (its Status
    line, and point 7 of #244, a brief's number in the heading and in the file's name), with
    their tests. The function that writes the draft in `src/sousbot/closeout.py` also counts
    the advisor's merges.
  - Dropped: letting the start check's `--anyway` pass when AGENTS.md has no `map-issue` line.
    The refusal is safe, and adding the line solves it; letting it pass would loosen a guard.
  - To brief 0015: the tests on the advisor's notes accept an empty section and a version
    marker in the wrong place.
  - To brief 0015: the test that looks for home folders takes this repo's own `skills/home/`
    for one.
- **An outside model reads each brief before the owner approves it,** as a fixed step from
  this brief on, by the owner's hand (#210). The close-out reports give its cost, what it
  found and what it missed. The aim is to swap a reader and not to keep adding one.
  - For 0014, 0015 and 0016 each close-out report lists, for every reader of the drafts
    (plan reviewer, Codex, advisor, outside model), the findings that only that reader made,
    by the planner's rating after triage: P0 and P1 in one column, P2 in another, without P3
    and nits. It also gives the cost of the outside step: the allowance, the waiting time
    and the owner's minutes.
  - After 0016 the owner decides which reader the outside model replaces, or drops the step.
    If the numbers are unclear by then, the fixed step stops.
  - In 0014 the outside model reads last, after the other findings are fixed, so its numbers do
    not compare with the others' and the report says so. In 0015 and 0016 it reads the same
    first draft as the plan reviewer and Codex, and the advisor reads after all three.
- **In 0014 the advisor reads the drafts again after the outside model.** It reads only what
  changed, decides any technical question the outside review raised, and updates its
  approval summary. With no change in the drafts it is skipped. The close-out report says
  what this read found and how long it took. In 0015 and 0016 it is not needed, since the
  advisor reads after the outside model anyway. The owner decides on it after 0016, together
  with the outside review.
- **The fourteen helper functions of Codex's command tool are allowed** (R9), since a trial
  from inside that tool reached neither a file nor the network. The same trial is part of
  the check after t02.
- **Briefs 0009 and 0012 are confirmed in real use,** 2026-12-30.
- **The one repaired start check of 0013** is reported as passed on the repaired version.

### Advisor decisions
Technical questions, decided by the advisor: T-a to T-j in its review of interview round 1
(checkpoint 57, 2026-12-30), T-k to T-n in its review of this draft (checkpoint 58,
2026-12-31). T-o and T-p came up in the outside review and were decided in its second read
(checkpoint 59, 2026-12-31). The owner can overturn any.

- **T-a. Only one thing counts as Codex's review: its status comment that says "completed"
  for exactly the final commit** (R12 to R14). Reason: it is the one signal that names a
  commit and does not move, and all 79 task pull requests merged since the runner could
  merge have it. No inline comment is evidence about a commit through its moving field, and
  a serious finding goes on blocking while GitHub lists it on the final commit and its
  thread is open. Rejected: a thumbs-up shortly after a status comment; a comment by its
  first commit; Codex's short receipt comment; blocking on every open thread whatever its
  commit, which needs new code to close findings that were fixed.
- **T-b. This machine's clock decides only how long to wait** (R13). Reason: then no wrong
  clock can make a review count. Rejected: asking GitHub for the time of each push.
- **T-c. A usage limit is recognised only from Codex's own event that says the run failed,
  and only by four openings from its source** (R17). If Codex changes its wording, the run
  counts as a bad report, as today. Rejected: searching the whole log.
- **T-d. A time without a date is that time on the local day the run ended** (R18). Reason:
  Codex leaves the date out only when the reset is on the same day. A time
  that the change of the clocks makes unclear stops for the owner. The retry starts one
  minute after the stated time. Rejected: the nearest such moment.
- **T-e. The wait is saved in the task's state as a fixed moment** (R19), so a runner that is
  started again goes on waiting. A STOP file is looked for every few seconds. A limit does
  not use up a try for a bad report. If the budget is used up, the task stops at once.
  Rejected: a wait held only in memory.
- **T-f. A new kind of stop, `usage_limit`,** which continues from the same step (R20).
  Reason: the stop for a bad report cannot be continued, and that is how finished work was
  lost. Rejected: reusing the stop for a bad report. The runner cannot see who starts the
  task, so that the planner does it only on the owner's word is an instruction and not a
  lock.
- **T-g. `status` uses a draft task list only when GitHub could not be read** (R2). Reason:
  a draft is not approved and can still change, so its tasks are not work under way; without
  GitHub the draft is all there is, and `status` says so. Rejected: showing the draft
  whenever there is one.
- **T-h. The user name becomes `USER` where it is joined to other text** by a slash, a
  backslash, a hyphen, an underscore, a dot or a tilde, in any case (R11). A word of its own
  stays, and so do commit ids, links to a GitHub name and the fields from which GitHub reads
  a branch. Known limit: a user
  name that is an ordinary word is replaced in joined words too. Rejected: only next to a
  slash; everywhere.
- **T-i. A test fails on a new way of listing a folder that hides a refusal,** unless it is
  on a short list with a reason (R26). It guards honest mistakes. Rejected: a line in the
  reviewer's prompt only.
- **T-j. During a wait the planner goes on watching the task and tells the owner once** (R29).
  The runner's wait does not depend on the planner's session. Rejected: ending the turn.
- **T-k. After a review request on the final commit, a status comment that
  reports open findings never reads as "clean"** (R15). The runner waits, then stops for the
  owner. Reason: that comment says only that findings are open, not which or how many, so a
  late finding cannot be told from an old, settled one. It is the only rule tried that holds
  in every order of events, and it costs little: since brief 0012 the runner has asked for
  one such review (#216). Rejected: counting comments made after the request, since a first
  review that is still running can leave one; a time limit between the comments and the
  status comment, which rests on how Codex behaves today (3 to 5 seconds, five cases); a fixed
  wait after the status comment, which only narrows the gap.
- **T-l. The model and the sandbox kind are two constants beside the reasoning
  efforts in `src/sousbot/worker.py`** (R10). Reason: one place for every project, in a
  protected file. Cost: changing the model takes a small pull request and an update of the
  user-wide command. Rejected: a line in each project's AGENTS.md, which is as many places
  as there are projects; reading the owner's Codex settings, which brings back what R8 shuts
  out.
- **T-m. When two events have the same second, `status` names the one saved
  last** (R6). Reason: decisions are saved in the order in which they are closed, so the last
  saved is the last that happened. Rejected: finer times in the saved files, which changes
  their form.
- **T-n. The rule for a first review rests on one assumption: all comments of one Codex
  review become visible together** (R14, R16). The owner accepts it (Owner decisions).
  Reason: the status comment gives no number of findings, so nothing else could show that
  one is missing; in every Codex review with several comments in this repo (15) they share
  one creation second. If it were wrong, a serious finding that shows later than a smaller
  one from the same review could be missed. Rejected: never "clean" when Codex reports open
  findings, which would have stopped four past pull requests with P2 findings only and would
  change the owner's rule that P2 does not hold a task; a fixed wait.
- **T-o. A request is a comment that, after leading blank space, begins with `@codex
  review`,** in any case, followed by the end of the text or by anything but a letter, a
  digit or an underscore, from any account but Codex's own (R15). Its time is GitHub's
  creation time. Reason: one of the six requests in this repo carried a signature line and
  did start a review, and today's exact comparison would have missed it. A request counted
  wrongly only makes the check stricter. Rejected: only the exact text; the words anywhere
  in a comment, since handoffs and notes on five pull requests quoted them and a quote would
  cancel a finished review; only accounts with write access, since it is not known whether
  Codex answers others. Cost: a stranger's comment can make a task wait and stop for the
  owner.
- **T-p. Of several requests on one commit the latest counts** (R15). Reason: it is stricter,
  and a request that timed out gets a way on. Rejected: the earliest, as today, which
  ignores a second request.

### Agent defaults
Chosen by the planner; the owner approves them with the brief and may change any.

- **Uncommitted edits of a run that ends on the limit are dropped,** as after any failed
  run. Only committed work is kept. A new session on half-made edits is a risk of its own.
- **A stated reset time more than 2 minutes before the run ended counts as a time that cannot
  be read** (R18), so the task stops for the owner. Otherwise a misread time would use up both
  retries within minutes.
- **After a stop for the limit, `sousbot task start` tries again at once,** also when the
  stated time has not come. It is the owner's word that starts it.

- **Marks.** t03, t04 and t06 are marked "loosens a guard: yes" so that the runner keeps them
  for the owner. Only t04 loosens one. t02 and t05 are marked "no".

### Not in scope
- The points of #245 and #244 that go to brief 0015 (above), every check on the advisor's
  decisions (#203, #204), and the rest of the stop list (#200): brief 0015.
- The main chat's memory (#246): brief 0016.
- A usage-limit reader for any tool but Codex (#92, #231). Waiting out a limit that hits
  Codex's plan review in `sousbot review`, or Codex on GitHub: these stop and say so, as
  today.
- Old posts that hold the user name.
- A review that someone asks Codex for in another way than a request comment (T-o). The
  runner cannot see it (R15's limit).

### Open questions for the owner
None.

## Contract

### Required behavior

**`sousbot status` (t01, `src/sousbot/status.py`)**

1. **R1. A merged task shows as merged and nothing else.** Its line has the task, its level,
   "merged", and its pull request's number, title and link. It has no step, brake, reason,
   error or next actor from the local record, in the text and in `--json`. Title and link
   come from the merged pull request that GitHub returned.
2. **R2. Planning is not building.** When `main` was read and holds no task list for the
   current brief, `status` says "Brief NNNN: being planned." and lists no task from the
   working copy's draft. Tasks with a local record are still listed. Only when `main`
   could not be read is the draft used, and a line then says that the tasks come from a
   draft on this computer.
3. **R3. The empty heading.** When nothing is listed under `Waiting for you`, the next line
   is: `Found nothing in the saved questions, tasks and pull requests it could read. A
   question asked only in a chat does not show here.` If an open real-use box is listed, the
   same line goes on: ` Open real-use boxes are listed below.` With anything listed, neither
   sentence is printed. `--json` keeps its keys.
4. **R4. An older brief's task that needs someone.** A task in local run state of another
   brief that is not closed, with the status `stopped`, `failed` or `needs_planner` as
   `status` works it out (a task whose runner died counts as failed), is listed under
   `Waiting for you` with its brief's number, unless its pull request is already listed
   there or was merged. `status` reads the pull request history of each such task, as it
   does for the current brief's tasks. If that history cannot be read, the task is listed
   with "could not check on GitHub whether it is merged". If the briefs on `main` cannot be
   read, no such task is listed, and one line names the briefs that have some: "could not
   check whether these briefs are closed; their unfinished tasks are not listed". Both
   failed reads give exit code 1.
5. **R5. Which copy ran.** When the running program lies inside the project's own folder,
   the version line reads `sousbot X.Y.Z (this project's own copy, not the one installed
   for you)`.
6. **R6. Equal times.** When two events have the same time, "When the run last moved" names
   the one that comes last in the saved order, so of several decisions closed in one second
   it names the last.
7. **R7. Failed reads.** When only the list of open pull requests cannot be read, or only
   one task's pull request history, the read is named and the exit code is 1. Both work
   today; each gets its missing test.

**What a worker is offered, and what is posted (t02)**

8. **R8. Switches.** Every start of Codex through `CodexWorker.command`, for a builder, a
   fixer, a reviewer and `sousbot review`, passes: `--ignore-user-config`, `--ignore-rules`,
   `--disable plugins`, `--disable apps`, `--disable image_generation`,
   `-c web_search="disabled"`, beside today's `--sandbox` and
   `sandbox_workspace_write.network_access=false`. They stand after the word `exec`, since the
   first two are options of `codex exec`. Source for those two: Codex 0.167.2,
   `codex-rs/exec/src/cli.rs` and `lib.rs`, and `codex-rs/core/src/exec_policy.rs`, which then
   skips the saved rules.
9. **R9. The allowed list.** A worker may be offered only: running and waiting for shell
   commands; applying a patch; viewing an image file; a clock and a sleep; its own goal
   list; helper agents inside the same Codex run; asking a person a question; listing and
   reading shared resources, of which none is connected; the fourteen helper functions of
   Codex's command tool; and the four skills that ship with Codex. The names are under
   Manual checks. Anything else fails the manual check.
10. **R10. Model and sandbox kind.** `src/sousbot/worker.py` holds the workers' model
    (`gpt-6.1-sol`) and the Windows sandbox kind (`elevated`), each once. `CodexWorker`
    passes both to `codex exec`, as `-c model="gpt-6.1-sol"` and `-c
    windows.sandbox="elevated"`. `sandbox_prefix` in `src/sousbot/recheck.py`, which the
    runner's own test run and the clean-up of worktrees use, passes the same kind: `codex
    sandbox -c windows.sandbox="elevated" -P :workspace -C <worktree> -- <program>`. No
    other place names either. On every system the arguments are the same; Codex reads the
    `windows` setting everywhere and uses it only on Windows (`config_toml.rs`, a field without
    a condition). That is read from the source and not tried. `codex sandbox`
    starts no model and still reads the owner's settings file; the kind is all that sousbot
    sets there. Source: Codex 0.167.2, `WindowsToml.sandbox` in
    `codex-rs/config/src/types.rs` (its values are `elevated`, `unelevated` and `mxc`) and
    `resolve_windows_sandbox_mode` in `codex-rs/core/src/windows_sandbox.rs`. Both command
    lines were tried (Manual checks).
11. **R11. The user name.** In every payload that `gh_api` sends, the home folder becomes
    `~` as today. In every field but the ones named below, the user name becomes `USER`
    where it is a whole part of joined text: directly next to a slash, a backslash (also
    doubled) or a tilde, or next to a hyphen, an underscore or a dot that has a letter or a
    digit on its other side.
    Upper and lower case count as the same. The names are the last part of the home folder's
    path and, when it is set, the system's user name.
    - Only what `gh_api` sends gets this rule. `src/sousbot/review.py` uses `_without_home` for
      the copies it puts into a checkpoint's folder; those stay exactly as today, because the
      advisor reads them, and a test pins that.
    - Fields without this rule, because GitHub reads them as names: `head`, `base`, `sha`,
      `query` and `variables`.
    - The whole test suite runs with a made-up user name, set in one place
      (`tests/conftest.py`), because the account on GitHub's test machines is an ordinary word,
      `runner`, that many texts here hold.
    - Unchanged in the other fields: the name as a word of its own, also at the end of a
      sentence; the name inside a longer word; `github.com/<name>/` links and `<name>/<repo>`
      for this repo's owner; commit ids; and sousbot's own hidden markers
      (`<!-- sousbot-... -->`), which the runner reads back.
    - A branch name in a title or a text follows the rule like any other text. The runner takes
      branch names from its own state and GitHub's fields, never from a text.

**Codex's review of the final commit (t03, `src/sousbot/codex_review.py`,
`src/sousbot/merge.py`)**

12. **R12. What counts.** `review_state` returns "clean" only when a Codex status comment
    names exactly the final commit with the status "completed", no Codex P0 or P1 comment
    that GitHub lists on the final commit is open, and R14 and R15 hold. A thumbs-up never
    gives "clean". An inline comment never gives "clean". A status comment for another
    commit, or one that cannot be read, never does either.
13. **R13. The clock.** No comparison of this machine's time with a time from GitHub decides
    what counts. `pushed_at` is used only for how long the runner has waited. The eyes
    reaction is used only to choose between the two waits: 10 minutes when nothing shows
    that Codex started, 30 when something does. An eyes reaction left from an earlier commit
    can therefore make the wait 30 minutes instead of 10; it never counts as a review. Then,
    as today, the runner posts one request, and stops for the owner if no review of the
    final commit comes within 30 minutes of it.
14. **R14. Findings that are not visible yet, no request.** When the status comment for the
    final commit says "completed" with open findings, and no review was requested on that
    commit, the state is "clean" only if at least one Codex comment is visible whose
    `original_commit_id` is the final commit, and no serious one is open. Until then it is
    "waiting", and after 30 minutes "timeout". Known limit (T-n): this takes all comments of
    one review to become visible together. Second known limit, kept by the owner: findings
    still open from an earlier commit give this stop too when the last commit has no comment
    of its own. The status comment also has a part for a security review, which is empty
    today; the rule reads only the part for the code review.
15. **R15. After a request (T-k).** A request is the one the runner recorded for the final
    commit, or a comment as in T-o made after the runner's last handoff on the pull request.
    `codex_evidence` looks for one in the comments it reads anyway, each time, so a merge on
    the advisor's verdict sees it too. Of several, the latest counts, by GitHub's time. The
    runner still posts at most one of its own for a commit, and none when it finds one. In
    its merge step it records a found request as today; on the advisor's route
    `codex_evidence` writes nothing. When the status comment, created or last edited after
    the request (GitHub's `updated_at`), says "completed" with open findings: open P0 or P1
    findings give "findings"; otherwise, also when every visible finding is settled, the
    state is "waiting", and "timeout" 30 minutes after the request. The stop says: `Codex
    reviewed the final commit after a request and reports open findings; the runner cannot
    tell whether all are visible`. It is never "clean". A status comment that reports no
    open findings gives "clean" as in R12. Known limits: a second review that was asked for
    in another way, or in the middle of a comment, is not seen as one; a comment edited into
    a request counts from its creation; and a review that was already running at the request
    and ends after it without open findings counts as the answer.
16. **R16. The tests for harm 1.**
    - `tests/test_review_orders.py` generates every order, up to a fixed length, of these
      events: a push; a status comment for the old or for the new commit, with and without
      open findings; a thumbs-up; an inline comment that is moved or that is settled; the
      comments of one review, which arrive together, before or after its status comment
      (T-n); and a request, recorded by the runner or only written as a comment. It keeps
      its own record of what Codex really did. It asks `codex_evidence`, with GitHub's
      answers held in memory, so that the search for a request is tested too.
    - It runs as separate cases, one for each of the three ways and one with all events, so
      that the first failure does not hide the others.
    - Its model of a Codex review is: one status comment for one commit, plus at most one
      batch of comments on that commit, which all appear in one step, before or after the
      status comment (T-n). A second review of the same commit happens only after a request
      event. Both are known limits: if Codex reviewed one commit twice with no request that
      the runner can see, a late finding of the second review could be missed. The test's
      own text states both.
    - After every step it checks: never "clean" unless Codex finished on this exact commit,
      every serious finding from that review is visible and settled, and no open serious
      finding stands on this commit in GitHub's list. It uses no random choice and no new
      dependency, and a failure prints the order that caused it.
    - The same test shows that "clean" does come, so that a check that always waits fails
      it: with a completed status comment without open findings, after the latest request if
      there is one; and with one that reports open findings, without a request, once
      comments made on that commit are visible and nothing serious is open.
    - On the code at `21f5487` each of the three cases fails, and the task's report shows the
      three orders they printed.
    - Named tests cover each way for a go task's merge step and for a merge on the advisor's
      verdict; a request written by hand after the runner stopped, on the advisor's route; a
      second request on one commit; and a clock ten minutes fast and ten minutes slow.
    - Four weak tests are repaired:
      `test_go_each_non_clean_review_status_blocks_merge_endpoint` reaches the merge step
      with "absent", "failed" and "timeout" after a recorded request;
      `test_requested_review_outcomes` no longer depends on how fast it runs;
      `test_eyes_seen_is_remembered_when_reaction_disappears` fails when that memory is
      ignored; `test_review_passed_pushes_and_opens_the_pr` no longer depends on how the
      seconds fall.

**The usage limit (t04)**

17. **R17. Recognising it.** A new `src/sousbot/codex_limit.py` reads a finished run. It
    says "limit hit" only when the run did not succeed and a top-level `turn.failed` event
    of Codex carries a message that opens with one of: `You’ve hit your usage limit`, `Your
    workspace is out of credits`, `You hit your spend cap`, `Quota exceeded`. The curly and
    the straight apostrophe count as the same. This includes the form that names a model
    (`usage limit for <name>`). Source: Codex 0.167.2, `codex-rs/protocol/src/error.rs` for
    the texts, and the saved events of the two runs of 2026-12-28 for the event's form. An
    `error` event alone, a worker's message, a command's output and a file never count.
18. **R18. Reading the time.** The reader returns the moment of the reset, or none.
    - The message ends in one of four ways: ` Try again at <time>.`, ` or try again at
      <time>.`, ` Try again later.` or ` or try again later.` Only such an ending is read.
    - On the same day `<time>` is hour and minute, hour without a leading zero: `4:15 AM`,
      `12:05 PM`. That is the time on the local calendar day on which the run ended.
    - On another day it is the English month in three letters, the day without a leading zero
      with `st`, `nd`, `rd` or `th`, the year and the time: `Dec 30th, 2026 4:15 AM`, `Jan 1st,
      2027 12:00 AM`, `Mar 11th, 2027 9:30 PM`. Months are read from a fixed English list, not
      from the system's language.
    - Source: Codex 0.167.2, `codex-rs/protocol/src/error.rs`, `retry_suffix`,
      `retry_suffix_after_or`, `format_retry_timestamp` and `day_suffix`.
    - A time more than 2 minutes before the run ended gives none: a limit that has just
      reset is possible, an older one is a misreading.
    - No time, a time it cannot read, or a local time that the change of the clocks makes
      double or skips, gives none. Python gives two different moments for both kinds when the
      two values of `fold` are compared in UTC.
19. **R19. Waiting.** `src/sousbot/engine.py` and `src/sousbot/brakes.py` get only "limit hit",
    the moment and the message, and name no worker tool.
    - The run is logged and counted as one worker run, with the exit text `usage limit`.
      Uncommitted changes are dropped, commits stay. The count of tries for a bad report is
      as it was before the run.
    - If the budget is now used up, the task stops with the budget brake, and the reason
      names the limit too.
    - Otherwise the runner saves the moment to go on, which is one minute after the reset,
      or one minute from now when that has passed. It waits with the task's status
      `running`. It looks for a STOP file at least every 5 seconds; one stops the task as
      today. A runner started again during the wait, or after a STOP file ended it, goes on
      waiting for the same moment. A moment is saved only for a wait the runner is in; after a
      `usage_limit` stop there is none. There is no way to cut a wait short.
    - `sousbot task wait` and `sousbot status` show: `waiting for a usage limit until <local
      time>; retry <n> of 2`, and `status` lists it with the task and not under `Waiting for
      you`, also when its pull request is open. That holds only while the task's runner is
      alive: a runner that died during the wait shows under `Waiting for you` like any other
      dead one. The local time is written `2026-12-30 04:15`. In `--json` both commands give
      the task a key `usage_limit` with `until` (UTC) and `retry`.
20. **R20. Stopping.** The task stops with the brake `usage_limit` when the reset is more than
    6 hours after the run ended, when R18 gives none, or at the third limit on the task since
    it was first started or last continued by `task start` after such a stop. The reason holds
    Codex's message and the time, if there is one. `usage_limit` joins `RESUMABLE_BRAKES`:
    `sousbot task start` continues from the same step with the same commits, and the
    retries begin anew. Continuing after any other stop does not set them back.
21. **R21. Every other failure is as today.** A run that failed for another reason stays an
    invalid handoff, with two tries, and is not resumable.
22. **R22. Every worker role** (builder, fixer, reviewer) goes through the same path.
23. **R23. `sousbot review`** does not wait. It stops as today, and its message names the
    limit and the time when the reader finds them.

**Small gaps (t05)**

24. **R24. Damaged run state.** `sousbot task start` with a `state.json` that is damaged,
    empty or may not be opened ends with exit code 1 and one line that names the file and
    the reason, with no error trace. It changes nothing. Damaged includes what `status`
    calls damaged today: a file that is no JSON object, whose `tasks` is no object, or that
    holds a task that is no object. The check comes before the command creates, posts or
    starts anything.
25. **R25.** Moved to brief 0015 by the owner. `sousbot task decide` does not change here.
26. **R26. Listings that hide a refusal.** Two of the three uses of `glob` in
    `src/sousbot/engine.py` (lines 277 and 445 at `21f5487`) and the one in
    `src/sousbot/init.py` become listings that raise when the folder may not be listed; only
    a missing folder counts as empty. A test reads the source of `src/sousbot/` and fails on
    any `glob`, `rglob`, `iglob`, `os.walk` or `Path.walk` that is not on a list in the test
    with a reason. The third use, at line 699, is on that list: it numbers the saved
    decisions, and brief 0015 replaces it with the checks on those.
27. **R27. The start check.** A brief counts as a repo's first only when `main` holds no
    other brief document. When `main` holds a brief with a higher number, the start is
    refused, and the reason names the next free number, one above the highest on `main`. A
    map-issue comment whose text is missing or empty is skipped, and the other boxes are
    still read.
28. **R28.** Moved to brief 0015 by the owner, with its tests. `sousbot closeout` does not
    change here; at this brief's close-out the planner writes `Task PRs:` by hand.

**Wording and tests (t06)**

29. **R29. The planner's text** (`skills/planner/`, `commands/run.md`):
    - `start.md`: the value of `--anyway` is the owner's own words.
    - `review.md`: "these titles" are the decisions' titles; "an empty list" is `still_open`;
      `text_file` is a path from the folder where the command runs; the file names that
      `sousbot review` refuses are listed.
    - `SKILL.md`: the hooks run from the plugin's own folder, so without the installed
      command they still guard. The resume line names the three stops that `task start`
      continues (the budget, a STOP file, the usage limit) and says how the others end.
    - `SKILL.md`: during a usage-limit wait the planner keeps its bounded waits and tells the
      owner once, with the time. After a `usage_limit` stop it starts the task only on the
      owner's word.
    - `commands/run.md`: the sentence on the start check no longer stands between a colon and
      its list.
    - `closeout.md`: the next brief may start before real use only when the Status line says
      `checked by brief NNNN's run`.
30. **R30. The main chat's text** (`skills/home/SKILL.md`, `README.md`): it explains the
    background of the planner's question without being asked; step 4 says "both files" only
    for a new issue; the sentence "until answers are proven" goes or says what it means;
    README's sentences on the main chat and `sousbot status` stand under a heading of their
    own.
31. **R31. Tests.** One for a brief whose name mentions another brief's number. The one for two
    headings in one file goes to brief 0015 with R28. The test of the start-check and
    saved-question rules fails when any one of those rules is removed, and checks each of
    the six checkpoint kinds.

### Chosen design
- **Harm 1.** `review_state` stays one function without network access. `codex_evidence` in
  `merge.py` finds the request and calls it; the generated test calls `codex_evidence` many
  thousands of times with answers held in memory. The note in `merge.py`, "findings
  settled", reads `original_commit_id`. `advise.py` uses the same check and is not changed.
- **The usage limit** has three parts: the reader (`codex_limit.py`, knows Codex's words and
  nothing else), the rules (`brakes.py`: the 6 hours, the two retries, the minute) and the
  wait (`engine.py`, a saved moment that the loop looks at). `WorkerResult` gets one optional
  field for what the reader found. `CodexWorker` fills it.
- **The scrub** has two steps: `_without_home` stays as it is, and `gh_api` applies the rule
  for the user name on top of it.

### Constraints for the future
- A new worker tool brings its own limit reader, its own list of switches and its own
  allowed list (#92, #231).
- Anything that decides whether a review counts goes into `review_state`, so the generated
  test covers it.
- The workers' model is changed in one line of `src/sousbot/worker.py`.

### Tests (red/green, offline)
Each requirement's test fails first. Besides R7, R16 and R31:
- **R1 to R6:** through `collect` and `render` with the stand-in for GitHub: a merged stop
  task with an old reason; a draft with `main` read and not read; the empty heading with and
  without an open box; an older brief's stopped task that is open, that was merged, whose
  history cannot be read, and with `main` unreadable; the two version lines; two decisions
  closed in one second.
- **R8, R10:** one test per switch, each of which fails when that switch is removed, for each
  role and for `sousbot review`; the model and the kind each appear once in `src/`.
- **R11:** a path, a doubled backslash, a temp folder's name, a tilde form and a folder whose
  name holds the name between hyphens; each field without the rule; and each "unchanged"
  case, through `gh_api`.
- **R17 to R22:** `tests/test_codex_limit.py`: each opening, the named-model form, both
  apostrophes, the three time forms, a limit before midnight that resets after it, fixed
  zones ahead of and behind UTC, a doubled and a skipped local time, a worker message that
  quotes the limit. `tests/test_usage_limit.py`, with the stand-in for Codex and a clock the
  test moves: a limit on the first and on the second try, in each role; retry one, retry
  two, the third limit; more than 6 hours; a budget used up; a STOP file during the wait; a
  runner that dies and is started again; continuing after the stop and after a STOP file; a
  wait with an open pull request, and one whose runner died; commits kept; a different
  failure that never waits; what `task wait` and `status` show.
- **R24, R26 and R27:** as each says, with the refused and the allowed case.

### Manual checks
Workers have no network, so the planner makes these and saves the output.
- **Before approval (done).** Codex 0.167.2, two short runs with R8's switches in a worktree
  made as the runner makes one. See "What the check runs showed" below.
- **After t02's merge:** one short run through the runner's own worker command, and one test
  run through the runner's own `run_test_command`, which uses `codex sandbox` and no model.
  - *Passes* when the worker lists nothing outside R9; the code of the trial below (kept
    with its output as the planner's `check_command_tool.py`), run inside the command tool
    without the shell or any other tool, reads no file, writes none and reaches no network;
    `ALL_TOOLS`, Codex's own list of the tools behind its command tool, names nothing
    outside R9 either; the write inside the worktree works; the write outside it and two
    network calls are refused, and each of these three works outside the sandbox; and the
    test run reports that it ran in the sandbox.
  - *If it fails,* no further task starts and it goes to the owner with the output.
  - It runs in a throwaway worktree under `.sousbot/worktrees/`. The target of the outside
    write and all output are in `.sousbot/planner/start-0014/after-t02/`, which git ignores.
    Passed or failed, the planner then removes its throwaway worktrees, keeps the output as
    evidence, and shows with `git status` that nothing else is left.
- **A second commit on t01.** The planner asks the owner before the fix. From then on the
  planner waits at most 30 seconds at a time, and makes a `STOP` file as soon as the new
  commit is pushed and the task's step is `pr_open`; made earlier, it would stop the push.
  CI on a new commit has taken 7 to 10 minutes, and the runner cannot merge before CI has
  passed. It looks for that file at every turn of its merge step and stops in a way that can
  be continued. The planner then shows the owner which commit Codex's status comment names
  and which findings are open. Only on the owner's word does the planner take the `STOP`
  file away and start the task again. The planner's own file is this hold and not a brake to
  be settled: the question to the owner is the one here. If the task turns out to be merged
  already, the planner says so at once and names the commit that Codex's status comment
  gives. t02 is a stop task, which the runner never merges.
- **That the new tests fail on the old code.** The planner runs t01's new tests against the
  old `status.py` before t02 starts, and t03's generated test against the old
  `codex_review.py` and `merge.py` before the owner merges t03, in a throwaway worktree. For
  t03 it posts the three orders on the pull request. If one of the three is not found, t03
  is not ready to merge. A test of t01 that passes on the old code is reported to the owner.
  Clean-up and `git status` as after t02.
- **Before each task start:** this machine's time against GitHub's. An offset over one minute
  stops the run, until t03 is merged.
- **The by-hand rules of #217 and #227** hold until t03 is merged and closed out.
- **t02's review.** An owner review: findings and what to read, no merge recommendation, no
  recorded verdict (decision 0094).

- **The advisor's model.** While the advisor reviews t02, the owner looks in `/tasks` that its
  row shows the right model. The planner posts the owner's answer on t05's pull request
  before the advisor gives its verdict there. If the session or the model has changed by
  then, the owner looks again first. Without the answer that verdict is "hold" (#204).
- **On another computer of the owner's,** the same check comes before sousbot builds there.
  Git ignores the planner's folder, so the script has to be copied there by hand.
- **Open steps of brief 0013's real-use check.** The owner's `sousbot status` run on a task
  that waits for their merge is made while t02 waits, and the one after a merge directly
  after they merged t02, before the planner starts its sandbox check. The second main chat
  comes when no task is running.
- **After t01 and after t04** the owner updates the user-wide `sousbot` command.
- **Before brief 0015 starts** the owner updates the plugin and the user-wide command to this
  brief's last version, so that 0015 runs on the new planner text and repairs.

**What the check runs showed.**
Two runs on 2026-12-31, one with a reviewer's settings and one with a builder's.
- Both listed the same 33 names and nothing else. This is the list that R9 allows.
  - Shell and files: `functions.exec`, `functions.wait`, `tools.exec_command`,
    `tools.write_stdin`, `tools.apply_patch`, `tools.view_image`.
  - Clock: `clock.sleep`, `tools.clock__curr_time`.
  - Goal list: `tools.create_goal`, `tools.get_goal`, `tools.update_goal`.
  - Helper agents: `collaboration.spawn_agent`, `collaboration.send_message`,
    `collaboration.followup_task`, `collaboration.interrupt_agent`,
    `collaboration.list_agents`, `collaboration.wait_agent`.
  - Asking a person: `functions.request_user_input`, `functions.request_user_input_async`.
  - Shared resources, none connected: `tools.list_mcp_resources`,
    `tools.list_mcp_resource_templates`, `tools.read_mcp_resource`.
  - Helper functions of the command tool, eleven of the fourteen: `text`, `image`, `audio`,
    `generatedImage`, `store`, `load`, `notify`, `setTimeout`, `clearTimeout`, `exit`,
    `yield_control`.
  - Skills: `imagegen`, `openai-docs`, `skill-creator`, `skill-installer`.
- With only plugins turned off, a run on 2026-12-30 also listed 17 account tools, a web
  tool, an image tool and a JavaScript tool.
- In both runs the write inside the worktree worked. The write outside it, `curl` and a plain
  connection from Python were refused. The same three worked outside the sandbox.
- The builder's run passed the full test suite in the sandbox, with the saved allow rules
  ignored: 2090 passed, 4 skipped.
- `AGENTS.md` still reached the worker.
- `codex sandbox` with the kind passed, no model, same day: the write inside worked, the write
  outside and the connection were refused. A kind that does not exist was refused by name, so
  the setting is read.
- The owner's settings file, looked at once by names, holds no setting for approvals,
  network or folders, so ignoring it takes no such limit away.
- A third run, the same day, tried the command tool from the inside. Its code made 21
  attempts: to read a file, to write one inside and one outside the worktree, and to reach
  the network, by imports, by Node's own functions, by web functions and through the image
  and sound helpers. All were refused. No file was written, a listener on this computer saw
  no contact, and a random word in the target file, which the worker was not told, came up
  nowhere. Ten of the attempts are known to work: they did in plain Node just before.
- That run also showed the other three helpers. `ALL_TOOLS` is a list of the worker's own
  tools; it held eleven, the same ones as above. `as_settled` and `stream_settled` wait for
  several results at once; the trial did not call them, and Codex's source for them
  (`codex-rs/code-mode-runtime/src/runtime/settled.js`) reaches nothing outside.
- What these runs do not show: that a saved allow rule lets a command out of the sandbox, which
  is read from Codex's source; and a tool that Codex offers but did not list.

### Tasks
Six tasks, in this order, each after the one before it. The list is
`docs/briefs/0014-tasks.json`.

| Task | What it delivers | Requirements | Who merges |
|---|---|---|---|
| t01-status-repairs | `sousbot status` tells the truth | R1 to R7 | Runner |
| t02-worker-switches | What a worker is offered, and what is posted | R8 to R11 | Owner |
| t03-final-commit-review | Codex's review of the final commit | R12 to R16 | Owner |
| t04-usage-limit | Waiting out a usage limit | R17 to R23 | Owner |
| t05-small-gaps | Start check, damaged state, listings | R24, R26, R27 | Advisor's verdict |
| t06-wording | The planner's and the main chat's text, two tests | R29 to R31 | Owner |
