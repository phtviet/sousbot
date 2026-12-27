Status: Done | Version: 0.1.37 | Task PRs: #215, #216, #219, #220, #222, #224 | Real use: pending owner confirmation; checked by brief 0013's run

# Brief 0012: Runner upkeep

## Owner summary

### Problem
The runner has a gap in a merge rule and five small known faults. All were found in
earlier briefs and kept for a later one.

- **A go task can merge with no Codex review.** The map's rule for go tasks counts on
  Codex's review having no P0 or P1. When Codex never starts, that condition is
  empty, and the runner merges on its own reviewer alone. Since brief 0011 a stop
  task gets one `@codex review` request and a 30-minute wait; a go task gets neither
  (#195). Codex did not start on its own on three recent PRs (#173, #183, #202).
- **The request can be posted twice on one head.** The runner posts the request
  before it records it, so an interruption or a lost answer leads to a second
  request after a resume (#189, #190). The request's time is this machine's, compared
  with GitHub's times (#189).
- **`sousbot review` can overwrite its own checkpoint.** A brief or task file named
  like a file in the checkpoint folder is copied over it (#155).
- **A failed PR creation loses its HTTP status and is not retried** (#163). In brief
  0009 it cost about 8 minutes and a planner-run `task start`.
- **Worker prompts can miss a repo's Ruff setting.** The check reads the runner's own
  folder, not the task's worktree, with a pattern that misses valid TOML (#151).
- **Push records can be wrong after a lost answer** followed by a new commit with the
  same reviewed tree (#152).
- **A Windows test fails at random** (#192), seen twice in brief 0011.

### Outcome
The runner asks for a missing Codex review on every task PR, go or stop, at most once
per head and never a second time itself, and merges no task that Codex has not
reviewed. One limit is known and stays: a machine clock wrong by minutes (owner
decision B10, #211).

Five known small faults in the runner are fixed: a brief or task file can no longer
overwrite a checkpoint; a failed PR creation keeps its HTTP status and is retried
once; worker prompts read the task's own Ruff setting; push records survive a lost
answer; and the Windows test that fails at random is fixed.

This is an upkeep bundle. The first paragraph is the outcome real use can show; the
five fixes share only that they are known runner faults. It stays one brief because
all six tasks are small and one check covers what can be observed (decision 0052).

### Real-use check
Real-use check: brief 0012's own run from t02's merge on, and brief 0013's run. The
planner gathers the evidence; the owner judges.
1. **Go tasks and Codex.** Evidence: the run log's `codex_request` records and stop
   records, each PR's comments, reactions and review comments, and each PR's merge
   state and merged head. Every go task the runner merged has a Codex review of its
   final head: Codex reviewed on its own, or the run log has one request record for
   that head and Codex reviewed after it. Where a task stopped for "no Codex review
   after a request", the run log has one request record for that head, and the stop
   came no earlier than 28 minutes after the request and no later than two minutes
   after the later of two times: 30 minutes after the request, and, if the runner
   was not running when those 30 minutes ended, the time it was running again. Times
   are measured from the `codex_request` record's `at` to the run log's stop record
   for that task. The two minutes cover the clock offset owner decision B10
   tolerates (one minute) and one poll cycle with its GitHub reads. "Not running"
   means the runner was not polling this task: it had ended or failed, a brake had
   stopped it, the task was waiting for a decision, or the machine was off or
   asleep. The time it was running again is the run log's `decision` record where a
   decision restarted it, and otherwise the planner's hand-check note; with neither,
   a late stop fails. Where Codex's review failed after the request, the task
   stopped within two minutes of the failure (the `updated_at`, read when the task
   stops, of Codex's comment that says so) or, if the runner was not running then,
   of the time it was running again. The report names every interrupted wait. A task
   that stopped earlier for another reason (CI failed, or CI still pending 30
   minutes after the push) is not measured against the window. Fails on: a runner
   merge of a go task with no Codex review; a go task whose review was absent (none
   10 minutes after the push), failed or timed out with no request record for that
   head; two request records in the run log for one head; two `@codex review`
   comments on one head, unless the owner says one was posted by hand; a stop for
   "no Codex review after a request" earlier than 28 minutes after the request, or
   later than the limit above; a failed review after the request that did not stop
   the task within the limit above; or a stop for "no Codex review after a request"
   although Codex completed a review of that head after the request and before the
   stop. A review that arrived before the request, in the window serious harm 3
   accepts, does not fail this item; the report names any such case.
2. **Opening PRs, from t04's merge on.** Evidence: the run log, where t04 records
   each failed try. Fails if a task needed a planner-run `task start` after a single
   failed creation, or if a failed creation left no record. Each record shows the
   HTTP status (or "unknown" when `gh` gave none). Two failed tries with two records
   are not a failure of this item: the retry ran and did not help, and the report
   gives both statuses.
3. **The Windows test, from t03's merge on.** Evidence: worker logs, CI and the
   owner's own runs. No failure of `tests/test_task_start.py::test_local_states` or of
   the other dead-PID tests. No random failure over two runs is weak evidence; the
   report gives the number of runs counted.
4. **Checkpoint copies, from t01's merge on.** Evidence: the checkpoint folders of
   both runs and the planner's hand-check file, where the planner notes each
   `sousbot review` run with its exit code and any refusal. Fails on: a `sousbot
   review` that refused a brief or task list that follows the naming convention, or
   a rerun in the same folder; or a copy that replaced a reserved file.

Passes when item 1 held for at least one go task the runner merged, and no item
failed. If the runner merges no go task in either run (for example because one-way
calls move them all to the owner), item 1 carries to the first brief that has one,
and the box stays unticked until then. Item 2 is exercised only if a PR creation
fails; if none does, the report says it rests on its tests. The fixes for #151 and
#152 need rare events that real use cannot be expected to produce; they rest on their
tests, and the report says so. The report also says whether the new request ever
fired on a go task: item 1 can pass without it when Codex reviews every go task on
its own.

### Serious harm
Each harm that code can check has a named test that tries each route listed (#209,
applied by hand in this brief).

1. **A task merged by the runner, or on the advisor's verdict, with no Codex review
   of its final head.** Routes: no review 10 minutes after the push; a failed review;
   no review 30 minutes after the request; a lost answer to the request; a resume
   after an interruption; a request comment already on the PR. One route is not
   closed here: a machine clock wrong by minutes (B10, #211).
2. **A second `@codex review` on one head from the runner** (it fails brief 0011's
   real-use item 5). Routes: an interruption between posting and recording; a POST
   that succeeded with its answer lost; a resume; this machine's clock running fast
   or slow.
3. **A Codex review misread:** a stop for "no Codex review after a request" while
   Codex completed a review of that head in time, or "clean" read while a P0 or P1 is
   open. Routes: the clock cases above; a review that arrived before the request. For
   that last route the expected result is: the review is not counted, the task stops
   for the owner and nothing merges. It can happen only in the seconds between the
   runner's read of the PR and its request, and the owner accepts that window.
4. **A second PR for one task branch, or a retry loop.** Routes: the first POST
   created the PR and its answer was lost; both tries fail (the task ends as `failed`
   at the PR step after one retry, as today, with both errors).
5. **Anything unreviewed pushed or merged because of the push-record change.** t06
   changes `step_push` in `src/sousbot/engine.py` only. `push_check` (the same file)
   and `merge_checks` (`src/sousbot/merge.py`) stay unchanged; the task's reviewer
   checks that from the diff, and the existing tests of both must pass.
6. **`sousbot review` overwriting a file in the checkpoint folder,** or refusing a
   brief or task list that follows the naming convention, or refusing a rerun in the
   same folder after a failed fetch.
7. **A change to a check on the advisor's decisions.** The task's reviewer checks
   these from the diff:
   - Unchanged by t04, t05 and t06: in `src/sousbot/engine.py`, `apply_decision`,
     `_check_decision_fields` and `_decision_changes`; in `src/sousbot/prompts.py`,
     the decision block of `reviewer_prompt` and the `advisor_decision` line of
     `_output_block`.
   - `step_review` in `engine.py`: t05 may add one argument to its call of
     `reviewer_prompt` and nothing else; t04 and t06 leave it unchanged.
   - `step_pr` in `engine.py`: t04 may change the `create_pr` call and add the
     failure records. The `decisions` value and both `pr_body` calls, which carry the
     advisor's decisions into the PR description, stay as they are.
   - In `prompts.py`, t05 may add one argument (the task worktree) to `_rules` and to
     the three prompt functions; the `decisions` argument and the text built from it
     stay as they are.
   Brief 0010's and brief 0011's harms still hold.
8. **A change to how the runner tells a live process from a dead one** (`pid_alive`
   in `src/sousbot/background.py`): a wrong one could start a second runner on a task
   or leave a dead one unnoticed. t03 changes test files only.

Threat model: honest mistakes (AGENTS.md review guidelines). A bypass that needs
unusual flags, syntax or command sequences rates P2 or lower.

### Owner decisions
Answered by the owner on 2026-12-22 at this brief's interview (brief start, rounds 1
and 2) and, where an entry says so, at approval (2026-12-22 to 2026-12-24). Issue
numbers are sources; each decision is written out here.

- **Effort** is set to high for this session; auto mode is on.
- **Brief 0012 is runner upkeep** (candidate B of three). The gaps in the checks on
  the advisor's decisions (#203, #204, #205, #206, #208) wait for a later brief.
- **Proposed issues at this brief's start.** Kept: #179, #187 to #194, #196, #201,
  #203 to #206, #208 to #210. Closed as covered by brief 0011's manual check: #197.
  Dropped by the owner: #199 (no bot identity for the advisor is planned). #188 is
  kept and left out of this brief, which is full at six tasks.
- **One planned outside review at approval (#210).** At this brief's approval the
  owner runs one outside model review of the draft brief by hand, with a prompt that
  carries the priority definitions. The close-out report records what it found that
  the other reviewers did not, what it missed, its cost and the owner's minutes. It
  counts as a planned second opinion for brief 0011's real-use item 6, in addition to
  the three that item lists. Decision record 0089.
- **A PR whose Codex review never starts (3a, #195).** Go tasks get the same
  `@codex review` request and 30-minute wait as stop tasks, then stop for the owner;
  no go task merges without a Codex review (R4, R5). On planning and close-out PRs
  the planner posts one `@codex review` per head itself when no review has started 10
  minutes after the PR opened or changed, and tells the owner. Two conditions: the
  comment is exactly `@codex review` and nothing else, and the planner first checks
  the PR's comments for its own earlier request on that head (how the planner tells
  that a comment is on that head is an agent default, below). If no review has
  started 30 minutes after that request, the planner tells the owner, who merges or
  waits. The planner applies this by hand from this brief's planning PR on; its skill
  text is not in this brief. Both rules are in one decision record, 0090, which
  supersedes 0086 (the request for stop tasks only), 0025 (a go PR may merge with a
  no-review note when no review starts within ten minutes) and 0067 (a stop task
  with no Codex review started within 10 minutes stops), and restates what stays
  from each: once a review starts the runner waits up to thirty minutes for it
  (0025), and a stop task waits for CI and Codex as a go task does, sends open Codex
  P0 and P1 findings to the planner, and stops at "ready for your review" where a go
  task would merge (0067). From 0086, which now holds for every level: one request
  per head, a wait of up to 30 minutes from the request, one verdict per head, and
  the runner (not the main agent) triggers the review. The owner confirmed at
  approval that 0090 supersedes 0067 as well. Until the close-out
  edits the map issue's "PR review" line, this decision wins over that line.
- **The one-way line stays as it is for now (3b, #198).** The owner decides again at
  brief 0013's start, with the planner's counts from this brief. For every one-way
  call the planner notes the task, who made it and in which round, what the handoff
  says about why (or "none given"), and whether a reader outside the checkout
  existed: yes if the changed field or record is read by the plugin text this repo
  ships (`skills/`, `commands/`, `agents/`, `hooks/`) at the last released version,
  or by run state an earlier version saved that the new code must still read; no
  otherwise.
- **The checks on the advisor's decisions move into a small module on the stop list
  (3c, #200),** together with `src/sousbot/prompts.py` and
  `skills/planner/build-questions.md`. Built in the brief that fixes #203 and #204,
  not here. Until then the planner proposes `level: stop` for every task that changes
  a check on the advisor's decisions. Decision record 0091.
- **Who decides technical questions while planning (3d, #207, widened at approval).**
  A standing decision, in force from 2026-12-24, for planning (brief start to
  approval). The advisor decides every technical question, including when a reviewer
  challenges its decision or the planner disagrees with it. The planner does not stop
  for the owner on these. The approval summary lists each one as already decided,
  with the reason, the rejected option and who disagreed, and the owner can overturn
  any. The owner is asked only when:
  - it is about what is built, for whom, scope, cost, the owner's time or real use;
  - it loosens a guard, or widens what the advisor may do;
  - it cannot be undone, or touches live systems, money or secrets;
  - a reviewer still says it could cause one of the brief's serious harms after the
    advisor has answered.

  When it is unclear whether a question is technical, the advisor decides which it is
  and says so in the summary. The rules during a build stay as they are.

  History: in round 1 (2026-12-22) the owner decided that the advisor decides where
  the planner's blind pick differs. At approval the owner confirmed that this answer
  covered only the planner and the advisor, not a reviewer's finding, and then made
  the wider decision above. For planning it wins over the lines in
  `skills/planner/review.md`, `skills/planner/advisor.md` and `docs/advisor.md` that
  send a disputed technical point to the owner or default it to the planner's side.
  It also wins over the handbook's line for checkpoint reviews "Treat a question as
  BUSINESS when unsure" (`docs/advisor.md`): the advisor now decides which it is.
  Those lines still hold for business, guard and one-way questions. It extends
  decision 0085, which it does not replace, and goes further than the charter's
  words in `AGENTS.md`, "TECHNICAL interview questions in its checkpoint review". The
  charter, skill and handbook text is not in this brief; the planner proposes at brief 0013's start when
  to build it. Decision record 0092.
- **An advisor-labelled fix on a stopped task is refused in code (3e, #203 item 4).**
  The charter gives the advisor no power to order a fix round on a stopped task.
  Built with #203, not here. Decision record 0093.
- **The #179 spike runs alongside this brief** (see "Alongside this brief"). The
  owner's stated intent is that brief 0013 is the project home; it is confirmed at
  brief 0013's start, once the spike's answers are on #179.
- **The planner's one try at opening a session (decided at approval).** The review
  checklist says the planner cannot open sessions. For the #179 spike only, the
  planner may try once, on the owner's yes at the time: it opens step 1's prefilled
  VS Code link from its shell tool. A background session is a new question to the
  owner. It is not a standing permission, and the checklist line stays. Decision
  record 0096.
- **Brief 0013's start is the real test of the link.** The spike does not run
  `/sousbot:run` in a second session, so the owner opens brief 0013's session from
  the prefilled link.
- **A fallback advisor (decided 2026-12-24, in force from then on).** The advisor's
  model reached its usage limit during the approval round. The planner still starts
  the advisor first. Only when that run fails on a usage limit does it start the
  fallback: a copy of `agents/advisor.md` in the owner's own agents folder with only
  the name, the description and the model (`claude-opus-5-6`) changed. Any other
  failure or model warning waits for the owner. The fallback has the same powers,
  limits, rules and checks, with nothing added for it; where the planner skill asks
  the owner to confirm that `/tasks` shows Fable 5.2, Opus 5.6 also passes when the
  fallback ran. The permanent version is #213, which is not built here. Decision
  record 0098.
- **B1 to B5 of round 2 are confirmed:** the outcome, the real-use check, the serious
  harms, what is not in scope, and the task list with its order and levels, as
  written in this brief.
- **The charter's carve-out bars the advisor's verdict (B6), a standing reading.** A
  stop task that changes the advisor's inputs is not eligible for the advisor's
  verdict. The owner merges it; the advisor gives findings and what to read, with no
  merge recommendation; the owner takes it to an outside chat. Here that is t01,
  which changes `src/sousbot/review.py`, the code that prepares the folder the
  advisor reads. This brief therefore has no advisor-path merge, and brief 0010's
  real-use item 2 waits for a later brief. Decision record 0094.
- **t05 is a stop task (B9).** To read the task worktree's Ruff setting it changes
  the function that also carries the advisor's decisions to the reviewer. The owner
  merges it, after an outside-chat review.
- **t04 is a stop task, for the same reason as t05 (decided at approval).** It edits
  the statement in `step_pr` that puts the advisor's decisions into the PR
  description. The owner merges it, after an outside-chat review. Three go tasks
  became two: t03 and t06.
- **Brief 0011's real-use item 5 (B7).** t01 and t02 count for it: both are stop
  tasks and both run on the request code brief 0011 shipped, since the runner runs
  from the main checkout, which holds t02's change only after t02 merges and local
  main is fast-forwarded. If neither has a missing Codex review, item 5 is judged on
  the first later stop-level task that has one, in this brief or after, on the code
  as it then is; that includes a go task raised to stop level by a one-way call. A
  pass there is evidence for t02's code, not for what brief 0011 shipped, and the
  same event may also count for this brief's real-use item 1. Item 5's "30 minutes"
  is read with the same allowance as this brief's real-use item 1: between 28 and 32
  minutes from the request record's time to the stop record's. In round 2 the owner
  answered "one poll's allowance"; the approval reviews showed that 15 seconds is
  tighter than one poll cycle with its GitHub reads and than the one-minute clock
  offset of B10, and the owner confirmed 28 to 32 minutes at approval. For an
  interrupted wait, item 5 uses the limits in this brief's real-use item 1, which
  the advisor decided (T5 below). Decision record 0095.
- **The brake drill is on t02 (B8).** Brief 0011's real-use item 4: the owner puts a
  STOP file in the repo while t02 is running. If that window is missed, t03 serves.
- **A machine clock wrong by minutes is a known limit (B10, #211).** The merge step
  drops a Codex reaction created before the task's push time, and that time is this
  machine's. With the clock minutes fast, a real review can be dropped and the task
  stops for the owner. With it slow by more than a fix round, a reaction left from
  the previous head could count for the new head; whether Codex leaves such a
  reaction in place is not verified. It is left out of t02. Before each `task start`
  the planner compares local time with the `Date` header of one GitHub read and notes
  the offset; an offset over one minute stops the run for the owner.
- **A review that arrives in the seconds between the runner's read of the PR and its
  request is not counted** (serious harm 3). The owner accepts that window.
- **T1 to T4 stand.** The owner changed none of the advisor's decisions T1 to T4
  below. T5 and T6 were decided after the approval; the owner can overturn them in
  the planning PR.

### Advisor decisions
Decided by the advisor: T1 to T4 in its checkpoint review of round 2 (2026-12-22),
T5 and T6 in its review of checkpoint 44 (2026-12-24, by the fallback advisor),
after the owner left those points to it. The owner can overturn any.

- **T1. One request per head (R6 to R8).** On every poll, before it judges the
  review, the runner looks for a request for the current head: first a recorded
  one, then a request comment on the PR. A comment counts when it is later than the
  runner's own latest handoff comment; the record takes that comment's
  `created_at`. Only the post depends on the review being absent, failed or timed
  out.
  - Reason: one mechanism covers the interruption (#189) and the lost answer (#190),
    both times are GitHub's, and a worker can test it with made-up comment lists.
  - Rejected: recording an intent before the POST (the runner must still read the
    comments after a lost answer); correcting the push time by a measured clock error
    (two clocks stay in the comparison); a hidden marker with the head's SHA in the
    request comment (whether Codex still starts on a comment that is not exactly
    `@codex review` cannot be checked offline).
  - Conditions: the order in R6; the author and body rule in R6; the record's
    `comment_id` and `source` in R7; the after-request filter keeps its rule and only
    its time base changes (R8); the brief names both remaining local-clock uses (R8).
  - Added at the approval review (2026-12-22): when more than one comment counts, the
    earliest is the request. Reason: no review that followed the first request is
    dropped, and a later comment does not restart the 30 minutes. Rejected: the
    latest comment. The planner had no blind pick on this and agrees.
  - Added at the second approval review (2026-12-22), after the outside review's
    first finding: the look for a request (steps (a) and (b) of R6) runs on every
    poll before the review is judged. Reason: the same PR gives the same result
    whether or not a record was lost; a review from before a request is never read
    as clean after a crash; and the run log always shows a found request. Rejected:
    looking on the PR only when the runner is about to post. Cost: one more GitHub
    read per poll while no request is recorded, and the effect of a request posted
    by hand that R6 names. The planner holds the same view. The outside review
    raised this against a condition of T1. The owner left it to the advisor, which
    confirmed it at checkpoint 44 (2026-12-24).
  - Where the planner's blind pick differed: the planner would not pre-decide the
    clock fix and would have left it to the builder. The advisor decided the
    mechanism here, because a worker without network cannot verify a GitHub-side
    time, so a choice left to the builder would be tested only against the builder's
    own belief. The planner no longer holds its blind view.
- **T2. The go path after the wait (R4, R5).** The request applies to every level; a
  go task stopped for a missing or failed Codex review gets the same stop message as
  a stop task; the branch that merges with a "no Codex review" comment is removed.
  - Reason: it is the owner's 3a choice in code, and it leaves one path for go and
    stop tasks.
  - Rejected: keeping that branch as a fallback, which is the path the owner's choice
    closes.
  - Condition: the merge call is reached only under an explicit `review.status ==
    "clean"` check, with a test that a go task in each other status never calls the
    merge endpoint.
- **T3. Where the PR-creation retry lives (R10 to R12).** One retry inside
  `github.create_pr`, beside the existing look for an open PR; each failed try is
  written to the run log from `step_pr`; the HTTP status is read through `gh api
  --include`.
  - Reason: the retry sits beside the existing look for an open PR, and the failure
    records give real-use item 2 its evidence.
  - Rejected: a retry with no record; a retry written inside `step_pr`.
  - Conditions: `--include` on the PR-creation POST only; each failed try recorded
    when it fails; a test of the success path with headers; the brief carries what
    was observed of `gh` (Chosen design).
- **T4. What "fixed" means for the Windows test (R9).** t03 changes test files only
  and removes the tests' dependence on a real freed process id; a comment in the test
  file says which dependence was removed.
  - Reason: a test-only change needs no person's read, and a comment in the diff lets
    the reviewer check which dependence was removed.
  - Rejected: "20 runs in a row pass" on its own (it can pass by luck and names no
    cause); a fix to `pid_alive` inside a go task.
  - Condition, restated at the second approval review (2026-12-22): every existing
    `pid_alive(...)` assertion on a process that really ended stays as it is, line
    for line, also inside a test whose other lines change. `tests/test_proctree.py`
    and `tests/test_stall.py` are not touched. Rejected: freezing whole tests, which
    R9 cannot meet for the two tests that use both the helper and the real check.
    The planner agrees.
- **T5. An interrupted wait (real-use item 1, B7).** A stop for "no Codex review
  after a request" comes no earlier than 28 minutes after the request and no later
  than two minutes after the later of two times: 30 minutes after the request, and
  the time the runner was running again if it was not running when those 30 minutes
  ended. Real-use item 1 defines "not running" and names the evidence.
  - Reason: the wait is measured from the request's time, so a runner that resumes
    before 30 minutes still stops at about 30, and one that resumes later stops at
    its first poll.
  - Rejected: the drafts' clause "the window does not apply", which came from the
    advisor's second read at approval and fails a correct runner in the first case;
    the planner's wording unchanged, which missed a task waiting for a decision.
  - Who disagreed: the owner and the plan reviewer, both against the old clause. The
    planner held the same rule.
- **T6. Which advisor decisions get a record.** T1's rule for what counts as a
  request gets record 0097, and T3's limit on opening a PR gets record 0099.
  - Reason: later briefs must keep both, and with separate records one can be
    replaced without touching the other. T2's lasting rule is the owner's and is in
    0090; T4 ends with its task.
  - Rejected: no record for T1; T3's limit inside 0097, which puts two unrelated
    rules in one record; no record for T3's limit, which contradicts "Constraints
    for the future".
  - Who disagreed: nobody.

### Agent defaults
Chosen by the planner, not the owner; the owner approves them with the brief and may
change any of them.
- **Task ids and order:** t01 to t06 as in the task list, each depending on the one
  before it, so they build one at a time in that order.
- **Marks on the stop tasks:** t01, t02, t04 and t05 are each marked "loosens a
  guard: yes". None of them loosens a guard. The mark is used as brief 0011 used it,
  to keep a task for the owner: t01 changes the advisor's inputs (B6), t02 changes a
  merge rule the advisor acts under, t04 edits the statement that puts the advisor's
  decisions into the PR description, t05 changes the function that carries the
  advisor's decisions (B9).
- **Reserved names (R1):** `checkpoint.md`, the checkpoint file's own name, any name
  that starts with `triage` or `review-`, `run-log.jsonl`, `state-excerpt.md`,
  `.review-codex.lock`, and any `issue-<number>.md`.
- **"On that head" for the planner's own request (owner decision 3a):** on a
  planning or close-out PR, a comment counts as the planner's earlier request on the
  current head when its body is exactly `@codex review` and it was created after the
  time the planner pushed that head, which the planner notes in the hand-check file
  when it pushes. Without that note (a new session), the planner uses the head
  commit's commit time, which is earlier than the push, so the rule errs toward
  counting an earlier request and never toward a second one.
- **The clock check's command (owner decision B10):** `gh api --include rate_limit`,
  a read that writes nothing; the planner reads the `Date:` header (matched without
  regard to case) and compares it with local UTC time. Observed on 2026-12-22: the
  header was `Date: Tue, 22 Dec 2026 07:38:20 GMT` and the offset was under one
  second. If the header cannot be read, no task starts and the run stops for the
  owner. `gh api` is not in the project's allow list; if a permission prompt
  appears, the command's description starts with `CLOCK: answer Yes, for this call
  only`. A "don't ask again" answer would allow every later `gh api` call, writes
  included, which is a permission-rule change and the owner's to make on purpose.
- **Record names (R7, R11):** the `codex_request` record gains `comment_id` and
  `source` (`posted` or `found`); a failed PR creation is a `pr_create_failed`
  record with `task`, `attempt`, `status`, `error` and `at`.
- **Retry pause (R10):** 60 seconds. In #163 two tries 29 seconds apart both failed
  and a third about 5 minutes later worked.
- **An unreadable `pyproject.toml` (R13)** gives no Ruff rule and does not stop the
  prompt from being built, and nothing is printed. This goes against the owner's
  "fail loudly" rule on purpose: a file broken in the middle of a task must not
  block the fixer that repairs it, and CI runs Ruff in any case.
- **Worker-run budget 24:** 4 per task.
- **Versions:** the planning PR is 0.1.31 and the tasks 0.1.32 to 0.1.37, in run
  order.

### Not in scope
- The gaps in the checks on the advisor's decisions (#203, #204, #205, #206, #208)
  and the builds for owner decisions 3c, 3d and 3e.
- Any change to the one-way line (#198).
- Skill text for the planner's own Codex request on planning and close-out PRs.
- A repo without Codex (#169): with this brief no go task would merge there through
  the runner. It must be settled before the first app.
- A way to resume a go task that stopped for a missing Codex review. `sousbot task
  start` refuses a stopped task that has no resumable brake; the owner merges such a
  task by hand.
- The reaction filter's use of this machine's clock (#211).
- #188, #166, #187, and the template changes in #209 and #210 (both applied by hand).
- A launcher or project home.

### Alongside this brief: the #179 spike
Not part of the outcome, the real-use check or the worker-run budget. With the owner
in session, each step on the owner's yes at the time, while the planning PR waits for
Codex and the owner's merge and never while a task runs. The owner approved these
steps on 2026-12-24, revised from #179's newest comment. The spike finds facts, so no
step passes or fails: for each step the summary on #179 says "worked", "did not work"
or "not run", and what was seen. Two spare sessions are used: A stands in for the
home, B for a brief's planner. The planner session is neither.

Round 1, VS Code:
1. Session B opens from a link prefilled with `/sousbot:setup`; the planner opens the
   link from its shell tool (its one try) and the owner presses Enter. Does the plugin
   load, in the project folder and not in a worktree? A refusal or a permission prompt
   is the recorded answer; the planner does not try another way.
2. A session opens from a suggested task, if one is offered: the same questions.
3. A reads one line of a checkpoint file, read-only.
4. A and B message each other while B is idle.
5. B waits on a permission prompt. The owner notes what shows in the sessions list, in
   A and on the phone, then answers from the phone.
6. A runs a harmless stand-in for the send command, with about 2,000 characters of
   made-up text, after the owner adds one temporary "ask" rule to the local settings.
   Does it always prompt, show the full text and take an answer from the phone?
7. B creates `spike-179-scratch.txt`, to see where the file lands.
8. A and B stay open overnight, then step 4 is repeated.

If VS Code does not work, the desktop app's nested sessions are next, then a background
session, with the same steps where they apply; stop at the first that works.

Cleanup is the owner's: the owner removes the temporary rule and the scratch file, and
any worktree and branch the spike made, with commands the planner shows; the planner
deletes nothing. The owner stops every spike session and confirms that none is running.

`/sousbot:run` in a second session is not tested, because a second planner in the
shared checkout could switch the branch under the first or write to GitHub; #179
records that, and why. The planner cannot see how many permission prompts a brief
raises, so it asks the owner for a rough count at the close-out. The answers go on
#179 as one summary, shown to the owner before posting. The owner's spike minutes are
recorded on #179 and as their own line in this brief's report.

Gate: before the next commit on the plan branch and before the first `task start`,
`git status` is clean, the worktree and branch lists and the planner's memory
folder's file list are as before the spike, and no spike session is running.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this.

### Required behavior

**`sousbot review` copies (t01)**

1. **Reserved names.** In `src/sousbot/review.py`, a `Brief:` or `Tasks:` file is
   refused when its name, compared without regard to upper or lower case, is
   `checkpoint.md` or the checkpoint file's own name, starts with `triage` or
   `review-`, is `run-log.jsonl`, `state-excerpt.md` or `.review-codex.lock`, or
   matches `issue-<number>.md`. The refusal takes the form other refused checkpoint
   paths take today: the command prints `review failed: refused checkpoint path:
   <the path as named> (reserved name)` and exits with code 1.
2. **Two files, one name.** Two named files whose copies would have the same name,
   without regard to case, are refused in the same form, with `(same name as <the
   other path>)`. This includes two `Run:` lines, whose copies are always
   `run-log.jsonl` and `state-excerpt.md`.
3. **Nothing is written on a refusal, and a rerun works.** Every named file is
   checked before any copy is written. A copy whose name is not reserved replaces an
   existing file of that name in the folder, as today, so a rerun in the same folder
   after a failed issue fetch still works.

**The Codex request (t02)**

4. **Every level.** In `step_merge` (`src/sousbot/merge.py`), a task of any level
   whose Codex review on the current head is absent, failed or timed out gets the
   request and the wait that stop tasks get today.
5. **Merge only on a clean review.** The merge call is reached only under an explicit
   `review.status == "clean"` check. The branch that posts a "no Codex review"
   comment and merges is removed. A go task whose review is failed or timed out after
   a request stops with the same message form as a stop task: the reason, "ready for
   your review", the PR link, and the CI and Codex notes. No resume path is added.
6. **One request per head, in this order.** Steps (a) and (b) run in `step_merge`
   on every poll, before the review's state is judged (before `codex_evidence` is
   called), so the same PR gives the same result whether or not a record was lost.
   Only step (c) depends on the review's state.
   (a) A request recorded for this head in task state or the run log is used, as
   today. (b) Otherwise the runner reads the PR's comments. A comment counts as the
   request for the current head when its body, trimmed of whitespace, is exactly
   `@codex review`, and, where the PR has a handoff comment from the runner (one
   that carries the runner's handoff marker), its author is the same account as the
   latest such comment and it is later than that comment: a later `created_at`, or
   an equal `created_at` and a higher comment id. The latest handoff comment is the
   one with the highest `created_at`, then the highest comment id. If the PR has no
   handoff comment, every comment with that body counts. The marker is
   `HANDOFF_MARKER_RE` in `src/sousbot/engine.py`; `merge.py` imports it inside the
   function, since `engine.py` imports `merge`, and does not copy the pattern. If
   one counts, the runner posts nothing, records the request from it (`source:
   found`) and judges the review against it, so evidence from before that request
   does not count (R8); if more than one counts, the earliest is the request (the
   lowest `created_at`, then the lowest comment id), so a later comment does not
   restart the wait. (c) Only when (a) and (b) give no request and the review is
   absent, failed or timed out (R4), the runner posts `@codex review` and records
   the request from GitHub's answer (`source: posted`). `codex_evidence` keeps its
   signature and `src/sousbot/advise.py` is unchanged: both see a found request
   through its record. One known effect: an `@codex review` comment posted by hand
   after Codex's review makes the runner wait for a review after that comment, and
   stop for the owner if none comes.
7. **The record.** The `codex_request` run-log record and task state keep, beside
   today's fields, the comment's `comment_id`, `source` (`posted` or `found`), and
   `at` as the comment's `created_at` from GitHub.
8. **Times.** The filter for what counts as review evidence after the request
   (`after_request` in `src/sousbot/codex_review.py`) keeps its rule and compares
   GitHub's times with the request's `created_at`. The 30-minute wait stays this
   machine's time minus that `created_at`. Two uses of this machine's clock remain
   and are known: that wait, and the filter that drops a reaction created before the
   push time (#211). Neither is changed here.

**The Windows test (t03)**

9. **Test files only.** `tests/test_task_start.py` and `tests/test_task_wait.py` no
   longer depend on the id of a process that has really ended and been freed (the
   `dead_pid` helper in both files). The builder changes the helper, or the lines of
   a test that use the value it returns. A comment in each file says which
   dependence was removed. No file under `src/` changes. Every existing
   `pid_alive(...)` assertion on a process that really ended stays as it is, line
   for line, also inside a test whose other lines change (two tests in
   `tests/test_task_start.py` call both `dead_pid()` and `pid_alive(worker.pid)`).
   `tests/test_proctree.py` and `tests/test_stall.py` are not touched. The builder
   need not reproduce the failure. If the builder finds `pid_alive`
   (`src/sousbot/background.py`) itself wrong, it hands back `blocked` with its
   evidence and changes nothing there.

**Opening a PR (t04)**

10. **One retry.** In `github.create_pr` (`src/sousbot/github.py`), when the POST
    fails and no open PR for the branch is found, the runner waits 60 seconds, posts
    once more, and looks for an open PR again. If both tries fail and no PR is found,
    it raises `GitHubError` with both errors, and the task ends as `failed` at the PR
    step, as today. There is never a third POST. If the look for an open PR itself
    fails, the error is raised as today, with no second POST; the failed POST before
    it still gets its record (R11).
11. **A record per failed try.** Each failed try is appended to the run log when it
    fails, from `step_pr` in `src/sousbot/engine.py`, as a `pr_create_failed` record
    with `task`, `attempt` (1 or 2), `status`, `error` and `at`. Two failures leave
    two records before the error is raised. In `engine.py`, t04 changes `step_pr`
    only, within serious harm 7's limits.
12. **The HTTP status.** The PR-creation POST, and no other call, is made with `gh
    api --include`. The status is the number in the first line of standard output
    when that line is an HTTP status line; otherwise `status` is `"unknown"`. `error`
    always keeps `gh`'s own error text. On success the JSON body after the headers is
    parsed as today. If `gh` exits with code 0 but its output has no empty line
    between headers and body, or the body is not valid JSON, the try counts as
    failed: `create_pr` treats it as it treats a `GitHubError` (the look for an open
    PR, the record with the status that was read or `"unknown"`, and the retry),
    with `error` naming what could not be parsed. No other exception type leaves
    `create_pr` for this case.

**Worker prompts (t05)**

13. **The task's own Ruff setting.** `_rules` in `src/sousbot/prompts.py` reads
    `pyproject.toml` from the task's worktree, parses it with `tomllib`, and adds the
    Ruff rule when the `tool` table has a `ruff` key. A missing file, one that
    cannot be read or decoded (`OSError`, `UnicodeDecodeError`), one that does not
    parse, or one whose `tool` value is not a table, gives no rule and does not stop
    the prompt from being built. The
    worktree reaches `_rules` as one added argument through `builder_prompt`,
    `reviewer_prompt` and `fixer_prompt`, and the engine passes it at its three
    calls. Nothing else in those functions or calls changes (serious harm 7).

**Push records (t06)**

14. **A lost push answer.** In `step_push` (`src/sousbot/engine.py`), on a resume
    where `push_prepared_sha` is set, no push is recorded yet (`pushed_sha` is
    empty), the remote task branch's head is that SHA, and the worktree's HEAD is a
    different commit, the runner first records the prepared push in task state and
    as a `push` run-log record with `first: true` and that push's own
    `commits_over_base`. The push of HEAD that follows is then recorded with
    `first: false`. When HEAD is the prepared SHA itself, nothing changes from
    today: the repeated push succeeds and leaves one record with `first: true`, and
    no second record is written. The recovered record's `at`, and the task's
    `pushed_at`, are the time of the recovery, as a repeated push records today;
    that errs toward one more Codex request, never toward counting an older
    reaction. `push_check` and `merge_checks` are unchanged.

**Planning PR (the planner's, not a task)**

15. The planning PR carries this brief, its task list, decision records 0089 to 0099
    (0090 supersedes 0086, 0025 and 0067, each linked back, and restates what stays
    from each; 0097 is `Decided by: advisor` and holds T1's rule for what counts as
    the request for a head, sourced to this brief's Advisor decisions; 0099 is
    `Decided by: advisor` and holds T3's limit on opening a PR; the rest of T2 to T4
    is scoped to its tasks and lives in this brief only), the `CONTEXT.md` fix to
    the "advisor notes" entry, which still describes the advisor chat as reading the
    notes (#194), version 0.1.31 in `pyproject.toml`, `uv.lock` and
    `.claude-plugin/plugin.json`, and a CHANGELOG entry.

### Chosen design
- **Look on the PR before posting (R6)** over an intent record: the PR's comments are
  the only place that shows whether a lost POST landed.
- **The runner's own handoff comment as the anchor (R6)** over the local push time:
  the runner posts each handoff as a PR comment after each push (`step_pr`), so the
  comparison uses two of GitHub's times. If no handoff comment is found, every
  request comment counts; that can only save a request and end in a stop for the
  owner, never in a merge without a review.
- **An explicit "clean" check before the merge (R5)** over relying on "absent" being
  unreachable: it fails closed by construction.
- **`gh api --include` for the status (R12).** `gh api --help` says it will "Include
  HTTP response status line and headers in the output". Observed on 2026-12-22 with
  `gh` 2.92.0: a GET for a PR number that does not exist printed `HTTP/2.0 404 Not
  Found` as the first line of standard output and `gh: Not Found (HTTP 404)` on
  standard error, with exit code 1; a GET that succeeded printed `HTTP/2.0 200 OK`,
  the headers, one empty line, then the JSON body. `gh_api` today keeps standard
  error and ignores standard output when both exist, so the new code reads both. A
  POST that succeeded (a GraphQL read of the rate limit, which writes nothing)
  printed `HTTP/2.0 200 OK`, 23 header lines, one empty line, then a body that
  parses as JSON, with exit code 0. A write that succeeded with 201 (the planner's
  map-issue comment of 2026-12-22, posted with `--include`) printed `HTTP/2.0 201
  Created`, the headers, one empty line, then a JSON body, with exit code 0 and
  nothing on standard error. **Not verified:** the exact output for a PR creation
  (a 201 from another endpoint) and for a 502 with an empty body, which is #163's
  case. Hence "unknown" as the fallback, the rule in R12 for output that cannot be
  parsed, and a manual check at the first PR that t04's code opens.
- **What GitHub returns for a posted comment (R6, R7).** Observed on the same
  comment: the POST's JSON body carries the comment's `id`, `created_at` (to the
  second, in UTC) and `user.login`, the same fields the comment list returns. **Not
  verified, and no GitHub document found that states it:** that comment ids always
  rise with creation time. The tie rules in R6 rest on it only for two comments in
  the same second. If it were false there, the runner could miss its own request
  and post a second one, or count an earlier comment and stop for the owner; it
  could not merge without a review.
- **What starts a Codex review (R4, R6).** The runner posts exactly `@codex review`,
  as it does today for stop tasks (decision 0086). Trimming whitespace in R6 is for
  matching a comment already on the PR only. Not verified: whether Codex starts on
  such a comment when it carries other whitespace, and whether Codex answers a
  second request on one head. Either ends in a stop for the owner after 30 minutes,
  not in a merge. The check for these unverified behaviours in real use is real-use
  item 1's fail rules (two comments on one head; a stop although Codex reviewed).
- **The retry in `create_pr`, the record from `step_pr` (R10, R11):** the retry sits
  beside the existing look for an open PR, which is what prevents a second PR; the
  run store lives in the engine.
- **A narrower refusal than #155 asked for (R1 to R3):** #155 says to refuse any copy
  whose name matches a file already in the folder. That would refuse a rerun, which
  finds its own earlier copies.
- **The Windows test's likely cause, not verified:** the helper returns the id of a
  process that has ended, and Windows can give that id to another process before the
  test reads it.

### Constraints for the future
- No task merges through the runner or on the advisor's verdict without a Codex
  review of its final head.
- One Codex request per head, whoever posted it; the run log shows whether the runner
  posted or found it.
- At most two POSTs to open a task's PR, and one PR per task branch.
- `sousbot review` never overwrites `checkpoint.md` or a report in a checkpoint
  folder.
- A stop task that changes the advisor's inputs is the owner's to merge.

### Tests (red/green, offline)
- **R1 to R3:** `tests/test_review.py`: a `Brief:` file named `checkpoint.md`, one
  named `Checkpoint.md`, one named `review-codex.md`, one named `issue-12.md` and a
  `Tasks:` file named `run-log.jsonl` are each refused with exit code 1, the message
  form in R1 and nothing written; a `Brief:` file with the checkpoint file's own
  name is refused; two named files with one name, and two `Run:` lines, are
  refused; a brief and a task list that follow the naming convention are copied; a
  second run in the same folder replaces its own earlier copies and succeeds.
- **R4, R5:** `tests/test_merge.py`: for a go task, an absent, a failed and a
  timed-out review each post exactly one request and log one record; a go task in
  each status other than clean never calls the merge endpoint (serious harm 1, one
  test per route: no review after 10 minutes, a failed review, no review 30 minutes
  after the request, a lost answer to the request, a resume after an interruption, a
  request comment already on the PR); a go task stopped for a missing or failed
  review has the reason, "ready for your review", the PR link and the CI and Codex
  notes in its stop message; a go task with a clean review merges. Existing tests,
  in `tests/test_merge.py` as in the other files (`tests/test_advisor_merge.py`,
  `tests/test_pr_step.py`, `tests/test_engine.py`, `tests/test_task_wait.py`,
  `tests/test_task_start.py`), are changed for three reasons only: the test relied
  on a go task getting no request or merging with no review; it asserts the exact
  fields of the request record, which R7 extends (one such test is
  `test_missing_stop_review_requests_once_across_resume`); or it must set the
  stand-in's comment time. Each existing test that is changed, in any of these
  files, carries a one-line comment naming which of the three it was, so the
  reviewer and the owner can check the list from the diff. Every other existing
  stop-task and advisor-merge test passes unchanged. The stand-in
  (`tests/fakes/fake_gh.py`, `tests/conftest.py`) returns a posted comment's
  `created_at` and author from values in its state file, never from the wall clock:
  it runs as its own process and cannot see a test's frozen clock, so a wall-clock
  time would make tests fail at random.
- **R6, R7:** `tests/test_merge.py`: an interruption after the POST and before the
  record, then a resume, posts nothing more and records `source: found`; a POST whose
  answer was lost, then a resume, does the same; a request comment by another account
  does not count; a request older than the runner's latest handoff comment does not
  count, so a fix-round push with a new handoff comment gets its own request; a
  request with the same `created_at` as the latest handoff comment and a higher id
  counts, so a recovery posts no second request; with no handoff comment on the PR a
  request comment counts; with two comments that count, the record takes the
  earlier one's id and time; with two handoff comments in the same second, the one
  with the higher id is the latest; an unrecorded request comment with a Codex
  review of the head from before it: the request is recorded as found, the review
  is not counted, the task stops and nothing merges; an unrecorded request comment
  with a clean review after it: the request is recorded as found, the review
  counts and a go task merges; a fresh PR with no request and no review posts
  nothing before the 10 minutes are up; the record holds `comment_id`, `source`
  and the comment's `created_at`.
- **R8:** `tests/test_codex_review.py` and `tests/test_merge.py`: with this machine's
  clock 10 minutes fast and 10 minutes slow there is one request on the head, a
  review created after the request is counted, nothing merges without a review, and
  the wait ends between 20 and 40 minutes; a review that arrived before the request
  is not counted, the task stops and nothing merges; a Codex P1 from before the
  request still blocks.
- **R9:** the changed tests pass; each changed test file carries the comment; the
  diff touches no file under `src/`, changes no existing `pid_alive(...)` assertion
  line, and touches neither `tests/test_proctree.py` nor `tests/test_stall.py`. The
  reviewer checks all of these from the diff.
- **R10 to R12:** `tests/test_github.py` and `tests/test_pr_step.py`, with a stand-in
  `gh`: a first try that fails and a second that succeeds opens one PR and logs one
  `pr_create_failed` record; a first POST that created the PR with its answer lost
  finds that PR and posts no second time; two failed tries log two records, raise
  with both errors and leave the task `failed` at the PR step, with no third POST; a
  first output line `HTTP/2.0 502 Bad Gateway` gives `status` 502; output of only
  "unexpected end of JSON input" gives `status` "unknown" and keeps that text; a
  success with headers before the JSON body is parsed; no other `gh api` call gains
  `--include`; a failed POST followed by a failed look for an open PR raises as
  today, with one record and no second POST; exit code 0 with output that has no
  empty line, and exit code 0 with a body that is not JSON, are each recorded as a
  failed try with the status that was read, followed by the look for an open PR,
  and raise nothing but `GitHubError`. The stand-in
  (`tests/fakes/fake_gh.py`) learns `--include` and can print a status line on
  standard output for a failure.
- **R13:** `tests/test_worker.py`: a worktree whose `pyproject.toml` has
  `[tool.ruff]`, `[tool.ruff ]`, `[tool.ruff.lint]`, or a `ruff` key under a plain
  `[tool]` table gives the rule in all three prompts; one without Ruff, a missing
  file, a file that cannot be decoded, a file that does not parse and one whose
  `tool` value is not a table give none and still build the prompt; the runner's
  own folder is not
  read; the reviewer prompt's advisor-decision text is the same as before for the
  same decisions.
- **R14:** `tests/test_engine.py`: the lost-answer case with a later same-tree commit
  gives two `push` records, the first with `first: true` and the prepared push's
  count, the second with `first: false`; a lost answer with no later commit (HEAD
  is the prepared SHA) gives one record with `first: true` and no second record;
  the recovered record's `at` and the task's `pushed_at` are the recovery's time;
  the existing push tests pass unchanged.
- **R15 (the planner's check, on the plan branch before the planning PR opens):**
  `uv run pytest` passes, which covers the decision records' fields and links
  (`tests/test_decisions.py`) and that the three version files agree
  (`tests/test_plugin.py`); `uv run sousbot tasks check docs/briefs/0012-tasks.json`
  exits 0. Not covered by a test, so the owner reads them in the planning PR:
  0090's restated rules from 0086, 0025 and 0067, and that the `CONTEXT.md` entry
  no longer says "and by the advisor chat".

Manual checks (not tests):
- **Who merges.** The owner merges t01, t02, t04 and t05, each after the advisor's
  owner review (findings and what to read, no recommendation, under the carve-out)
  and an outside-chat review. t03 and t06 merge through the go path.
- **Brake drill** on t02 (owner decision B8). The owner removes the STOP file before
  deciding, and the planner confirms `git status` shows it gone.
- **Clock offset** before each `task start` (owner decision B10), with the command
  in the agent defaults, noted in the hand-check file; an offset over one minute,
  or a header that cannot be read, stops the run for the owner.
- **By hand, until #203 and #204 are fixed,** each check noted with the task and time
  in `.sousbot/planner/hand-checks-0012.md`; on any hit the planner stops and brings
  it to the owner:
  - Before each `task decide` with `decided_by: advisor`: the report is the saved
    file under the run folder's `advisor/` folder and its first line is not a
    model-switch warning. No advisor-labelled `owner` question and no
    advisor-labelled fix on a stopped task is recorded.
  - On each answer the owner gives to an owner question: `decided_by: owner`.
  - On each reviewer handoff that is not `done`: the planner reads its findings
    before any ruling; a finding against an advisor decision goes to the owner with
    both views. Any non-zero `advisor_decision`, negative included, counts as a
    disagreement.
  - Before each `task post-review`: the PR changes none of the advisor's three files
    and the report's first line is not a model warning. A second owner review on a
    task is saved under a name that includes the head. A carve-out report that
    carries a recommendation twice is not posted; the task waits for the owner with
    both reports.
  - If the owner reverses or upholds an advisor decision, the planner says so in a PR
    comment.
  - Before the owner merges a go task that stopped for a missing Codex review: the
    planner reports CI, Codex's state and whether the head's tree equals the reviewed
    tree, on the PR's current head.
- **Each restart while a task waits for Codex,** in this brief's run and brief
  0013's: on each `sousbot task start` or `sousbot task decide` that continues a
  task at `pr_open`, and after each time the machine was off or asleep during such a
  wait, the planner notes the task, the time and the line the command printed, if
  any, in the hand-check file (real-use item 1's evidence). When a task stops for a
  failed Codex review, the planner also notes the `updated_at` of Codex's comment.
- **Each `sousbot review` run, from t01's merge on,** in this brief's run and brief
  0013's: the planner notes the run, its exit code and any refusal in the
  hand-check file (real-use item 4's evidence).
- **One-way calls** in `.sousbot/planner/one-way-calls-0012.md`, by the rule in the
  owner decision on 3b. Both files are copied into the close-out checkpoint folder
  and cited in the report.
- **The first PR that t04's code opens (t05's).** The planner reads the run log.
  Passes if the PR opened on the first try with no `pr_create_failed` record. Fails
  if there is a record whose `status` is a 2xx number, or whose `error` says the
  output could not be parsed, although GitHub created the PR: the new parse misread
  a success. The planner then reports what `gh` printed, files a `proposed` issue,
  and the owner decides whether t05 goes on. A record with another status and a
  retry that worked is the retry doing its job; the planner reports it and the
  check moves to the next PR.
- **The first real failed PR creation after t04:** the planner reads the
  `pr_create_failed` record. Passes if `status` is an HTTP status number, or
  `"unknown"` where `gh` printed no status line, and `error` is not empty. Fails if
  `status` is missing or `error` is empty. The planner reports the status and what
  `gh` printed; it is the evidence #163 lacked.
- **Map issue:** at the close-out the planner edits the "PR review" and "Merging"
  lines and lists each old and new line (decision 0056).
- **Brief 0011's real-use check** is this brief's run; the planner gathers its
  evidence for the close-out, where the owner judges brief 0011's box.
- The real-use check above, in this brief's run and brief 0013's.

### Tasks
See [0012-tasks.json](0012-tasks.json).
