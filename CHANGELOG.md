# Changelog

## 0.1.56 - 2027-01-02

- Close out brief 0014, the guards, merges first, delivered in 0.1.55: the brief report,
  the advisor's updated continuity notes and checklist item 17, which asks that the test
  of a rule fails when only that rule is taken out.

## 0.1.55 - 2027-01-01

- Clarify planner start checks, saved questions, hook execution, resumable stops,
  usage-limit waits and the condition for starting before real-use confirmation.
- Explain question background in the main chat, distinguish issue and comment
  approval checks, and give project status its own README heading.
- Check each wording requirement and removal of each start-check and saved-question
  rule, and cover brief names that mention another brief's number.

## 0.1.54 - 2027-01-01

- Refuse damaged or unreadable task state before fetching, posting or claiming a run.
- Raise on denied handoff, reviewer-prompt and hook listings, and check source listings
  against a documented exception list.
- Refuse brief numbers below the highest on main, name the next free number, and
  skip map-issue comments with missing or empty text.

## 0.1.53 - 2026-12-31

- Recognise usage limits from failed turns and read local reset times, rejecting
  ambiguous, skipped and stale times.
- Preserve committed work and wait for bounded retries across runner restarts,
  checking STOP files every five seconds and keeping worker-run counts accurate.
- Show saved waits in task wait and status, and name limits in checkpoint reviews.

## 0.1.52 - 2026-12-31

- Count only completed Codex status comments for the final commit as a review.
- Discover the latest review request on both merge routes and wait when a
  requested review reports findings whose full arrival cannot be established.
- Add deterministic review event orders and strengthen merge timing tests.

## 0.1.51 - 2026-12-31

- Workers ignore user settings and saved allow rules, disable account, web,
  plugin and image tools, and pass a fixed model and Windows sandbox kind.
- Use the same Windows sandbox kind for runner rechecks and worktree cleanup.
- Scrub joined user names from GitHub payload text while preserving names GitHub
  reads and keeping review copies on home-folder removal only.

## 0.1.50 - 2026-12-31

- Show merged tasks with their pull request and without stale local review details.
- Distinguish approved task lists on main from drafts on this computer, and show
  unfinished tasks from other briefs with the limits of the available evidence.
- Explain an empty waiting list, identify the project's own running copy, and use
  saved order to settle equal event times in the status view.

## 0.1.49 - 2026-12-31

- Plan brief 0014, the first half of the guards: the review of the final commit, what a
  worker is offered, waiting out a usage limit, and the repairs of `sousbot status`, with
  its task list and decision records 0110 to 0116.
- Put `src/sousbot/worker.py`, the file that starts the workers, on the stop list.
- Add the outside model's reading of the drafts to the planner's approval steps, as a
  trial until brief 0016 (#210).
- Record briefs 0009 and 0012 as confirmed in real use.
- Name the usage limit in the definition of "brake" in `CONTEXT.md`.

## 0.1.48 - 2026-12-30

- Close out brief 0013, project view and main chat, delivered in 0.1.47: the brief report,
  the advisor's updated continuity notes and checklist item 16, which asks for a test of
  the refused case wherever code reads a folder, a file or GitHub. The brief's worker-run
  budget is 32, as the owner decided during the run.
- Correct the numbers of the later briefs in brief 0013, CONTEXT.md, decision records
  0101 and 0102 and the advisor's notes. The owner split the guards into briefs 0014 and
  0015, so the brief that records and proves the owner's answers is now 0016.

## 0.1.47 - 2026-12-29

- Check advisor continuity notes for headings, non-empty sections and a version
  marker instead of fixed sentences. Keep home-folder path checks on both advisor
  documents and cover rewritten notes and missing structure (#201).

## 0.1.46 - 2026-12-29

- Add the owner-started `/sousbot:home` main chat for project status, saved
  questions and exploring ideas. Keep its files local, require approval of each
  GitHub note's text, title, place and label, and compare posts with their drafts.

## 0.1.45 - 2026-12-29

- Use the start check before planning a new brief and save the exact questions
  shown to the owner at each waiting checkpoint. Keep main-chat notes separate
  from owner decisions, name real-use boxes in close-out drafts, and drop a
  stopped or abandoned brief's pass along with its documented status change.

## 0.1.44 - 2026-12-29

- Report a saved questions folder that cannot be listed and refuse to save a new
  round when earlier open decisions cannot be checked. Keep open and due put-off
  decisions waiting after their task has merged, and show each task's run level
  when recorded.

## 0.1.43 - 2026-12-29

- Add a small task to brief 0013 (t07), before the planner's text. It reports a saved
  questions folder that cannot be listed, so that `sousbot status` never says that no
  question is open and `question save` does not skip its check for open ones; it keeps an
  open or due put-off decision under "Waiting for you" after its task has merged; and it
  shows the level a run raised. The versions of t04 to t06 move up by two.

## 0.1.42 - 2026-12-29

- Add read-only terminal project status and JSON output, including saved decisions,
  stopped tasks, open pull requests, real-use checks and the run's latest movement.
  Name unreadable evidence and preserve local information when GitHub is unavailable.

## 0.1.41 - 2026-12-28

- Check close-out, main CI, other briefs and real use before starting a brief.
  Save local passes, real-use exceptions and drop history; gate task starts on
  a passed check or existing task progress. Share read-only project readers.

## 0.1.40 - 2026-12-28

- Save owner question rounds locally with exact text, track each decision, and
  record checkpoints with no question. Add question save, show, close and none.

## 0.1.39 - 2026-12-28

- Plan brief 0013, project view and main chat (#179): the brief and its task list,
  decision records 0100 to 0109, and the glossary terms main chat, saved question and
  start check. The start check's code, the test that proves its gate and the main chat's
  text join the stop files before they are built. Brief 0012's status line now says that
  its real-use check is brief 0013's run.

## 0.1.38 - 2026-12-25

- Close out brief 0012, runner upkeep (#215, #216, #219, #220, #222 and #224,
  delivered in 0.1.37): the brief report `docs/reports/0012.md`, the brief's Done
  status, the advisor's continuity notes, and checkpoint review item 15: after a fix,
  every place that states the same rule must agree. Decision record 0097 now says
  when it takes effect. One test no longer requires a sentence that the advisor cut
  from its notes (the owner's one-time exception; #201).

## 0.1.37 - 2026-12-24

- Recover a first push whose answer was lost before pushing a newer task commit.
  Record each push with its own commit count, mark only the first as first, and
  use the recovery time for the recovered push (#152).

## 0.1.36 - 2026-12-24

- Read the task worktree's Ruff setting as TOML for builder, reviewer and fixer
  prompts. Missing, unreadable or invalid configuration leaves out the Ruff rule
  without blocking the worker (#151).

## 0.1.35 - 2026-12-24

- Retry task PR creation once after 60 seconds, checking for an existing PR after
  each failed POST. Record each failure with its HTTP status and error text,
  including responses whose headers or JSON body cannot be parsed (#163).

## 0.1.34 - 2026-12-24

- Replace freed process IDs in task start and wait tests with a simulated dead
  runner, avoiding Windows process ID reuse (#192). Keep real worker exit checks.

## 0.1.33 - 2026-12-24

- Request a missing, failed or timed-out Codex review for every task once per head.
  Recover requests from PR comments after interrupted writes or lost answers, and
  record the comment id, source and GitHub creation time (#189, #190, #195).
- Merge go tasks only after a clean Codex review. Missing or failed requested
  reviews stop with the PR link and CI and Codex notes.

## 0.1.32 - 2026-12-24

- Refuse reserved or duplicate checkpoint copy names without regard to case before
  writing any review evidence. Keep replacing ordinary evidence copies on reruns,
  including after a failed issue fetch (#155).

## 0.1.31 - 2026-12-24

- Plan brief 0012 (runner upkeep): the brief, its approved six-task list, and decision
  records 0089 to 0099. A task of any level gets one Codex review request per head and
  no go task merges without a Codex review (0090; supersedes 0025, 0067 and 0086). The
  advisor decides every technical question while planning (0092), and a fallback
  advisor runs when the advisor's model reaches its usage limit (0098).
- Stop saying in CONTEXT.md that the advisor chat reads the advisor notes (#194).

## 0.1.30 - 2026-12-22

- Close out brief 0011, the advisor's remaining duties in the planner session
  (#181 to #186, delivered in 0.1.29): the brief report `docs/reports/0011.md`, the
  brief's Done status, the advisor's continuity notes, and checkpoint review item
  14: an input kept from a reader must live outside what it may read. The owner's
  relay has ended; the advisor decides technical questions within the owner's
  limits and recommends on brakes; every decision is recorded, and build-time
  decisions are checked in code. One test, by the owner's exception:
  `tests/test_advisor_doc.py` no longer pins "advisor chat reads" in the notes header.

## 0.1.29 - 2026-12-21

- Extend the advisor charter, agent and handbook with technical decisions, owner
  reviews and brake recommendations, with fixed read limits and the carve-out.
- End the charter's owner relay and teach the planner to save and post owner
  reviews and preserve independent build-question answers.
- Document both model-switch settings routes.

## 0.1.28 - 2026-12-21

- Teach interview and planner skills the advisor's technical decisions, independent
  build-question flow, owner-only exceptions and brake recommendations.
- Name Advisor decisions in plan review and record durable advisor provenance.

## 0.1.27 - 2026-12-21

- Record advisor decisions with reasons and rejected options, publish them on task
  PRs, and include them in reviewer prompts and close-out reports.
- Require a decision reference on worker findings and send disagreements to the
  owner before allowing an answer. Save reviewer prompts as run evidence.

## 0.1.26 - 2026-12-21

- Request a missing, failed or timed-out Codex review once per head on stop tasks,
  recording the request in the run log and task state across resumed steps.
- Wait up to 30 minutes from the request, read edited markers and newer review
  evidence, and keep earlier unresolved findings blocking until settled. Stop for
  the owner on a new failure or when no review completes after the request.

## 0.1.25 - 2026-12-21

- Refuse unused or wrongly typed decision fields before writing, including unknown
  owner change keys. Require retry rulings and stop reasons, and limit triage reasons
  to accepting or deferring Codex findings.
- Pass owner fix guidance through `ruling`, and document each decision's fields in
  the CLI help and planner skill.

## 0.1.24 - 2026-12-21

- Fetch the approved task list before advisor verdicts and merges, share charter
  eligibility checks, and verify the merge commit message before recording recovery.
- Build the PR blast radius from every builder and fixer handoff in branch order.
- Add `task post-review` for verbatim owner reviews and `task planner-view` for
  saved planner views, with folder checks and SHA-256 evidence in the run log.

## 0.1.23 - 2026-12-21

- Plan brief 0011, the advisor's remaining duties in the planner session: brief and
  task list, decision records 0085 (the advisor's duties in the session, superseding
  0070), 0086 (the runner requests a missing Codex review), 0087 (brief 0008's
  real-use part 2 met) and 0088 (brief 0010's model check judged from the settings
  key), brief 0008's and brief 0010's Status lines, brief 0010's real-use item 1
  naming both routes to the model-switch setting, VISION non-goal 3, and CONTEXT.md
  ("advisor decision" added, "advisor" and "advisor chat" updated).

## 0.1.22 - 2026-12-20

- Close out brief 0010, the advisor in the planner session, delivered in 0.1.21
  (#168, #170, #171, #173, #174, #175): the business-question rule (decision 0082),
  recorded and voided advisor verdicts, the runner's advisor merge that re-checks
  every charter condition, the Fable advisor agent with the new charter and
  handbook, the planner's advisor flow, and a one-way door definition in the worker
  prompts. Adds the brief report `docs/reports/0010.md` and marks the brief done.
- Copy the advisor chat's final continuity notes into `docs/advisor-notes.md` as
  quoted data, after a naming check, then replace them with the in-session
  advisor's version 5 from its close-out review, and copy its report notes into
  the brief report.

## 0.1.21 - 2026-12-20

- Define a one-way door in builder, reviewer and fixer prompts as a change that is
  hard to undo once merged, with the owner's exact examples of two-way and one-way changes.

## 0.1.20 - 2026-12-20

- Teach the planner to start fresh advisor reviews with model checks, save reports
  unchanged, void warned verdicts and confirm the advisor model before merging.
- Add advisor checkpoint summaries and close-out notes copied as quoted data,
  replacing the old relay and PR-comment handoff for those reviews.

## 0.1.19 - 2026-12-19

- Add the Fable advisor agent for stop-task, checkpoint and close-out reviews.
  It posts stop-task verdicts and records them without merging or editing files.
- Replace the advisor charter and update its handbook for runner merges,
  checkpoint summaries and notes returned through the planner. Protect the new
  advisor paths and allow published authors' names when citing their works.

## 0.1.18 - 2026-12-19

- Test advisor-merge refusals for `loosens_guard` values `null`, `0` and `"false"`.
- Add `task advisor-merge` to recheck all eleven charter conditions against
  approved tasks on origin/main and the current PR head before posting or merging.
  Record attempts and confirmed merges, and recover interrupted merges without
  repeating the charter comment.
- Share merge checks with the existing runner path. Close-out attributes advisor
  merges only when the charter comment and runner merge record agree, and the
  report template takes advisor notes from the advisor's close-out report.

## 0.1.17 - 2026-12-19

- Read the optional task field `loosens_guard`, defaulting to true, and reject
  non-boolean values.
- Add `task advise` to record one advisor verdict per PR head with its git tree,
  and `task advisor-void` to record a void and post its reason on the PR.
  Verdict recording leaves the task stopped and does not post or merge.

## 0.1.16 - 2026-12-19

- Apply decision 0082 to planner and interview BUSINESS questions and plan reviews:
  give a recommendation with its reason and risk by default, keeping options first
  for one-way doors and direction-setting choices, including suggestion mode.
  Answer a request for a pick at once and keep the size check's pick.
- Update wording checks and clarify why owner-question recommendations are optional;
  runner behavior is unchanged.

## 0.1.15 - 2026-12-19

- Plan brief 0010 (the advisor in the planner session): the brief, its approved
  six-task list, and decision records 0082 (business questions get a
  recommendation by default; supersedes 0051), 0083 (the in-session advisor;
  supersedes 0068, 0069 and 0079) and 0084 (brief 0009's real-use judgement).
- Define "advisor chat" and "advisor verdict" in CONTEXT.md, and redefine
  "advisor" and "advisor notes" for the in-session advisor.
- Mark brief 0008's real use confirmed (part 2 inconclusive) and update brief
  0009's inconclusive case to the owner's judgement at brief 0010's close-out.

## 0.1.14 - 2026-12-18

- Close out brief 0009 (brief reports and the advisor handbook), delivered in
  0.1.13 through #158, #159, #160 and #161: the runner records every Codex inline
  comment in the run log, `sousbot closeout` lists them and prints a brief report
  draft, and `docs/advisor.md` and `docs/advisor-notes.md` say how the advisor
  works and carry its notes between sessions.
- Add the first brief report, `docs/reports/0009.md`.
- Extend brief-review item 10: a worker's sources must be in the repo, since
  workers have no network.

## 0.1.13 - 2026-12-18

- Add the advisor handbook with stop-task and close-out review procedures,
  charter quotes checked against AGENTS.md, and lessons from briefs 0007 and 0008.
- Add continuity notes and document their owner-mediated close-out handoff.
  Keep handbook and notes merges with the owner under the existing charter.
- Recommend answers to business questions by default, keeping options first for
  one-way doors and direction-setting choices; explain in full conversational sentences.

## 0.1.12 - 2026-12-18

- Print a brief report draft after the close-out evidence, with run-log counts,
  every Codex inline finding and explicit planner and advisor placeholders.
  The command writes no file.
- Guide the planner to write the report on the close-out branch, then copy
  owner-identified advisor report and continuity notes after a public naming check.
  Review the copied text in a new subagent-only checkpoint before committing it.

## 0.1.11 - 2026-12-18

- List every Codex inline comment from all task PR attempts in close-out drafts,
  with priority, location, link and run-log status, and include them in follow-ups.
  Refuse the draft when the brief's numbered run log is missing.
- Share the merge engine fixture through tests/conftest.py.

## 0.1.10 - 2026-12-18

- Record every Codex inline review comment in the run log, including comments on
  earlier commits and P2 or P3 findings. Use the log to avoid duplicates across polls,
  resumes and interruptions after a log write. Keep the existing merge conditions.

## 0.1.9 - 2026-12-18

- Plan brief 0009, brief reports and the advisor handbook
  (`docs/briefs/0009-reports-and-handbook.md`, four tasks): one report per brief at
  the close-out, every Codex inline comment recorded in the run log and listed at the
  close-out, and an advisor handbook with continuity notes that doubles as the fixed
  template for brief 0010's advisor subagent.
- Make `docs/advisor.md` and `docs/advisor-notes.md` stop files; the advisor does not
  merge changes to them, and its notes reach the repo through a close-out PR comment
  the owner points the planner to (decision 0079).
- Add the owner's source drafts and the advisor's merge comments under
  `docs/briefs/0009-sources/` (the anecdote reworded without figures and the private
  playbook citations dropped, at the owner's request), decision records 0078 to 0081,
  and the glossary terms "advisor notes" and "brief report".
- Note in AGENTS.md that `.claude-plugin/plugin.json`'s `author` keeps the owner's full
  name as an intended exception to the naming rule (decision 0081).
- Confirm brief 0007's real use (2026-12-17).

## 0.1.8 - 2026-12-17

- Close out brief 0008, faster tasks, delivered in 0.1.7 (#145 to #150): the test
  suite runs in parallel (about 3.5 minutes instead of 9.5 on the owner's machine),
  test repos are copied from a per-session template, the runner and its children run
  at below-normal priority, Ruff runs in CI and before each handoff, no commit is
  published before review and every push and merge needs the reviewed files, the run
  log records re-checks and pushes, runner text to GitHub has the home folder replaced
  with `~`, and checkpoint folders get the brief, task list and run evidence.
- Add review checklist item 13: every "done when" item names who can check it, since
  the task reviewer sees only the diff and the runner's re-check.

## 0.1.7 - 2026-12-17

- Copy explicitly named briefs, task lists and run evidence into checkpoint folders,
  refuse missing or out-of-folder paths before review, and scrub the home folder
  from copied run logs and state excerpts.
- Tell planners to name checkpoint evidence and group related small low-risk changes
  to account for each task's fixed overhead while keeping tasks reviewable.

## 0.1.6 - 2026-12-17

- Record the reviewed commit and tree, and require settled reviews of matching files
  before each push, merge or owner review notice.
- Squash task commits before the first push without changing their files, refuse
  dirty or empty branches, and preserve published history when resuming.
- Record runner re-check durations and pushes in the run log.

## 0.1.5 - 2026-12-17

- Replace the home folder with `~` in runner payloads sent to GitHub, including
  nested strings, either slash direction, case changes and doubled backslashes.
- Tell workers to pipe multi-line Python through a here-string, remove temporary
  scripts before handoff, and run Ruff when the repo configures it.

## 0.1.4 - 2026-12-17

- Check pyflakes and pycodestyle errors with Ruff locally and before tests in CI.
- Remove unused code and preserve uncertain warnings with explained suppressions
  for planner decisions before merge.

## 0.1.3 - 2026-12-17

- Copy test repos and their local remotes from session templates.
- Start detached runners at below-normal priority on Windows and raise child
  niceness by 10 elsewhere; show the test process priority in the pytest header.

## 0.1.2 - 2026-12-17

- Run the full pytest suite in parallel by default, capped at six workers.

## 0.1.1 - 2026-12-17

- Plan brief 0008, faster tasks (`docs/briefs/0008-faster-tasks.md`,
  `docs/briefs/0008-tasks.json`): parallel tests with pytest-xdist, template test repos
  and below-normal priority, Ruff in CI, a squash before a task's first push with push
  and merge checks against the reviewed tree, `recheck` and `push` run-log records, the
  home folder shown as `~`, safer worker Python, and checkpoint file copies. Decisions
  0075 (this brief before the GitHub inbox brief, superseding 0073), 0076 (squash
  before the first push) and 0077 (parallel tests and Ruff). Adds pytest-xdist and Ruff
  to the dev group. Brief 0006's real use is confirmed. CONTEXT.md gains "reviewed
  commit".

## 0.1.0 - 2026-12-17

- This is the freeze release from decision 0073 (`docs/decisions/0073-freeze-after-0007.md`).
- Close out brief 0007, PR text and one-way doors before the tag
  (`docs/briefs/0007-pr-truth-before-tag.md`), delivered in 0.0.86 by #134 to #137.
  A handoff that says `Door: one-way` now makes its task stop-level, so only the owner
  merges it. An open task PR's description is rewritten after every fix round, and a
  fixer's handoff lists only the files its round changed. The worker prompt says to
  run Python as `uv run python`, to read and write text files as UTF-8, and that
  follow-ups exclude reviewing or merging the task itself. The checkpoint review
  checklist gains item 12: reviewers can read every file the checkpoint relies on.

## 0.0.86 - 2026-12-16

- Tell builders, reviewers and fixers to run Python as `uv run python` and read
  and write text files as UTF-8. Exclude reviewing or merging the current task
  from their follow-ups.

## 0.0.85 - 2026-12-16

- Record each builder or fixer round's base before its first worker run and list
  only that round's changed files in its handoff. Keep stop-file checks, task
  levels and run-log file lists on the whole branch, with whole-branch handoff
  lists for older state that has no round base. Label both handoff lists clearly.

## 0.0.84 - 2026-12-16

- Refresh existing open PR descriptions from all handoffs and current task state
  after posting handoffs. Send description updates as a PATCH with a JSON input
  file; leave titles and closed or merged PRs unchanged.

## 0.0.83 - 2026-12-16

- Raise tasks to stop-level for any one-way handoff and check saved handoffs before
  merging. Name the source in the PR level and stop reason, and tell the planner
  that one-way doors wait for the owner.

## 0.0.82 - 2026-12-16

- Plan brief 0007, PR text and one-way doors before the tag
  (`docs/briefs/0007-pr-truth-before-tag.md`, `docs/briefs/0007-tasks.json`): the PR
  description stays current after a fix round, a fixer's handoff lists its own files,
  a one-way handoff makes a task stop-level, and the worker prompt says `uv run python`
  and keeps this task's merge out of follow-ups. Decisions 0073 (tag 0.1.0 after brief
  0007, superseding 0065) and 0074 (one-way doors stop). Brief 0005's real use is
  confirmed.

## 0.0.81 - 2026-12-16

- Close out brief 0006, runner output and start checks
  (`docs/briefs/0006-runner-output.md`), delivered in 0.0.80 by #119 to #126.
  Task PRs now have whole-word titles, handoffs labelled by role and fix round, no
  repeated follow-ups, a Door line that names the handoff that set it, and an
  optional `pr_note` section. A stop on a failed or timed-out Codex review gives
  the CI result, and a merged task reports step `merged`. Every `sousbot` command
  writes UTF-8. `task start` counts only PRs merged into main and refuses a
  checkout missing `origin/main` commits. `gh repo delete` is denied and the
  planner's fast-forward commands are allowed. The four release files no longer
  count toward the 10-file limit. The advisor charter is in the planner skill.

## 0.0.80 - 2026-12-15

- Update planner instructions to fast-forward main before the first task and after
  each confirmed merge. Record relayed advisor rulings and merge comments under
  the charter, mark stop tasks for guard changes at approval, and attribute merges
  at close-out while keeping the close-out merge with the owner.

## 0.0.79 - 2026-12-15

- Refuse task start before claiming or recording a run when the checkout is
  missing origin/main commits. Fetch main, explain fetch failures and the commands
  to update the checkout, and report the checked short SHA when HEAD includes it.

## 0.0.78 - 2026-12-15

- Count a task PR as merged only when its base is main, so a merge into another
  branch does not allow dependent tasks to start.

## 0.0.77 - 2026-12-15

- Set stdout and stderr to UTF-8 at CLI startup so close-out PR comments and
  command errors can print characters outside the console code page.

## 0.0.76 - 2026-12-15

- Record the fix round on runner handoffs and show it in handoff comment headings,
  fix summaries and the PR Door source. Label builder summaries as Build.
- Keep validation and rendering compatible with handoffs without a fix round.

## 0.0.75 - 2026-12-15

- Cut long PR titles at word boundaries, combine equivalent follow-ups and name
  the first one-way handoff in the Door line, including its fix round when present.
- Validate optional task `pr_note` text and show it verbatim in the PR description.
- Exclude the four release files from the task file limit and explain the exemption
  in checker messages and the to-tasks skill.

## 0.0.74 - 2026-12-15

- Allow bare `git switch main`, `git merge --ff-only origin/main` and
  `git pull --ff-only` for Bash and PowerShell in init and repository settings.
  The planner fast-forwards local main before the first task and after every merge.
- Deny `gh repo delete`, with and without arguments, for both tools. Repository
  deletion is never needed by the planner.

## 0.0.73 - 2026-12-15

- Read CI before stopping on a failed or timed-out Codex review. Stop tasks
  include the CI result or the reason it could not be read.
- Set a merged task's final step to `merged`, including when the owner merged
  its PR, so `task wait` reports the final step.

## 0.0.72 - 2026-12-15

- Plan brief 0006, runner output and start checks before the freeze
  (`docs/briefs/0006-runner-output.md`, `docs/briefs/0006-tasks.json`, 8 tasks,
  worker-run budget 32): whole-word PR titles, fix handoffs labelled by round, no
  repeated follow-ups, a Door line that names its source, a `pr_note` section, the
  final step after a merge, CI read on a failed-review stop, UTF-8 output, merged
  means merged into main, a refusal to start from a stale checkout, the
  fast-forward allow rules and a `gh repo delete` deny rule, and release files no
  longer counted toward the 10-file limit.
- Add the advisor charter: an AGENTS.md section, decision records 0068 to 0070
  (superseding 0007 and 0060), VISION non-goal 3 and a CONTEXT.md entry. Add
  decision records 0071 (superseding 0018) and 0072.
- Brief 0004's real use is confirmed (2026-12-15).

## 0.0.71 - 2026-12-15

- Close out brief 0005, stop tasks finish in the runner
  (`docs/briefs/0005-stop-task-fixes.md`), delivered in 0.0.70 by #107, #108, #109
  and #110. Stop-level tasks now wait for CI and Codex's review like go tasks, send
  open P0/P1 findings to the planner, and stop with the CI result and review state
  instead of merging. The owner can send a stopped task's open PR back through a
  runner fix round with `sousbot task decide`, keeping commits pushed by hand.
  Offline contract tests check that skill text names only commands and decision
  inputs the code accepts.

## 0.0.70 - 2026-12-13

- Add offline contract checks for documented commands, planner decision inputs,
  interview pick exceptions and checklist items 9 to 11. Check deliberately
  broken samples before the real files to detect honest drift between text and code.

## 0.0.69 - 2026-12-13

- Teach the planner to record in-scope owner fixes on stopped tasks' open PRs,
  return to the wait loop, and explain fix-round costs, hand commits and check
  results. Route other changes through change course.
- Include the checkpoint argument in the planner's prepare-only review command
  and add phrase checks for both instruction changes.

## 0.0.68 - 2026-12-13

- Accept owner fix decisions for tasks stopped at an open PR without a brake.
  Keep owner commits by fast-forwarding the clean task worktree, refresh its diff
  base from main, and reuse the fix-round limit, worker budget and STOP-file brake.
  Refuse other stopped states before recording a decision or changing task state.

## 0.0.67 - 2026-12-12

- Stop tasks wait for CI and Codex and send open P0/P1 findings to the planner
  for triage. Where go tasks merge, stop tasks report the PR URL and both check
  results for owner review, without merging or posting a no-review PR comment.

## 0.0.66 - 2026-12-12

- Plan brief 0005, stop tasks finish in the runner
  (`docs/briefs/0005-stop-task-fixes.md`, `docs/briefs/0005-tasks.json`): stop tasks
  wait for CI and Codex and give both results when they stop, the owner can send a
  stopped task's PR back through a runner fix round, and offline contract tests check
  skill text against the code.
- Decision records 0065 (tag 0.1.0 after brief 0006; supersedes 0036), 0066 (owner
  fix rounds) and 0067 (stop task wait); a CONTEXT.md term for an owner fix round.
- Brief 0003's real use is confirmed (2026-12-12).

## 0.0.65 - 2026-12-12

- Close out brief 0004, independent review at every owner checkpoint
  (`docs/briefs/0004-checkpoint-review.md`), delivered in 0.0.64 by #94, #95, #97
  and #98. The planner now writes its own verdict first and has each checkpoint
  reviewed by the read-only `plan-reviewer` subagent, and the approval summary and
  close-out also by Codex in a read-only sandbox through `sousbot review`.
- The review checklist (`docs/brief-review.md`) gains three items from the retro:
  a new rule fits the skill text and code it relies on, every file a step names
  exists at that step, and every check that parses agent-written text says what it
  defends against.

## 0.0.64 - 2026-12-12

- Add planner checkpoint rules for blind verdicts, saved review reports, evidence
  before disputes, explicit owner decisions and review failure reporting.
- Route interview rounds, approval summaries, build questions, change-course
  approvals and close-out through the review rules. Include review checklist
  proposals in the close-out PR and check the skill contracts offline.
- Let the runner accept an owner decision without a recommended option, so a
  BUSINESS question during a build is posted without a pick.

## 0.0.63 - 2026-12-12

- Add the checkpoint checklist both reviewers apply, including feasibility,
  pass and fail rules, repo cleanup, real external effects, public-repo privacy,
  owner decisions in full, BUSINESS questions without a pick, and documentation
  or an unverified manual check for requirements that depend on outside tools.
  Grow the checklist from each close-out's retro through the close-out PR.
- Require owner decisions in full in the to-brief template; issue numbers may
  cite sources but cannot replace decisions. Add offline checks for both files.

## 0.0.62 - 2026-12-12

- Brief 0004: correct R5, its test line and t02's goal and done_when. The plugin
  manifest lists the agent file (`"agents": ["./agents/plan-reviewer.md"]`), not its
  folder, since the key accepts only `.md` files. Added during the run as an owner
  decision, after Codex's review on #95 and the owner's fix in 758a74e.
- Brief 0004 R6 and t03: `docs/brief-review.md` also checks that a requirement relying
  on an outside tool's format or behavior cites its documentation, or is marked
  unverified with a manual check. New decision record 0064.

## 0.0.61 - 2026-12-12

- Add the `plan-reviewer` plugin agent with only Read, Grep and Glob. Review
  checkpoint scope and feasibility using the allowed files, report priorities
  with evidence or "no findings", and edit nothing.
- Register the plan-reviewer agent file in the plugin manifest (agents entries
  must be .md files) and check the agent's tools, reading limits, focus
  questions and reporting rules offline.

## 0.0.60 - 2026-12-12

- Add `sousbot review` for planner checkpoints: require a verdict first, copy the
  map issue and cited issues or PRs with comments, then run Codex read-only with
  no network and high effort. Support preparation without a review and a
  configurable timeout (540 seconds by default).
- Validate findings before saving reports, refuse existing reports, keep failure
  logs, and print counts by priority. Reviews do not use the worker-run budget.
- Document checkpoint reviews and test the command offline with fake tools.

## 0.0.59 - 2026-12-11

- Plan brief 0004, independent review at every owner checkpoint
  (`docs/briefs/0004-checkpoint-review.md`), and its four-task list (budget 16).
- Stop-files gain `docs/brief-review.md`, `agents/**`, `src/sousbot/review.py` and
  `skills/planner/review.md`.
- Decision records: seeded records 0001 to 0060 are re-dated by their source brief's
  planning PR, or by the day the owner wrote the decision in an issue (#85); records
  0051 to 0054 and 0056 to 0059 are owner decisions (#86), and 0053 supersedes 0002;
  0061 supersedes 0034, as PowerShell rules and `:**` are confirmed (#87); new records
  0062 (owner decisions in full) and 0063 (checkpoint reviews). `CONTEXT.md` adds
  "checkpoint".
- Brief 0002's real use is confirmed (map issue box ticked).

## 0.0.58 - 2026-12-11

- Close out brief 0003, the planning flow (#75, #76, #77, #78, #79, #80, #81, #82,
  #83). Delivered:
  - Entry and approval: `/sousbot:run` with no argument suggests what to build, with
    a request starts the interview, and with a brief path runs that brief. The brief
    and its task list get one approval and one owner-merged planning PR.
  - Interview: BUSINESS questions come without a pick until the owner answers;
    TECHNICAL questions keep the recommendation first. It drafts what the files
    settle, checks one outcome per brief, and keeps `CONTEXT.md` and
    `docs/decisions/` (seeded with 60 records from briefs 0001 to 0003).
  - Planner: split into `SKILL.md`, `start.md` and `closeout.md`. Run start reviews
    `proposed` issues in one line and syncs real-use status; close-out creates
    follow-ups as `proposed` issues and keeps the map issue current. It asks about
    effort instead of claiming it, and tags commands whose prompt needs a set answer.
  - Code: `sousbot tasks check` warns above 6 tasks; `sousbot closeout` drafts
    proposed issues and map-issue edits; `sousbot init` writes seven default
    stop-files for a new section and allows `gh issue close`.
  - The flaky stall test (#66) is fixed at its cause, a timing race in the fake worker.
- Status Done records delivery. Real use waits for the owner's check on brief 0003's
  close-out and brief 0004's planning.

## 0.0.57 - 2026-12-10

- Seed sourced decision records from briefs 0001 to 0003 and a glossary of planning
  and runner terms. Distinguish owner answers from contract-derived agent defaults
  and preserve the replaced follow-up policy with supersession links.
- Check decision fields, dates, owner source sections, document links and required
  glossary terms offline.
- Decision-record test: the briefs 0001 to 0003 rule applies only to the seeded
  records (0001 to 0060); later owner records may cite any brief's Owner decisions or
  the planning PR. Records 0036 and 0038 no longer carry reasons the owner did not give.

## 0.0.56 - 2026-12-10

- Give new sousbot sections seven default stop-files protecting safety and
  planning files. Keep existing sections unchanged and note missing defaults
  without failing init.
- Allow bare and argument forms of `gh issue close` in Bash and PowerShell,
  because brief starts close dropped proposed issues (R12).

## 0.0.55 - 2026-12-10

- Change course at task boundaries through an owner-merged docs PR, preserving
  merged work. Put expected permission answers at the start of command descriptions.
- Review proposed issues in one line before planning work, sync confirmed real-use
  status in the planning PR, and allow runs that supply an earlier brief's check.
- At close-out, create labelled proposed follow-ups without per-issue approval,
  link existing issues, and record exact map issue edits. Require a plugin update
  and planner restart first, and remind the owner about earlier real-use checks.
- Add offline phrase checks for these rules and remove obsolete issue approval checks.

## 0.0.54 - 2026-12-10

- Draft the brief and tasks together for one explicit approval and one planning PR,
  including memory and real-use status updates. Require the owner to merge it before
  the first task starts.
- Route run arguments to suggestion mode, an existing brief, or an interview request
  as data. Stop standalone interviews after the planning PR and name the run command.
- Ask about effort once per session instead of assuming settings. Add offline phrase
  checks for the flow and the length limit on every skill and planner file.

## 0.0.53 - 2026-12-10

- Split the planner skill into the core task loop, plan approval in `start.md`,
  and close-out in `closeout.md`, preserving the existing rules verbatim. Read
  the step files from the skill's own folder when needed.
- Check each planner file's requirement phrases and length in the plugin tests.

## 0.0.52 - 2026-12-10

- Make interview BUSINESS questions owner-first and keep TECHNICAL recommendations
  first. Draft settled answers for confirmation and record delegated choices as
  agent defaults.
- Add suggestion mode, a one-outcome size check, and planning-PR-only memory with
  decision sources and supersession records. Add offline checks for these rules.

## 0.0.51 - 2026-12-10

- Draft every close-out finding as an issue labelled `proposed` plus its kind,
  with sources and kind and recommendation placeholders. Replace the separate
  issue approval wording with instructions to create each issue.
- Add map issue edit placeholders and a reminder to ask the owner to tick earlier
  briefs whose real-use check is the current run. `sousbot closeout` stays read-only.

## 0.0.50 - 2026-12-09

- Warn when `sousbot tasks check` sees more than 6 tasks, without failing an
  otherwise valid list. The to-tasks skill shows the warning and suggests a cut
  point into two briefs with real use in between.

## 0.0.49 - 2026-12-09

- Fix the stall test's fake-worker timing race (#66): reserve its response
  before logging the call that lets the test stop it. A deterministic test
  interrupts at that boundary and checks that the next worker gets the next
  response. The stall integration test also checks that the first worker is
  stopped and the retry has a fresh process.

## 0.0.48 - 2026-12-09

- Plan brief 0003, the planning flow: `docs/briefs/0003-planning-flow.md` and its
  9-task list `docs/briefs/0003-tasks.json` (budget 36). Covers #47, #49, #50 items
  1 to 6 and #66; #50 item 7 moves to brief 0004.

## 0.0.47 - 2026-12-09

- AGENTS.md: `src/sousbot/init.py` and `src/sousbot/hooks.py` become stop-files.
  `init.py` writes every app repo's permission rules and stop-files, and `hooks.py`
  is the plugin hooks' logic; a change to either now needs a person's merge.

## 0.0.46 - 2026-12-09

- AGENTS.md: `docs/decisions/**` and `CONTEXT.md` become stop-files. Later interviews
  read them as the owner's answers, so only a person merges changes to them
  (brief 0003, Q6).

## 0.0.45 - 2026-12-09

- Branch cleanup after a merge treats GitHub's 422 "Reference does not exist"
  as already deleted, like a 404. When the owner merges a stop task and deletes
  its branch, the runner's cleanup no longer fails (#36).

## 0.0.44 - 2026-12-09

- Close out brief 0002, safety for the first app (#55, #56, #57, #58, #60, #61,
  #62, #64). Delivered:
  - Map-issue notices: each local run state has an outbox id in every notice
    marker; a waiting runner restarts an owner question's 30-minute reminder up to
    twice; a 4xx from the map issue, other than a rate limit, ends the exit retry at
    once with the issue number and status.
  - Permission rules: `init` writes a named allow list instead of `Bash(git *)` and
    `Bash(gh *)`, pushes only to `task/*`, `plan/*` and `closeout/*`, and writes
    every deny rule for both Bash and PowerShell, including branch deletes. The R8
    check with Claude Code's real matcher, and its recheck after t08, confirmed the
    rules in both tools.
  - Hooks and setup: the plugin's hooks and `/sousbot:setup` run through
    `uvx --from "${CLAUDE_PLUGIN_ROOT}"`, so they work without the sousbot command
    installed. Setup names a missing CLI with its install command, warns on a
    CLI/plugin version mismatch and gives stable Codex install advice.
- Status Done records delivery. Real use waits for the owner's check on brief 0003.

## 0.0.43 - 2026-12-09

- Remove the unconfirmed marks from init's comment and the README: the R8
  real-matcher check on #62 confirmed the PowerShell rules, and its recheck after
  t08 confirmed the colon branch-delete rules, including `:**`, in both tools.

## 0.0.42 - 2026-12-09

- Replace branch-delete deny rules ending in `:*` with colon rules for `task/*`,
  `plan/*`, `closeout/*` and `refs/heads/*`, plus the unconfirmed `:**` candidate,
  in Bash and PowerShell. Narrow push allows to `task/*`, `plan/*` and `closeout/*`
  and update this repo's settings to match init.
- Test the rule lists, reject `:*` endings and check push cases with a stand-in
  matcher. Claude Code's `:**` behavior still needs the R8 recheck.

## 0.0.41 - 2026-12-09

- Brief 0002: add t08 after the R8 check on #62 found that the branch-delete rules
  ending in `:*` never match (Claude Code reads a final `:*` as a trailing wildcard).
  t08 replaces them with `:task/*`, `:plan/*`, `:closeout/*`, `:refs/heads/*` and a
  candidate `:**`, narrows the push allow rules to `task/*`, `plan/*` and
  `closeout/*`, and adds a test that no rule ends in `:*`. The R8 recheck of the
  branch-delete and push lines follows t08's merge.

## 0.0.40 - 2026-12-08

- Run plugin setup through uvx, check for the sousbot CLI, and report install
  fixes, CLI/plugin version warnings and stable Codex install advice.
- Ignore the running interpreter's scripts directories when checking the installed
  CLI, so uvx's temporary copy cannot hide a missing or older installation.
- Allow the routine planner commands `gh pr comment`, `gh run view` and
  `gh run list` by name in both tools, in init and this repo's settings.
  Keep `gh api` off the allow list.
- `sousbot setup` ignores the running interpreter's own `sousbot` only when started
  with `--plugin-root` (the plugin's uvx command). Without it, a CLI installed with
  pip or in a virtual environment counts as installed (Codex P2 on #61).

## 0.0.39 - 2026-12-08

- Brief 0002: add `gh pr comment`, `gh run view` and `gh run list` to the R4 allow
  list (owner decision during the run), built in t06, which becomes stop-level, so
  the rules are on main before the R8 check. `gh api` stays off the list.

## 0.0.38 - 2026-12-08

- Run all three plugin hooks through uvx from the plugin folder, without
  requiring the sousbot CLI on PATH.
- Document the CLI install command, the first hook build after a plugin update
  and its network need, and that without uv the hooks guard nothing.

## 0.0.37 - 2026-12-08

- Narrow init's allow rules to the planner commands in Bash and PowerShell.
  Add PowerShell push deny rules and remote branch-delete denies in both tools,
  keeping existing settings on repeat runs. Match this repo's settings to init
  plus the two `uv run sousbot *` rules.
- Mark PowerShell matching unconfirmed until brief 0002's R8 real-matcher check.

## 0.0.36 - 2026-12-08

- End exit-time notice retries immediately on HTTP 4xx errors, except rate limits.
  Print the map issue number and HTTP status, keep the error record and leave the
  notice pending for task wait. Keep retrying network errors and server errors.
- Retry GitHub reads on HTTP 429 and rate-limit 403 responses.

## 0.0.35 - 2026-12-07

- Keep the waiting runner watching a new planner pause, restarting its 30-minute
  reminder clock and wait cap at most twice. Exit on a third pause change or when
  the task leaves needs_planner, without starting another process.

## 0.0.34 - 2026-12-07

- Give each local run state a persistent random outbox id and include it in notice
  markers, so separate stores cannot count each other's notices as delivered.
  Older stores keep their delivered-notice records when the id is first created.
- Retry temporary Windows sharing errors while acquiring the state lock.

## 0.0.33 - 2026-12-07

- Plan brief 0002, make sousbot safe for a new app repo (#33, #41, #42): add the
  brief (`docs/briefs/0002-app-safety.md`) and its approved task list
  (`docs/briefs/0002-tasks.json`, 7 tasks, worker-run budget 28).
- Brief 0001's Status line now records real use as confirmed on 2026-12-07.

## 0.0.32 - 2026-12-07

- AGENTS.md: this repo is public, so agents describe things by role, never by
  name (no employer, client, supplier or project names, personal paths, emails,
  internal URLs, account IDs or business data), in files, commits, PR and issue
  text, and test fixtures.

## 0.0.31 - 2026-12-07

- Close out brief 0001, the sousbot core loop: Status Done. Its 16 tasks merged in
  #7 to #15, #17, #21, #23, #24, #26, #28 and #31. t01 to t09 were built by hand;
  the runner built t10 to t16 through build, recheck, review, triage, fix, PR, CI and
  Codex review, merging go tasks itself and stopping stop tasks for the owner. The
  brief's Tasks section now points at `docs/briefs/0001-tasks.json`.
- What the core loop delivered: the Claude Code plugin (`sousbot@phtviet`) with
  `/sousbot:run`, `/sousbot:setup`, the planner and the interview, to-brief and
  to-tasks skills; the three hooks; `sousbot setup`, `init`, `tasks check`,
  `task start`, `task wait`, `task decide` and `closeout`; the stop list, brakes,
  sandboxed recheck, secrets scan, run log and map-issue notices.
- Real use is not confirmed yet: the brief's real-use check is a checkbox on the map
  issue, and the next brief waits for it. 0.1.0 is the freeze release, after the
  close-out follow-ups on map-issue notices and `init`'s permission rules.

## 0.0.30 - 2026-12-06

- Let tasks with more than 10 files pass validation with a single-line
  `wide_reason`, and print a warning naming the task and its reason.
- Record planned files and Git-observed actual files for worker runs, including
  reviews, invalid handoffs and stalls, for comparison with the task plan.

## 0.0.29 - 2026-12-06

- Commit sousbot's own `.claude/settings.json`, generated by `sousbot init`: deny
  rules for `.env` files, SSH keys, pushes to main or master and force pushes, and
  allow rules for `sousbot`, `git` and `gh`. The planner skill waits without them.

## 0.0.28 - 2026-12-06

- Rename the plugin marketplace from `sousbot` to `phtviet`, the publisher's GitHub
  handle. The install name is now `sousbot@phtviet`; the add command
  (`phtviet/sousbot`) is unchanged. `sousbot setup` checks and installs the new name.

## 0.0.27 - 2026-12-06

- Add the planner skill and `/sousbot:run <brief>`: approve and record a task list
  by PR, then start and wait for each task, returning decisions through the runner.
- Add `sousbot closeout <tasks-file> --version X.Y.Z` to draft close-out proposals
  from every task PR attempt and its comments and reviews. Require a merged PR per
  task, merge duplicate follow-ups with sources, and preserve full evidence for
  the planner to reconcile prose and semantic duplicates.
- Guide the planner through a close-out PR, owner approval of protected-file and
  issue proposals, hands-on minutes and the map issue's real-use checkbox.
- Have the planner write and open the documentation close-out PR directly without
  consuming worker-run budget; keep VISION and retro changes as PR proposals.
- Count delivery and collect evidence only from task PRs in the project repository
  targeting main, excluding forks and other target branches.
- Add planner guidance for command availability, owner decisions before adding
  components, and repeated review bypasses under the repo's threat model.
- The close-out also gathers follow-ups from the map issue and from hand-made PRs
  merged during the brief; `uv run sousbot` counts in the sousbot repo itself; R7
  names the close-out PR as the planner's one documentation PR.

## 0.0.26 - 2026-12-06

- Read Codex's review marker where Codex puts it: nested under `code_review`. The
  runner read only a flat marker, so every go task's review looked unfinished and
  timed out after 30 minutes instead of merging (seen on t14, PR #26). Flat markers
  still read. Tests now use the real shape, including PR #26's marker.
- Post every task stop and failure on the map issue, not only brakes, owner
  questions and reminders, so a task never ends unseen. Stops recorded by an older
  version are not replayed.
- `task start` refuses before creating anything when `codex` or `gh` is not on PATH.
- `src/sousbot/codex_review.py` is now a stop-file: it decides merges, like `merge.py`.

## 0.0.25 - 2026-12-05

- Find Git's test shell with either the cmd or mingw64/bin Git PATH layout on Windows.
- Add the sousbot Claude Code marketplace and plugin manifest, with command and
  skill paths. Claude discovers the existing hooks at `hooks/hooks.json` by default.
- Add `/sousbot:setup` to run the CLI prerequisite checks with owner consent for
  installation, and short interview, to-brief and to-tasks planning skills.
- Check plugin paths, metadata, planning instructions and the task-list example
  offline. The to-tasks skill requires `sousbot tasks check` before owner approval.

## 0.0.24 - 2026-12-05

- Add review guidelines to AGENTS.md: the plugin hooks guard against honest
  mistakes, not deliberate evasion, so bypasses that need unusual flags, syntax
  or command sequences are rated P2 or lower.

## 0.0.23 - 2026-12-05

- Recognize directory options when collecting repo scope and resolve configured HEAD push refspecs.
- Add three plugin PreToolUse guards for protected pushes, secrets in staged
  commits, and configured stop commands. In repos with a `## sousbot` section,
  blocked requests exit 2 and name the rule without printing secret values.
- Inspect ordinary shell command lists and Git `-C` directories without running
  the requested command. Stop commands accept literal command prefixes or globs.
- Check supported execution wrappers and nested shell commands, and guard
  PowerShell tool requests as well as Bash requests.
- Block staging and committing in one request, scan tracked worktree changes for
  commits that include them, and scope command parsing failures to opted-in repos.
- Scope every command in a request when its starting directory or any named
  directory opts in, including directories named inside eval or child shells.
  Check Git state in every named repository; skip missing and non-repo directories.
  Leaving an opted-in repo within a request deliberately keeps the guards active.
- Strip shell control words and redirections before checking commands, and keep
  quoted punctuation as arguments so it cannot introduce shell boundaries.
- These hooks check the ordinary commands of a cooperative agent so a stop-level
  action does not happen by accident. They are not a sandbox against deliberate
  evasion; the git pre-push hook and GitHub's ruleset remain the hard guard for main.
- Tokenize PowerShell requests with PowerShell quoting, so unquoted Windows paths
  such as `Set-Location -Path C:\repo` and `git -C C:\repo` keep their backslashes.
  Bash requests keep POSIX tokenizing; a child shell's command uses that shell's rules.
- Refuse a push whose target follows the current branch (`HEAD` or no refspec) when
  an earlier command in the same request can change the branch (`git switch`,
  `checkout`, `rebase`, `bisect`, `branch -m`, `symbolic-ref`, `gh pr checkout`).
- README honesty ledger: the hooks catch honest mistakes, not deliberate evasion.

## 0.0.22 - 2026-12-04

- Add `sousbot init` to preserve repository instructions and Claude permission
  rules while adding missing defaults, ignore local runs, and enable the
  protected-branch pre-push guard. Existing hooks require consent; conflicting
  content is shown and kept.
- Add `sousbot setup` checks for tools, logins, plugin installation, advertised
  Claude auto mode, and GitHub's protection of main. Plugin installation asks first.
- Refuse task starts without the active pre-push guard. Document installation,
  the limits of setup checks, and the risk of unsandboxed runner rechecks.
- `init`'s push deny rules block `main` or `master` only as a whole push target,
  and `--force`, `-f` or a `+` refspec only as whole arguments, so branch names
  such as `task/0001-t03-domain` and `--force-with-lease` are allowed. The rules
  cover `git <options> push` too.
- `setup` treats unprotected or unchecked `main` and unavailable auto mode as
  warnings that do not change the exit code. Missing tools, logins and the
  plugin still exit 1.
- The README's honesty ledger states that Codex workers can read files outside
  their worktree, though they can only write inside it.
- `task start` also refuses when `origin/main` has no `.githooks/pre-push` or a
  different one, since task worktrees are created from `origin/main` and Git looks
  for `.githooks` inside each worktree. The runner checks the hook in the task
  worktree after setup creates it and before every build, recheck, review, fix and
  push step, and when it is not active stops the task without pushing from it.
- `init` ends by telling the user to commit the files it created and merge them to
  `main` before starting tasks. The README says the same.

## 0.0.21 - 2026-12-04

- Map-issue notices (owner questions, brakes, "waiting for the planner") are kept in
  the run log until posted, and marked delivered only after the post, so a retry never
  posts twice. No process stays behind to deliver them: before the runner exits it
  retries for at most 10 minutes with growing gaps, and `task start`, `task wait` and
  `task decide` post what is due within their own time limits. `task wait` and
  `task decide` list notices not yet posted.
- A runner whose task pauses for the planner stays, read-only, for at most 30 minutes
  from the pause: if the pause ends it exits quietly, otherwise it records "waiting for
  the planner" in the run log and posts it with the same retries, then exits.
- A first `task start` refused by a STOP file or the worker-run budget leaves no task
  record, so the next start works once the brake is cleared.
- Keep triage findings and decision checks across owner questions, including the
  fix-round brake and the required passing recheck before acceptance.
- Resume confirmed merged PR cleanup for stop-level tasks as well as go tasks.
- Retry failed owner-question and planner-reminder posts until delivery is recorded.
- Detect likely worker stalls from event silence and individual command time,
  pause for the planner, and allow a fresh worker retry.
- Post owner questions with options and a recommendation, delayed planner
  reminders, and every brake reason on the map issue. Keep delivery records so
  retries can check for comments already posted.
- Resume failed PR monitoring and merged PR cleanup through `task start`.
  PR completion does not consume another worker run. Work without local progress
  starts from setup, while merged tasks are skipped.
- Record one updated run summary with total time, fix rounds, stops and paused
  time. Worker records include planned and actual files.

## 0.0.20 - 2026-12-04

- Brief 0001's worker-run budget is raised from 28 to 56 (R17). t10 and t11 used 6 and
  8 worker runs, 14 of 28 in total; at that rate t12 to t16 need about 35 more.

## 0.0.19 - 2026-12-04

- CI runs once per push: on pull requests, and on pushes to `main` only, instead of
  on every push and again for its pull request. A newer push to a pull request
  cancels the run it replaces. It can also be started by hand. Job names are
  unchanged, so required status checks keep matching.

## 0.0.18 - 2026-12-03

- The runner's own test run (the recheck) now runs inside Codex's sandbox on Windows.
  The sandbox probe uses the worktree's own `.venv` Python instead of the runner's,
  which the sandbox user cannot read. The test program is passed to `codex sandbox`
  by its full path, found on the test's own `PATH`, so `uv` is the worktree's copy in
  `.tools`. When the recheck runs unsandboxed, its summary and `last_recheck` say
  why (`sandbox_note`).
- Codex findings the planner accepts or defers no longer block a merge. At the
  `pr_open` triage, `accept` covers every Codex finding, and in `fix` every Codex
  finding not chosen is deferred. Both need a `reason`. The task records each such
  finding's comment id in `codex_accepted`. The merge step replies on the finding's
  thread with the decision and reason, then resolves the thread through GraphQL. A
  finding counts as open only while its thread is unresolved and it is not
  accepted or deferred. Codex's `has_unresolved_findings` flag alone no longer
  blocks, because it stays true after the threads are resolved. A failed or
  timed-out review still stops the task.
- `worktree._clear_in_sandbox` runs with the worktree as its working folder on the
  host, not only through `codex sandbox -C`.

- A Codex marker that reports findings while none of its comments on the head commit
  is visible yet is never read as clean: the runner waits, and stops for the owner
  after 30 minutes.

- Off Windows, a worktree without a `.venv` keeps its sandboxed recheck: the probe falls
  back to the runner's own Python, which the sandbox can run there.
- A review without a marker or thumbs up whose findings on the head commit are all
  settled (resolved or accepted) counts as done, instead of waiting until it times out.

## 0.0.17 - 2026-12-03

- On Windows, Codex workers can run the tests inside Codex's sandbox. The sandbox user
  cannot read the owner's profile, so setup now gives each worktree its own toolchain
  on the host: uv copied into `.tools`, a uv-managed Python installed into `.uv-python`
  with `--no-bin --no-registry`, then `uv sync`, with the uv cache and Python inside
  the worktree. Setup fails if `.venv` still points at a Python outside the worktree.
  Workers and the recheck get `PATH`, `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`,
  `UV_PYTHON_PREFERENCE=only-managed`, `UV_OFFLINE=1`, `TEMP` and `TMP`, all pointing
  inside the worktree. `.tools/`, `.tmp/` and `.uv-python/` are excluded from git, so
  no commit can pick them up. Other systems are unchanged.
- Process trees are stopped without `taskkill`, which the sandbox denies. On Windows a
  child starts suspended inside its own Job object, and stopping it ends the whole
  job, including tools left running after the child exits. A tree known only by its
  pid (a dead runner's worker) is found with a process snapshot and each process is
  stopped with `TerminateProcess`.
- `task start --fresh` removes the old worktree including files the sandbox user
  created, retrying from inside Codex's sandbox where the host cannot. Anything that
  still cannot be removed is left in place and listed by path; the branch and the
  task's progress are then kept.
- After a merge, the runner removes the task worktree the same way, including files the
  sandbox user created; anything it cannot remove is listed in the task's result
  instead of failing the task.
- Brief 0001: R11 describes the worktree toolchain. Task t11's done_when adds resuming
  a failure at the pr_open step and resuming cleanup after a merge.

## 0.0.16 - 2026-12-03

- Wait for CI and Codex after opening a task PR. Read commit-specific review
  markers, ignoring stale markers from earlier commits, stop on failed or timed-out
  reviews, and send unresolved P0 or P1 findings to the planner using the existing
  three-fix-round limit.
- Stop merge waits when CI fails, naming the failing check, or remains pending
  30 minutes after the latest push. Stop immediately when the last recheck is not
  verified yes.
- Squash-merge eligible go tasks, noting "no Codex review" when none starts within
  ten minutes of the latest push. Delete the remote task branch and remove the
  worktree after merging. Stop tasks stay open with "ready for your review".
- Advance merge clocks in offline tests, including background runners, and update
  PR tests for go tasks reaching the merge step.

## 0.0.15 - 2026-12-02

- Brief 0001: a failed Codex review stops the task (R16); more than 10 files is a
  warning with a `wide_reason` (R6) and the run log compares planned and actual files
  (R19); `init` enables a committed pre-push hook and asks first in repos with hooks
  (R3); `setup` reports whether GitHub protects `main` (R2); `task start` refuses
  without the hook (R8); pushes are `task/` branches only (R10).
- Task list: t10 and t12 take the new rules; new task t16-wide-tasks; worker-run
  budget 28.
- `.githooks/pre-push` blocks pushes to `main` and `master`; the README says how to
  enable it. AGENTS.md protects `.githooks/**` and now says "Write plainly."

## 0.0.14 - 2026-12-02

- After review passes, the runner pushes the task branch (only `task/` branches, never
  `main` or `master`), opens the PR and posts each handoff on it as a comment (R10,
  R13). Until merging is built (t10), the task then ends as `stopped` with "PR open,
  ready for your review".
- The PR description is built from the handoffs: the workers' summaries labelled as
  claims, the runner's own test result, a Door line, a Blast radius line, and Suggested
  follow-ups gathered from the handoffs and the planner's "later" findings.

## 0.0.13 - 2026-12-02

- Add `sousbot task start <tasks-file> <id>` (R8). It refuses, with the reason, for an
  unmerged dependency, a `STOP` file, a used-up worker-run budget or an open PR from
  another run, and reports "already merged". Otherwise it records the task and starts
  the runner in the background, returning at once. `--fresh` starts a stopped task
  again from the beginning.
- The runner's first step creates the worktree at `.sousbot/worktrees/<id>` on
  `task/NNNN-<id>` from `origin/main`, then runs `uv sync --frozen` with the uv cache
  inside the worktree, and `uv lock --refresh --check`, which changes nothing but caches
  the index data. Workers and the recheck can then run offline, even after a worker
  bumps the version and `uv` has to lock again.
- A task stopped by the budget or a `STOP` file resumes from the same step when
  `task start` runs again after the budget is raised or the file is removed (R17).
- Add `sousbot task wait <id> [--timeout 540] [--json]` (R9): one status (`running`,
  `needs_planner`, `done`, `stopped` or `failed`) within the timeout plus 5 seconds,
  in at most 20 lines.
- `sousbot task decide` now starts the runner again in the background when the task
  continues.

## 0.0.12 - 2026-12-02

- Add a thin `gh api` wrapper: find a task's PR by its branch (merged, open or none),
  read a PR, open a PR and post a comment. Free text goes in a JSON file through
  `--input`, never on the command line; failed calls other than 4xx answers are
  retried.
- Add a fake `gh` for offline tests, with a JSON state file and injected failures.

## 0.0.11 - 2026-12-02

- Add the step engine for one task (R10): build, recheck, review, triage by the
  planner, fix, then recheck and review again. Worker work is committed by the
  runner; a reviewer's file changes are discarded.
- Add `sousbot task decide <id> <file>` with the decisions `fix`, `accept`, `retry`
  and `stop`. `accept` is refused unless the runner's last test run passed.
- Add the brakes (R17): a 4th fix round is refused; a worker run past the tasks
  file's `worker_run_budget` stops the run, and the task resumes from the same step
  once the budget is raised; a `STOP` file halts at the next step boundary; an
  invalid handoff gets one retry with a fresh worker.
- Ignore `.sousbot/` in git.

## 0.0.10 - 2026-12-02

- Add the runner's recheck (R12): the task's test command runs inside Codex's sandbox
  (`codex sandbox -P :workspace`, writes only inside the worktree, no network) when a
  probe shows it works, and otherwise runs unsandboxed and records
  `recheck_sandboxed: no`.
- The recheck compares changed files with stop-files (a match makes the task `stop`
  for good), scans the added lines of the diff for secrets, and gives an invalid
  handoff one retry.
- Add secret patterns (private keys and AWS, GitHub, Anthropic, OpenAI, Slack, Google
  and Stripe keys, plus secrets assigned in code). Hits name the file, line and kind,
  never the value.

## 0.0.9 - 2026-12-02

- Add the worker interface (role, prompt, schema, sandbox) with `codex exec` as its
  first implementation (R11): a fresh session each run, `--sandbox workspace-write`
  with no network, `--json` events saved to the run folder, `--output-schema`, medium
  reasoning for builders and fixers and high for reviewers.
- Add the builder, reviewer and fixer prompts. They forbid quality words without
  quoted evidence (R13), and the reviewer ranks findings P0 to P3.
- Add a fake `codex` for offline tests, run through a small launcher on the PATH on
  Windows and Ubuntu.
- The worker output schema no longer uses `minimum`, which Codex's strict structured
  output may not accept.

## 0.0.8 - 2026-12-02

- Add the versioned handoff schema (`schemas/handoff.v1.json`) and the worker output
  schema given to `codex exec --output-schema` (`schemas/worker-output.v1.json`) (R13).
- Read Codex `--json` events: the commands actually run with exit codes, turns and
  tokens. Handoffs take their command log from these events, not from the worker.
- Render a handoff as markdown for a PR comment, with "Verified by runner", the
  worker's claims labelled as claims, and quality words used without quoted evidence.

## 0.0.7 - 2026-12-02

- Add the run folder `.sousbot/runs/<run-id>/` (R18): `state.json` written atomically
  through a temporary file and a rename, with a lock and retries for Windows, plus
  `handoffs/`, `workers/` and `decisions/`.
- Add `run-log.jsonl` with one record per worker run (R19): role, task, start, end,
  duration, turns, input and output tokens, exit result and verified.

## 0.0.6 - 2026-12-02

- Add `sousbot tasks check <file>` (R6): names the task and field for each error and
  exits 1; a valid list prints "N tasks OK".
- Read the `## sousbot` section of AGENTS.md (stop-files, stop-commands, map issue) and
  match stop-files globs, where `**` crosses folders and `*` does not.
- Load task lists (R5) with their `worker_run_budget` (R17).

## 0.0.5 - 2026-12-02

- Add `docs/briefs/0001-tasks.json`: brief 0001 broken into 15 tasks, 9 built by hand
  (bootstrap) and 6 by the runner, with a worker-run budget of 24 (4 for each runner
  task).
- t15-planner is a `stop` task: the planner skill decides when the owner is asked, so
  it is a stop rule in practice.
- Brief 0001: the worker-run brake is now a budget of 4 runs per task, kept in the tasks
  file; the owner raises it to resume a stopped run (R8, R17, owner decisions, tests).
- AGENTS.md: add the `## sousbot` section with sousbot's own stop list and map issue.

## 0.0.4 - 2026-12-02

- Brief 0001: deny rules committed by `sousbot init`, the planner in auto mode with
  allow rules, the runner's test run inside the workers' sandbox, and blocking hooks
  exiting with code 2.

## 0.0.3 - 2026-12-02

- Brief 0001: Codex reviews on every push, so the 10-minute wait for its 👀 reaction
  starts at the latest push, not when the PR opens.
- Brief 0001: how the runner recognises Codex's review, including a 👍 meaning
  "reviewed, nothing found", read from its `codex-review-state:v1` marker.

## 0.0.2 - 2026-12-02

- Add brief 0001: sousbot core loop (`docs/briefs/0001-core-loop.md`).
- The version test now reads the expected version from `pyproject.toml`, so a version
  bump no longer needs a test edit.

## 0.0.1 - 2026-12-01

- Add the Python package and `sousbot --version` command.
- Add one CLI test and CI on Windows and Ubuntu.
- Add setup instructions, agent rules, the MIT licence and source credits.
