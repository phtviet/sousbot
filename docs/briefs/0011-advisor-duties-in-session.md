Status: Done | Version: 0.1.29 | Task PRs: #181, #182, #183, #184, #185, #186 | Real use: pending owner confirmation

# Brief 0011: The advisor's remaining duties in the planner session

## Owner summary

### Problem
Since brief 0010 the owner's advisor is a fresh subagent in the planner session. It
gives merge verdicts on some stop tasks and reviews the planner's checkpoints, but two
duties still sit with a separate advisor chat: answering TECHNICAL questions and
ruling on brakes. Its answers reach the planner only when the owner relays them
(decision 0070), so a TECHNICAL question still stops the owner, and the owner carries
text between two chats. The owner's notes for this brief (map issue, 2026-12-18) end
the relay after this brief.

Four smaller faults found in brief 0010 also sit on this path:
- `sousbot task decide` silently drops text a decision type does not read. In brief
  0010 four triage rulings never reached their fixers, and one cost a fix round
  (#176).
- A missing Codex review on a stop task becomes a `hold` that stands on that head,
  so a Codex outage moves the merge to the owner (#177).
- `advisor-merge` reads a possibly stale task list, can record the owner's manual
  merge as an advisor merge, and builds the PR's `Blast radius:` from the last handoff
  only (#172).
- `sousbot task advise` records a verdict on any stopped task, including ones the
  advisor may not merge.

### Outcome
- The advisor decides TECHNICAL interview questions in its checkpoint review. A round
  with no BUSINESS question does not stop for the owner. The approval summary lists
  what still needs the owner, then each technical decision the advisor made, with its
  reason and the option it rejected; the owner can overturn any at approval.
- On questions that go to the owner, the owner sees one recommendation, written by
  the advisor; where the advisor and the planner disagree, both views with their
  reasons and no default.
- During a build the advisor decides reversible TECHNICAL questions that would have
  gone to the owner, within read-only limits. Each decision is in the run log and on
  the PR, the runner's Codex reviewer sees it and can flag disagreement, and a
  disagreement goes to the owner with both views.
- On a brake the advisor recommends; the owner decides.
- The advisor reviews each stop task the owner merges (findings, what to read, then a
  merge recommendation), with no recommendation on a PR that changes the advisor's own
  powers and no review of its own files.
- The relay ends: the charter's Rulings bullet loses its relay sentences, and
  `Decided by: advisor` records the advisor's durable decisions.
- `task decide` refuses any field a decision type does not use; the runner requests a
  Codex review once when one is missing; #172's fixes land before any advisor-path
  merge.

### Real-use check
Real-use check: brief 0012's run, gathered by the planner, judged by the owner. Items
3 and 5 carry to the first brief that exercises them if brief 0012 does not.
1. **Interview.** Every TECHNICAL interview question was decided in the advisor's
   checkpoint review and appears in the brief's "Advisor decisions" with its reason
   and rejected option; a round with no BUSINESS question did not stop for the owner;
   the approval summary listed what still needed the owner, then each technical
   decision the advisor made, with its reason and the option it rejected; Codex's
   plan-review prompt named the "Advisor decisions" section. Fails if the advisor
   decided a BUSINESS, guard, charter or one-way question, or a disagreement reached
   the owner without both views.
2. **Owner-held stop tasks.** Evidence: the saved `advisor/<task>-owner-review.md`
   files and the PRs. Each owner-held stop task has a review in the order findings,
   what to read, recommendation, saved in the run folder and posted on the PR by the
   planner as a verbatim copy through the runner command. Fails if one is missing,
   out of order, differs from the saved file (apart from the runner's home-folder
   scrub), has a recommendation on a PR under the carve-out, or has a recorded
   verdict. A task that changes the advisor's own files
   (`docs/advisor.md`, `docs/advisor-notes.md`, `agents/advisor.md`) is exempt: it
   passes with no advisor review and fails if it has one; the owner's outside-chat
   review of it is the owner's own check.
3. **Build questions.** Evidence: the run log, the PRs and the saved reviewer
   prompts. Each advisor build-time decision is in the run log and on the PR (or, with
   no PR, in the run log); each reviewer prompt after it lists it; any finding with
   `advisor_decision` above 0 reached the owner with both views; each build question
   has a `planner_view` run-log record made before the advisor started, whose SHA-256
   matches the saved planner view, and each one whose planner view differs from the
   advisor's answer reached the owner with both views; each irreversible technical
   question reached the owner with what cannot be undone; each question whose answer
   would accept or defer a finding from the runner's Codex reviewer or from Codex on GitHub reached the owner with the
   advisor's recommendation. Fails on any decision missing from those places, or any
   of those reaching the owner otherwise or not at all.
4. **Brakes, by drill.** Once in brief 0012, the owner puts a STOP file in the repo
   during a run. Evidence: the run log's brake record and the saved
   `advisor/<task>-q<n>.md` for that brake. Passes if the owner gets the advisor's
   recommendation and decides, and the advisor does not act. Fails otherwise. The
   owner removes the STOP file
   before deciding, and the planner confirms `git status` shows it gone. This item
   does not carry.
5. **Missing Codex review.** Evidence: the run log's request records and the PR's
   comment history. If a stop task had none, one request per head was recorded and the
   wait ended within 30 minutes of it. Fails on a second request on a head, a wait
   longer than 30 minutes after the request, a stop for "no Codex review after a
   request" while Codex completed a review of that head within the limit (the
   runner misread it), or a runner or advisor-path merge of a stop task with no Codex
   review (the owner may still merge one after the limit).
6. **No relay.** Fails only if the owner took a routine report or question to an
   outside chat because the session did not give the owner what was needed; the owner
   comments any such case on brief 0012's close-out PR. Planned second opinions do not
   fail it: PRs under the carve-out, changes to the advisor's own files, and the audit
   of the first advisor-path merges. The owner's outside-chat minutes are recorded in
   the report either way.
7. **Report.** Evidence: the close-out report against the run log and the brief's
   "Advisor decisions". It lists every advisor decision with its reason and rejected
   option in plain words. Fails on any decision missing.

Passes when every item brief 0012 exercises holds and none fails. Items 3 and 5 that
brief 0012 does not exercise carry to the first brief that does; the box stays
unticked until both have been checked once.

This brief's own run is evidence for brief 0010's real-use items 3 (checkpoint
reviews) and 4 (takeover), not for this check: its owner-held tasks are reviewed by
the owner's outside chat (owner decision B1), since the new advisor mode ships only
with task t06.

### Serious harm
1. The advisor decides what it must pass on: a BUSINESS question, a guard or charter
   change, a one-way door, an irreversible technical question, an accept or defer of
   an outside reviewer's finding, or a brake beyond a recommendation.
2. A disagreement (planner and advisor, or a reviewer and an advisor decision)
   decided without the owner.
3. An advisor decision missing from the run log, the PR, the brief or the close-out
   report.
4. Text the owner or planner wrote in a decision dropped without an error.
5. The advisor reading outside its limits (planner notes, interview transcripts, other
   checkpoints, secrets, other tasks' run files) or writing anything beyond its
   verdict comments and `task advise` records; or a posted copy of an advisor review
   that differs from the saved report.
6. A merge recommendation on a PR under the carve-out, or any advisor review of a
   change to its own files.
7. A stop task merged without a Codex review because of the new request path, or an
   advisor merge recorded for a merge the owner made (#172).
8. Brief 0010's harms 1 to 7 still hold.

Threat model: honest mistakes (AGENTS.md review guidelines). Every comment and merge
comes from the owner's account. The code checks what it can (R5, R7, R9 to R13);
that the advisor stays inside its read limits and that the planner sends the right
questions to the owner rest on the agent file and skills. A bypass that needs unusual
flags, syntax or command sequences, or an agent dropping a field on purpose, rates P2
or lower.

### Owner decisions
Answered by the owner on 2026-12-20 (brief start) and 2026-12-21 (rounds 1 and 2,
and the approval) at this brief's interview. At approval the owner also confirmed
decision 0087 and VISION non-goal 3's wording, accepted the review fixes to real-use
items 2, 4 and 5, and confirmed that only an advisor accept or defer of a Codex
finding goes to the owner, while a decision to fix stays with the advisor.

- **Effort** is set to high for this session; auto mode is on.
- **Brief 0010's real-use item 1 passes.** During this brief's start checkpoint the
  owner ran `/tasks` and the advisor's row showed Fable 5.2. The setting was confirmed
  from the settings key: the planner read `switchModelsOnFlag: false` in the owner's
  user Claude Code settings file, with the owner's OK, on 2026-12-20, and the Claude
  Code docs say `false` is the same as "Ask each time". Brief 0010's item 1 is reworded
  to name both routes: `/config` "Ask each time", or the desktop app's "Switch models
  when a message is flagged" toggle set to off. Decision record 0088.
- **Proposed issues at this brief's start.** #176 is folded. #172 is folded while the
  brief stays at six tasks or fewer; otherwise it is the first task of the next brief.
  #169 is kept for first-app readiness. #177 is folded (below). None dropped.
- **#177: option C, as amended.** When a stop task's Codex review on the current head
  is missing, failed or timed out, a `@codex review` request is posted and the runner
  waits up to a limit before the advisor's review; if Codex still has not reviewed by
  the limit, the task waits for the owner. One verdict per head stays. In round 2 the
  owner agreed that **the runner posts the request in its merge step** (R7), which
  changes the owner's round-1 wording ("the planner posts"). The limit is 30 minutes
  after the request. The map issue's line "The main agent reads it, does not trigger
  it" is edited when t03 merges, or at this brief's close-out, since that is when the
  runner starts posting the request; not in the planning PR. Decision record 0086.
- **Note d: decision 0082 stays.** The owner is asked again at the start of brief
  0013, with the counts from briefs 0011 and 0012.
- **Owner notes a to c (map issue, 2026-12-18):**
  - a. The advisor answers TECHNICAL interview questions. A round with no BUSINESS
    question does not stop for the owner. The approval summary lists what still needs
    the owner, then each technical decision the advisor made, with its reason and the
    option it rejected; the owner can overturn any of them at approval. Questions that
    change a guard, the charter or a one-way door go to the owner whatever their
    label, and the advisor treats a question as BUSINESS when unsure.
  - b. On questions that go to the owner, the owner sees one recommendation, written
    by the advisor. Where the advisor and the planner disagree, both views with their
    reasons, with no default.
  - c. The owner relays nothing after this brief. The charter's Rulings bullet loses
    its relay sentences. A second opinion the owner gets from an outside chat is not a
    ruling; what the owner says afterwards is the owner's own decision.
- **Q1 A, brakes.** On a brake the advisor recommends one action from those the
  runner allows for it; the owner decides. The advisor does not review a secret brake.
- **Q2 (b), owner-held stop tasks.** The advisor reviews each stop task the owner
  merges, in this order: findings, what the owner should read themselves, the merge
  recommendation last. Carve-out (Q6 (b), wide): on a PR that changes what the advisor
  may do, read or write, its inputs, a merge rule it acts under, or a check on the
  advisor's decisions or the records of them, it gives findings and what to read, with
  no merge recommendation. A task that changes the advisor's own files
  (`docs/advisor.md`, `docs/advisor-notes.md`, `agents/advisor.md`) gets no advisor
  review. The owner takes PRs under the carve-out and the advisor's own files to an
  outside chat.
- **Q3 B, build-time technical questions, with the owner's limits:**
  - The advisor's read access widens only to that task's run folder and working copy,
    read-only. It still reads no planner notes, interview transcripts or other
    checkpoints.
  - It decides only TECHNICAL questions that are reversible. A technical question that
    cannot be undone still comes to the owner, with the advisor's recommendation, its
    reason, the risk and a plain statement of what cannot be undone. Anything that
    changes a guard or the charter, and any BUSINESS question, comes to the owner as
    today. It treats a question as BUSINESS when unsure.
  - Each build-time decision is recorded in the run log and on the PR. The owner can
    reverse any of them.
  - If the advisor and the planner differ, the question comes to the owner with both
    views.
  - The close-out report covers every advisor decision, reversible or not, with the
    reason and the option it rejected, in plain words.
- **Addition 2.** The runner's Codex reviewer is given the advisor's build-time
  decisions for that task and asked to flag any it disagrees with. A disagreement
  comes to the owner with both views. This is task t04 (R9 to R12).
- **Q4 A.** The advisor's durable decisions are recorded with a new value,
  `Decided by: advisor`, replacing decision 0070's `agent default` for them. The brief
  gains an "Advisor decisions" section after "Owner decisions"; an overturned one
  moves to Owner decisions. Decision record 0085.
- **T5.** Codex's plan review at approval checks each advisor decision; its prompt is
  given the brief's "Advisor decisions" section by name. A Codex finding against an
  advisor decision goes to the owner with both views, at any priority (overriding
  `skills/planner/review.md`'s default of a disputed technical P2 or lower to the
  planner's side).
- **Q5 (b).** The planner posts a verbatim copy of each owner-held review on the PR
  through a runner command, with the runner's home-folder scrub (R5).
- **Q7 (b).** An advisor answer that would accept or defer a finding from the
  runner's Codex reviewer or from Codex on GitHub comes to the owner with the
  advisor's recommendation.
- **B1.** This brief's own owner-held PRs are reviewed by the owner's outside chat;
  the planner does not start the released advisor on them. The new review mode needs
  t06's agent file, which is installed only after the plugin update at this brief's
  close-out.
- **Q9 (a).** t04 (advisor decisions recorded and checked) is marked "loosens a guard:
  yes" and the owner merges it. Nothing in this brief merges through the advisor; brief
  0010's real-use item 2 waits for a later brief.
- **#176 requirement.** No text the owner or the planner writes in a decision can be
  dropped without an error, with a test for each decision type.
- **Size.** Six tasks. Above six, #172 moves to the next brief as its first task.
  At approval (2026-12-21) the owner kept t04 whole, with one condition: if t04's
  reviewer still raises a P1 after the first fix round, the planner stops and tells
  the owner before starting another round, so t04 can be split then rather than use
  up the fix rounds. Task ids follow the run order: the interview's tasks 4
  (charter, agent, handbook), 5 (skills) and 6 (advisor decisions recorded and
  checked) are t06, t05 and t04.
- **Before merging the planning PR (2026-12-21), after the outside chat's read:**
  the advisor must not see the planner's view before it answers a build question.
  The planner writes its view first, keeps it outside the folder the advisor is
  given, and records its SHA-256 in the run log before starting the advisor. The
  build-question folder holds the question, the evidence copies and that task's
  state and run-log entries only. After the advisor answers, the planner compares the
  two, and a difference comes to the owner with both views (R5, R14, R15).
- **Accepted as recommended (round 2): T6, T8, T9, T10** (the field rules, task t04,
  the task list and order, the two new advisor input lines and the report field).
- **The real-use check and serious-harm list** above are the owner's, confirmed on
  2026-12-21 with three changes to the real-use check (items 1, 4 and 6).
- **Decided at brief 0010's close-out (2026-12-20), for this planning PR:** brief
  0008's real-use part 2 was met on brief 0010's run (decision record 0087 and brief
  0008's Status); VISION non-goal 3 reads "Agents propose changes to the framework. A
  person merges them, or the runner does on a verdict the owner's advisor recorded
  under the written charter."

### Advisor decisions
None: the advisor's TECHNICAL powers start with brief 0012.

### Agent defaults
Chosen by the planner, not the owner; the owner approves them with the brief and may
change any of them.
- **Command names (R5):** `sousbot task post-review <id> <file>` and `sousbot task
  planner-view <id> <file>`.
- **Field names (R9, R10):** `decided_by`, `advisor_reason`, `advisor_rejected`,
  `advisor_report`; on findings, `advisor_decision` (0 for none).
- **Folder names (R14, R15):** `.sousbot/planner/build-questions/<task>-q<n>/` for
  the advisor's input; the planner's view at
  `.sousbot/planner/planner-views/<task>-q<n>.md`, outside it; the planner saves the
  advisor's answers at
  `<run folder>/advisor/<task>-q<n>.md` and owner-held reviews at
  `<run folder>/advisor/<task>-owner-review.md`.
- **Report field (R12):** "Owner's relay minutes" becomes "Owner's outside-chat
  minutes".
- **Go tasks without a Codex review** keep merging as today (R7 covers stop tasks
  only); a suggested follow-up.
- **This brief's close-out** also carries three points where the advisor notes
  (version 5) trail brief 0010's report, named in the close-out checkpoint for the
  advisor: (1) the `@codex review` on #173 was posted by the planner with the owner's
  OK, asked 11 minutes after the PR opened and posted 60 minutes after; (2) #176's
  open item: only a triage fix lost `reason`, an owner fix passed it; (3) restore the
  version 4 line that #175's one-way wording no longer names "public interfaces".
  The forced-model check's record (`.sousbot/planner/forced-model-check-0011.md`,
  passed 2026-12-20) is copied into `docs/reports/0011.md`.
- **Worker-run budget 24:** 4 per task.
- **Versions:** the planning PR is 0.1.23 and the tasks 0.1.24 to 0.1.29, in run
  order.

### Not in scope
- An advisor-path merge in this brief (Q9 (a)).
- The new advisor review mode during this brief's build (B1).
- Any change to the go-task merge rule, including merging without a Codex review.
- An advisor GitHub account; the advisor posting owner-held reviews itself.
- #169 and any other open issue.
- Whether Codex reads AGENTS.md's "Review guidelines" (OpenAI's docs name a
  `## Code Review Rules` section); a suggested follow-up.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this.

### Required behavior

**Advisor-merge fixes and the review-post command (t01)**

1. **Fetch first (#172 finding 1).** `sousbot task advisor-merge` runs
   `git fetch origin main` before reading the approved task list from `origin/main`
   (`src/sousbot/advise.py`), and refuses, posting nothing, if the fetch fails.
2. **Recovery checks the merge message (#172 finding 2).** When the PR is already
   merged, recovery writes an `advisor_merge` record only when the merge commit's
   message (read from GitHub's commit for `merge_commit_sha`) contains "Merged by the
   runner on the advisor's verdict". Otherwise it records nothing and prints that the
   PR was merged outside the advisor path.
3. **Whole-branch Blast radius (#172 finding 3).** The PR description's `Blast
   radius:` line (`src/sousbot/prbody.py`) is built from every maker handoff on the
   branch (builder and each fixer), de-duplicated in first-seen order, not only the
   last.
4. **`task advise` refuses ineligible tasks.** `sousbot task advise` refuses (exit 1,
   nothing written) a verdict on a task whose approved entry in the task list on
   `origin/main`, read after its own `git fetch origin main` as in R1 (refusing if the
   fetch fails), is not level stop with `loosens_guard`
   false, that has a one-way handoff in any round, or whose PR changes
   `docs/advisor.md`, `docs/advisor-notes.md` or `agents/advisor.md` (the same three
   checks `advisor-merge` makes). The refusal names each failed check.
5. **`sousbot task post-review <id> <file>`.** Posts the file's text as one PR
   comment on the task's PR, byte for byte apart from the runner's home-folder scrub
   (`src/sousbot/github.py`), under a fixed first line: "Advisor review for the owner
   (no verdict), posted by the planner as a verbatim copy". It refuses, posting
   nothing, when the task has no PR, the file is missing or empty, or the file is not
   under the run folder's `advisor/` folder. It appends an `advisor_review_posted`
   run-log record with the task, PR, file name and the file's SHA-256. It records no
   verdict.
   **`sousbot task planner-view <id> <file>`** appends a `planner_view` run-log record
   with the task, the file name, the file's SHA-256 and the time. It refuses, writing
   nothing, when the file is missing or empty, or is not under
   `.sousbot/planner/planner-views/`. It reads nothing else and posts nothing.

**Decision fields (t02, #176)**

6. **Every decision field is used or refused.** `sousbot task decide` refuses, writing
   nothing, any field a decision type does not use, naming the field, and a field of
   the wrong type. Allowed fields:

   | Decision | Allowed fields |
   |---|---|
   | triage `fix` | `findings`, `ruling`, `later`; `reason` only when findings are deferred on a Codex triage (posted on each thread) |
   | `accept` | `later`; `reason` only on a Codex triage (posted on each thread), required there |
   | `retry` | `ruling` (required), `later` |
   | `stop` | `reason` (required), `later` |
   | `owner` (question) | `question`, `options`, `recommended`, `later` |
   | owner fix (task stopped at `pr_open`) | `changes`, `ruling`; inside each `changes` item: `title`, `body`, `file`, `line` |

   Every decision also carries `decision`. Both kinds of fix take their guidance from
   `ruling`: an owner fix's guidance moves from `reason` to `ruling` and reaches the
   fixer's prompt. Unknown keys inside a `changes` item are refused.
   `skills/planner/SKILL.md` names the fields for each type, and says a ruling that
   prescribes how to fix quotes the contract line the fix must satisfy.

**Codex request (t03, #177)**

7. **One request per head, for stop tasks.** In the runner's merge step
   (`src/sousbot/merge.py`), when a stop task's Codex review on the current head is
   absent, failed or timed out, the runner posts the comment `@codex review` once for
   that head, appends a `codex_request` run-log record (task, PR, head, time) and keeps
   waiting instead of stopping. A head with a `codex_request` record never gets a
   second one.
8. **The request's clock (`src/sousbot/codex_review.py`).** While a request is pending
   on the head, the wait is measured from the request's time, not the push; a Codex
   marker counts when its `commit_sha` is the head and its last-updated time is after
   the request (Codex edits its summary comment in place); review comments and
   reactions count when created after the request; an earlier `failed` or timed-out
   state on that head is ignored. The filter applies only to evidence that a review
   started or completed: unresolved Codex findings on the head from before the request
   still count until settled, as today (`codex_review.py:65-74`), so a later clean
   result cannot hide an earlier P1. A clean review then lets the task stop as today
   ("ready for your review", with Codex reviewed); findings go to triage as today. A
   new `failed` marker after the request stops the task for the owner at once, with
   "Codex review failed after a request" in its reason. With no review 30 minutes
   after the request, the task stops for the owner with "no Codex review after a
   request" in its reason. Go tasks are unchanged.

**Advisor decisions recorded and checked (t04)**

9. **Advisor decision fields.** A decision may carry `decided_by` (`planner`,
   `advisor` or `owner`; default `planner`; any other value is refused). With
   `decided_by: advisor` it must carry non-empty `advisor_reason`, `advisor_rejected`
   (the option it rejected) and `advisor_report` (the saved report's path); without
   it, any `advisor_*` field is refused, so advisor text cannot be recorded as the
   planner's. R6's per-type lists gain these four fields. `decided_by: advisor` is
   refused on `accept`, and on a triage `fix` that defers Codex findings (Q7 (b): those
   go to the owner). The run log's `decision` record holds the decision's text fields,
   `decided_by`, and for an advisor decision its reason, rejected option and report
   path.
10. **The reviewer sees advisor decisions.** The reviewer's prompt
    (`src/sousbot/prompts.py`) gains "Advisor decisions on this task": each advisor
    decision so far, numbered from 1, with its text, reason and rejected option, and
    the instruction to report a finding with `advisor_decision` set to N, at any
    priority, when it disagrees with decision N. Each finding in the worker output
    schema (`src/sousbot/schemas/worker-output.v1.json`) and the handoff schema gains
    a required integer `advisor_decision`, 0 meaning none. A number that names no
    decision is kept and treated as a disagreement; it never fails the handoff. Each
    reviewer prompt is saved in the run folder as
    `workers/<task>-reviewer-NN.prompt.md`.
11. **A disagreement goes to the owner.** `sousbot task decide` refuses every decision
    but `owner` and `stop` on a triage that holds a finding with `advisor_decision`
    above 0, whoever decides, until an `owner` question has been recorded on that
    triage; after it, the owner's answer is recorded as `fix`, `accept` or `stop` as
    today.
12. **Advisor decisions reach the PR and the report.** When the task has a PR,
    `sousbot task decide` posts a PR comment with an advisor decision's text, reason
    and rejected option (not the report's path), through the home-folder scrub,
    before it records the decision; if the comment fails, it refuses with nothing
    recorded, so the planner retries the same decision. The PR description gains an
    "Advisor decisions" section rebuilt at each push. The close-out report's template
    (`src/sousbot/report.py`) gains a section listing every advisor decision with its
    reason and rejected option, read from the run log, and "Owner's relay minutes"
    becomes "Owner's outside-chat minutes".

**The planner's skills and the plan-review prompt (t05)**

13. **Interview and approval (notes a and b, Q4 A, T5).**
    - `skills/interview/SKILL.md`: TECHNICAL interview questions are decided by the
      advisor in its checkpoint review and recorded under the brief's "Advisor
      decisions"; a round with no BUSINESS question does not stop for the owner;
      durable advisor decisions use `Decided by: advisor`. For a BUSINESS question
      that takes a recommendation, the owner sees the advisor's; the planner's blind
      pick stays in its verdict section; where they differ, both views with no
      default. Options-first questions (decision 0082) carry no pick from either
      until the owner answers. A question that changes a guard, the charter or a
      one-way door goes to the owner whatever its label.
    - `skills/to-brief/SKILL.md`: the template gains `### Advisor decisions` after
      `### Owner decisions`, each with its reason and rejected option.
    - `skills/planner/start.md`: the approval summary lists what still needs the
      owner, then each advisor decision with its reason and rejected option.
    - `skills/planner/review.md`: the advisor decides TECHNICAL interview questions;
      a Codex plan-review finding against an advisor decision goes to the owner with
      both views at any priority; build questions go to the advisor under
      `advisor.md`.
    - `src/sousbot/review.py`: the plan-review prompt asks Codex to check each entry in
      the brief's "Advisor decisions" section, by name.
    - `tests/test_decisions.py` accepts `Decided by: advisor`, with a `Source:` that
      names a brief's Advisor decisions or a planning or change-course PR.
14. **Build questions in the planner's flow (Q3 B, Q7 (b), addition 2).**
    `skills/planner/SKILL.md`: the relay paragraph is replaced. A reversible TECHNICAL
    question that would go to the owner goes to the advisor (R15). The advisor must
    not see the planner's view before it answers: the planner first writes its own
    answer at `.sousbot/planner/planner-views/<task>-q<n>.md`, outside the folder the
    advisor is given, and records its SHA-256 with `sousbot task planner-view` (R5)
    before starting the advisor. After the advisor answers, the planner compares the
    two; a difference goes to the owner with both views. Otherwise the planner records
    the answer with `sousbot task decide` and `decided_by: advisor`. It goes to the
    owner instead, with the advisor's recommendation, when it is BUSINESS or unsure,
    changes a guard, the charter or a one-way door, cannot be undone (with a plain
    statement of what cannot be undone), or would accept or defer a finding from the
    runner's Codex reviewer or from Codex on GitHub. A
    triage holding a finding with `advisor_decision` above 0 goes to the owner with
    both views. The owner reverses a build-time decision before the merge through an
    owner fix round or the answer to the pending question, and after the merge
    through change course or a new task. On a brake other than `secret`, the planner
    builds the build-question folder with the brake's record and the actions the
    runner allows, starts the `build question` line, saves the answer at
    `<run folder>/advisor/<task>-q<n>.md` and shows the recommendation to the owner
    before the owner decides; on a `secret` brake it does not start the advisor.
    `skills/planner/closeout.md`: the report lists every advisor decision with its
    reason and rejected option in plain words. If `skills/planner/SKILL.md` nears its
    150-line limit, the build-question and brake flow lives in a new
    `skills/planner/build-questions.md` with a pointer, rather than trimming existing
    rules.

**The charter, the advisor agent and the handbook (t06)**

15. **Two new input lines.** `agents/advisor.md` accepts five lines:
    - `stop-task review: PR <n>, task <id>`, `checkpoint review: <folder>` and
      `close-out review: <folder>`, as today;
    - `owner review: PR <n>, task <id>`: findings, what the owner should read, then a
      merge recommendation, except under the carve-out (findings and what to read
      only). It posts nothing and never runs `sousbot task advise`;
    - `build question: <folder>`: the folder is
      `.sousbot/planner/build-questions/<task>-q<n>/` and holds only the question,
      copies of its evidence, and that task's entries copied from `state.json` and the
      run log. The advisor may also read that task's files in the run folder
      (`handoffs/<task>-*`, `decisions/<task>-*`, `workers/<task>-*`) and the task's
      worktree, with Read, Grep and Glob only, running no command there. It never
      reads `.sousbot/planner/planner-views/` or any other planner file. It
      returns a decision with its reason and rejected option, or, for a question it
      may not decide, a recommendation. For a brake it returns one recommendation and
      decides nothing; it refuses a folder whose brake is `secret`.
16. **The charter (AGENTS.md).** "The advisor may" adds: decide TECHNICAL interview
    questions in its checkpoint review; decide reversible TECHNICAL build questions
    under the limits in the owner decisions; recommend on brakes other than a secret
    brake; review stop tasks the owner merges, with the carve-out. The sentence that
    the advisor chat keeps technical answers and brake rulings until brief 0011 is
    deleted. The Rulings bullet loses its relay sentences and reads that the advisor's
    durable decisions become decision records only through a planning or
    change-course docs PR, as `Decided by: advisor`; the sentence on report notes and
    continuity notes stays. "It keeps `docs/advisor-notes.md`" stays; "the advisor
    chat reads them" is deleted.
17. **The handbook and notes.** `docs/advisor.md` quotes the new charter word for
    word, adds sections for owner reviews, build questions and brakes, and drops "The
    advisor chat until brief 0011". Its Checkpoint review section says the advisor
    returns, for each TECHNICAL interview question, a decision with its reason and
    rejected option; writes the one recommendation on each BUSINESS question that
    takes one (note b); treats a question as BUSINESS when unsure; and passes guard,
    charter and one-way questions to the owner. Its Summaries section says the
    approval summary lists what still needs the owner, then each advisor decision
    with its reason and rejected option. `docs/advisor-notes.md`'s model-switch line
    names both routes (Q0). `skills/planner/advisor.md` says how the planner starts
    each new line, saves each report unchanged (R5's file for owner reviews), posts
    owner reviews with `sousbot task post-review`, never starts the advisor on its own
    files, and checks that a report under the carve-out has no recommendation.

**Planning PR (not a task)**

18. This brief and its task list; decision records 0085 (the advisor's duties in the
    session, including the new `Decided by: advisor` value for later records; itself
    `Decided by: owner`, since `tests/test_decisions.py` accepts `advisor` only after
    t05; supersedes 0070), 0086 (the runner's Codex request), 0087 (brief 0008's
    real-use part 2 met) and 0088 (brief 0010's real-use item 1 judged from the
    settings key), with 0070 marked superseded; brief 0008's
    Status; brief 0010's item 1 wording and Status; VISION non-goal 3; CONTEXT.md
    ("advisor" updated, "advisor chat" marked ended, "advisor decision" added); version
    0.1.23 with a CHANGELOG entry. #172, #176 and #177 get a comment linking this
    brief.

### Chosen design
- **Refuse, not pass on (R6):** a refusal is loud and testable; passing every field on
  would put planner notes into worker prompts where they were never meant to go. One
  guidance field for both fixes removes the difference that caused #176.
- **The runner posts the Codex request (R7):** the same account posts either way;
  code is testable and needs no planner attention. The new clock (R8) is needed
  because the runner's 30-minute limit runs from the push.
- **A structured disagreement field (R10, R11)** over matching a finding's title: a
  required integer cannot be misspelt, and 0 keeps the shared schema valid for every
  worker role. The refusal covers every decider, since the planner, not the advisor,
  normally triages reviewer findings.
- **Owner reviews posted by the planner (R5)** over the advisor posting: the runner's
  scrub applies, and the advisor's GitHub writes stay as they are.
- **Build questions with the planner's view written first and kept apart (R5, R14,
  R15):** the advisor reads fixed inputs that do not include the planner's view, so
  its answer is independent; the view's SHA-256 in the run log, recorded before the
  advisor starts, shows the planner did not change its view afterwards; a difference
  is visible. (Owner's change before merging the planning PR.)
- **t04 separate from t02:** together about fifteen files across two concerns.

### Constraints for the future
- No text in a decision is dropped without an error.
- An advisor decision is always in the run log, on the PR when one exists, and in the
  close-out report, with its reason and rejected option.
- A disagreement with an advisor decision always reaches the owner with both views.
- The advisor never decides BUSINESS, guard, charter, one-way or irreversible
  questions, never acts on a brake, and gives no review of its own files.
- One verdict per head; one Codex request per head.

### Tests (red/green, offline)
- **R1 to R4:** `tests/test_advisor_merge.py`: a task list changed on the remote after
  the last fetch is the one checked; a failed fetch refuses with nothing posted; an
  attempt record followed by a manual merge with another message records nothing and
  prints the outside-path line; a matching message completes the record.
  `tests/test_pr_step.py`: a builder and a test-only fixer both appear in `Blast
  radius:`. `tests/test_advise.py`: each of R4's three checks refuses alone, writing
  nothing, and names the check; a task list changed on the remote after the last
  fetch is the one `task advise` checks; a failed fetch refuses.
- **R5:** `tests/test_advise.py`: the comment equals the fixed line plus the file's
  text with the home folder scrubbed; each refusal posts nothing; one
  `advisor_review_posted` record with the file's SHA-256. `task planner-view`
  appends one `planner_view` record with the file's SHA-256, and refuses a missing
  or empty file and a file outside `.sousbot/planner/planner-views/`, writing
  nothing.
- **R6:** a test per decision type showing a refused field (named in the error) and a
  delivered one; an owner fix's `ruling` in the fixer's prompt; an unknown key inside
  a `changes` item refused; `tests/test_plugin.py` pins the field names in
  `skills/planner/SKILL.md`.
- **R7, R8:** `tests/test_merge.py` and `tests/test_codex_review.py`: absent, failed
  and timed-out reviews each post one request and log one record; no second request
  on the same head; an edited marker updated after the request reads clean; an
  earlier `failed` marker is ignored after the request; a Codex P1 posted before a
  failed review still blocks after a request and a later clean marker; a new
  `failed` marker after the request stops at once with its reason; 30 minutes after
  the request with no review stops for the owner with the new reason; a go task with
  no review merges as before.
- **R9 to R12:** an advisor decision without `advisor_reason`, `advisor_rejected` or
  `advisor_report` is refused; an `advisor_*` field without `decided_by: advisor` is
  refused; an unknown `decided_by` value is refused; `decided_by: advisor` on
  `accept` and on a fix that defers Codex findings is refused; a failed PR comment
  refuses with nothing recorded; the run-log record holds the text fields; the
  reviewer prompt lists advisor decisions and is saved; a finding with
  `advisor_decision` 0 behaves as today; one above 0 blocks every decision but
  `owner` and `stop` until an owner question, then allows the answer; an unknown N
  is kept, not an invalid handoff; the PR comment carries text, reason and rejected
  option and no run-folder path; the PR body section is rebuilt at a push; the report
  template lists advisor decisions and names outside-chat minutes.
- **R13, R14:** `tests/test_plugin.py` and `tests/test_contracts.py` pin the new
  skill wording; `tests/test_review.py` shows the prompt names "Advisor decisions";
  `tests/test_decisions.py` accepts `advisor` and still refuses other values.
- **R14 (build questions and brakes):** `tests/test_plugin.py` pins, in the planner
  skill file that holds them, the planner's view written at
  `.sousbot/planner/planner-views/<task>-q<n>.md` outside the advisor's folder,
  `sousbot task planner-view` run before the advisor starts, the comparison after
  its answer, and the brake flow (folder, `build question` line, saved answer, no
  advisor on a `secret` brake).
- **R15 to R17:** `tests/test_plugin.py`: the agent names five input lines and the
  read limits, including that it never reads `.sousbot/planner/planner-views/`;
  `tests/test_advisor_doc.py`: the Checkpoint review and Summaries sections carry
  R17's four points; the charter quotes match, the relay
  sentences are gone from AGENTS.md and the handbook, the new sections exist.
- **R18:** `tests/test_decisions.py` passes on the new records and supersede pairs.

Manual checks (not tests):
- Every stop-task PR is merged by the owner, after the outside chat's review (B1);
  t02 merges through the go path.
- The map issue's Codex line is edited when t03 merges or at the close-out.
- **R8's reading of a repeated Codex review (unverified).** At the close-out of the
  first brief whose run log has a `codex_request` record on a head that already had a
  Codex marker, the planner reads that PR's comment history (the marker's created and
  updated times, reactions, review comments) and the run log. Passes if the runner's
  outcome (clean, findings, failed or no review) matches what Codex posted after the
  request. Fails if the runner stopped for "no Codex review after a request" while
  Codex had completed a review of that head within the limit, or read clean while a
  P0 or P1 was open. The planner reports it in that brief's report; a failure files a
  `proposed` issue.
- The real-use check above, in brief 0012's run.

### Tasks
See [0011-tasks.json](0011-tasks.json).
