Status: Done | Version: 0.0.31 | Task PRs: #7, #8, #9, #10, #11, #12, #13, #14, #15, #17, #21, #23, #24, #26, #28, #31 | Real use: pending owner confirmation

# Brief: sousbot core loop

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
Building with coding agents today means running each step of the playbook by hand:
pasting prompts, starting builders and reviewers, rechecking their claims, triaging
findings and merging. The steps are proven, but the owner's time goes on moving work
between agents rather than on decisions only the owner can make.

### Outcome
From one command in Claude Code, an approved brief is split into tasks the owner
approves once, and then each task is built, rechecked, reviewed, fixed, merged and
logged without the owner, stopping only for business questions, stop-level changes
and anything the brakes catch. When the last task merges, a close-out PR is waiting.

### Real-use check
The runner builds sousbot's own remaining tasks through the full loop. That is the
freeze gate for v0.1.

### Serious harm
1. A stop-level action (a live write, a delete, a push to main, a change to hooks or
   stop rules) happening without a person.
2. Work reported as done or verified when its tests did not run or did not pass.
3. A run that is stuck or stopped without anyone being told.

Reviewers triage findings against these three.

### Owner decisions
- The planner (a Claude Code session) decides; the runner (`sousbot`) executes. (R7 to R18)
- The owner approves each task list once before a run. (R22)
- Tasks run one at a time, each in its own git worktree and branch. (R8)
- The worker-run budget is 4 runs per task, stored in the tasks file so the owner
  can raise it. When it runs out, the run stops and posts on the map issue; once the
  owner raises it, the run resumes. (R17)
- Run progress lives on the owner's PC; the work itself lives on GitHub; the approved
  task list is committed so a run can resume on any machine at task level. (R18, R19)
- Runs start from a slash command; the planner waits in bounded chunks. (R9, R22)
- The runner merges "go" PRs from the first project on; "stop" PRs are always the
  owner's. (R16)
- Workers cannot push: the sandbox blocks network and writes outside the worktree. (R11)
- A fresh fixer for each fix round, not the builder resumed. (R11)
- Questions only the owner can answer pause the run and are posted in the session and
  on the map issue. (R15)
- Handoffs are JSON checked against a schema; the command log comes from Codex's own
  events. (R13)
- A stop list of path globs and commands in each app's AGENTS.md, checked in code. (R6, R12)
- Three hooks in v0.1: secrets, protected push, stop commands. (R20)
- Static "never" rules are Claude Code deny rules committed to each app repo, checked
  before auto mode; hooks cover what deny rules cannot, such as secrets in a diff. (R3, R20)
- The planner session runs in auto mode, with allow rules for `sousbot`, `git` and `gh`,
  so approvals never stall a run. (R2, R3, R22)
- Pushes to `main` are blocked by a git pre-push hook committed in `.githooks/` and
  enabled with `core.hooksPath`; it covers every push from a clone, including the
  runner's, which Claude Code's deny rules and hooks never see. The runner refuses to
  start a task without it, and pushes only `task/` branches itself. (R2, R3, R8, R10)
- A Codex review that fails (for example at the usage limit) stops the task for the
  owner; it is neither "never started" nor "running". (R16)
- More than 10 files in a task is a warning with a stated reason, not an error; the run
  log compares planned and actual files. (R6, R19)
- The runner's own test run executes code nobody reviewed (dependencies, test
  scripts), so it runs inside the same sandbox as the workers where the system allows
  it, and says so when it cannot. (R12)
- Installed as a Claude Code plugin, with a terminal route as well. (R1 to R3)
- Three planning skills: interview, to-brief, to-tasks. (R21)
- Every brief has a real-use check line, decided by the owner. (R21)
- The planner opens a close-out PR after the last task. (R23)
- The run log records each worker run and the whole run, including time paused for
  the owner. (R19)
- The first tasks are built by hand with the playbook until the runner can take one
  task end to end; after that the runner builds the rest. (Tasks)

### Not in scope
- Running tasks in parallel, cloud workers, GitHub triggers, the project board.
- A second review stage, size routing, per-app verification skills, CONSTRAINTS.md
  checks, weakened-test detection, evals.
- Codex or any other tool as the planner; local or cheap models as workers.
- The maintenance flow.
- Testing on macOS (CI runs the unit tests on Ubuntu, but real runs are Windows only).

- Codex's review runs on every push (repo setting "On every push"): no 👀 reaction
  within 10 minutes of the latest push means Codex is not running, so a "go" PR merges
  with the note "no Codex review"; 👀 seen means wait for its review, up to 30
  minutes. (R16)
- "Later" findings are listed in each task's PR comment, gathered into the close-out
  PR, and become GitHub issues only when the owner approves. (R23)

### Open questions for the owner
- None.

## Contract
For agents: build and review against this. It may be as long as it needs to be.

### Required behavior

**Install and setup**

1. The repo is a Claude Code plugin marketplace. `/plugin marketplace add phtviet/sousbot`
   then `/plugin install sousbot@phtviet` installs the plugin, which contains the
   `/sousbot:run` and `/sousbot:setup` commands, the planner and planning skills
   (R21, R22) and the hooks (R20).
2. `sousbot setup` (and `/sousbot:setup`, which runs it) checks that `uv`, `gh`
   (logged in), `codex` (logged in) and `claude` are available. For each missing item
   it prints the item and the exact command that fixes it, and exits with code 1.
   When the plugin is missing, it asks before running `claude plugin marketplace add`
   and `claude plugin install`. It also checks that Claude Code's auto mode is
   available and says how to turn it on if not, and reports whether GitHub enforces a
   rule protecting `main` (a ruleset or branch protection); if not, it suggests adding
   a ruleset, or GitHub Pro for a private repo. With everything present it prints
   "sousbot setup: OK" and exits 0. It never installs anything without asking.
3. `sousbot init`, run inside a git repo:
   - adds a `## sousbot` section to AGENTS.md (creating AGENTS.md if absent) with empty
     `stop-files` and `stop-commands` lists;
   - adds `.sousbot/` to `.gitignore`;
   - enables the pre-push hook that blocks pushes to `main` and `master`: when the repo
     has no git hooks of its own and no `core.hooksPath` setting, it copies sousbot's
     `.githooks/pre-push` into the repo's `.githooks/` and runs
     `git config core.hooksPath .githooks`; when the repo already has hooks or a
     `core.hooksPath` setting, it prints what it would change and asks before changing
     anything, because pointing git at another folder would switch existing hooks off;
   - adds to the committed `.claude/settings.json` (creating it if absent): deny rules
     for reading `.env` files and SSH keys, pushing to `main` or `master`, and force
     pushes; and allow rules for `sousbot`, `git` and `gh` commands, so the planner's
     auto mode is not interrupted. Existing rules are kept; only missing rules are added;
   - never overwrites existing content: if a file exists with different content where
     it would write, it prints the difference and changes nothing for that file;
   - running it twice changes nothing the second time;
   - outside a git repo it exits 1 with "not a git repository".
4. `sousbot --version` prints `sousbot X.Y.Z` (already exists; keep it working).

**Task lists**

5. A task list is `docs/briefs/NNNN-tasks.json`, committed to the repo. Each task has:
   `id`, `goal`, `done_when`, `files` (paths it expects to touch), `depends_on` (task
   ids), `level` (`go` or `stop`) and `test_command`.
6. `sousbot tasks check <file>` exits 1 and names the task and field for each error:
   a missing or empty field; an unknown id in `depends_on`; a dependency cycle; a task
   whose `files` match a stop-files glob but whose level is `go`; a task with more than
   10 files and no `wide_reason`. A task with more than 10 files and a `wide_reason`
   (one line on why it cannot be split) passes with a warning naming the task, so the
   owner sees it when approving the list. When valid it prints "N tasks OK" (and any
   warnings) and exits 0.

**Running a task**

7. The planner never edits code. It writes task lists, reads handoffs, triages
   findings, makes rulings and talks to the owner. Everything else is the runner,
   except the close-out PR (R23), which the planner opens itself and which edits
   only documentation.
8. `sousbot task start <tasks-file> <id>`:
   - refuses (exit 1, with the reason) when: a task it depends on has no merged PR;
     a `STOP` file exists at the repo root; the worker-run budget in the tasks file is
     used up; an open PR for this task already exists from another run; the pre-push
     hook that blocks pushes to `main` is not active in this clone;
   - when the task's PR is already merged, reports "already merged" and exits 0;
   - otherwise creates a worktree at `.sousbot/worktrees/<id>` on a new branch
     `task/NNNN-<id>` from `origin/main`, starts the task as a background process that
     keeps running after the command returns, and returns within 5 seconds.
9. `sousbot task wait <id> [--timeout 540]` returns within the timeout plus 5 seconds
   with one status: `running` (with the current step, elapsed time and last activity),
   `needs_planner` (with what is needed: a triage or a ruling), `done`, `stopped`
   (with the reason) or `failed` (with the error). Output is at most 20 lines; `--json`
   gives the same as JSON.
10. A task moves through these steps: build, recheck, review, triage (by the planner,
    through `sousbot task decide <id> <file>`), fix, then recheck and review again;
    after review passes: push, open PR, wait for CI and Codex's review, triage Codex's
    findings, then merge or stop (R16). Fixes after Codex's review count toward the
    same limit of 3 fix rounds. The runner pushes only `task/` branches, with an exact
    refspec, and never `main` or `master`.
11. Workers are started with `codex exec`, a fresh session each time (never `resume`),
    in the task's worktree, with the sandbox allowing writes only inside the worktree
    and no network access, `--json` events saved to the run folder, and
    `--output-schema` set to the handoff schema. Builders and fixers run at medium
    reasoning, reviewers at high. The reviewer returns findings ranked P0 to P3.
    On Windows, where the sandbox cannot read the owner's profile, the runner first gives
    the worktree its own toolchain (a copy of uv, a uv-managed Python, the uv cache and a
    temp folder, all inside the worktree and excluded from git) and points the workers'
    `PATH`, uv settings and `TEMP` at it.
12. Recheck, done by the runner itself after every build and fix:
    - runs the task's `test_command` in the worktree and records the exit code. The
      test run executes code nobody reviewed (dependencies, scripts), so it runs inside
      the same sandbox as the workers (writes only inside the worktree, no network),
      for example through Codex's own sandbox command if it offers one. Where no
      sandbox is available on the system, the run goes ahead, the handoff records
      `recheck_sandboxed: no`, and the README's honesty ledger states the risk;
    - compares the changed files with the stop-files globs; any match sets the task's
      level to `stop`, and nothing can set it back to `go`;
    - scans the diff for secrets (key and token patterns) and stops the task on a match;
    - validates the handoff against the schema; an invalid handoff is retried once with
      a fresh worker, then the task stops.
13. A handoff is JSON with: task id, role, status (`done`, `blocked`, `failed`), files
    changed, the worker's claims (labelled as claims), the commands actually run with
    exit codes (taken from the `--json` events, not from the worker), `verified_by_runner`
    (`yes` only when the runner's own test run passed), questions and suggested
    follow-ups. Worker prompts forbid quality words ("successful", "comprehensive")
    without quoted evidence. Each handoff is rendered as markdown and posted as a PR
    comment once the PR exists.
14. Stall detection, judged by real work rather than elapsed time: a worker is a
    likely stall when it produces no new events for 10 minutes while no command is
    running, or when a single command has been running for more than 30 minutes. The
    task then goes to `needs_planner` with "likely stall", the elapsed time and the
    last event; the planner chooses retry (a fresh worker) or stop.
15. When the planner needs the owner, the run pauses and the question is posted on the
    map issue (and shown in the session) with the options and a recommended answer.
    When a task has been in `needs_planner` for 30 minutes with no planner command,
    the runner posts "waiting for the planner" on the map issue.
16. Merge: the runner squash-merges when the level is `go`, CI has passed, the recheck
    is clean, and Codex's review either has no unresolved P0 or P1, or never started
    (no 👀 reaction within 10 minutes of the latest push, in which case the merge
    commit and a PR comment say "no Codex review"). Once 👀 appears, the runner waits
    up to 30 minutes for the review; past that, the task stops for the owner.
    Codex posts as `chatgpt-codex-connector[bot]`. The runner reads Codex's review from
    the hidden `codex-review-state:v1` JSON marker in its summary comment: the review
    counts only when its `commit_sha` equals the PR's latest commit and its `status` is
    `completed`; `has_unresolved_findings` false means "reviewed, nothing found". The
    emoji are only a fallback when there is no marker: 👀 means started (and is removed
    when done), 👍 means nothing found. Findings arrive as review comments; on GitHub
    Codex flags only P0 and P1. A review whose `status` is `failed` (for example when
    the Codex review quota is used up) stops the task for the owner with Codex's
    reason, and the PR stays open; it never counts as "no Codex review". After
    merging, it deletes the remote branch and removes the worktree. A `stop` task ends as `stopped` with
    "ready for your review", and its PR stays open for the owner.
17. Brakes, enforced by the runner: a 4th fix round is refused (the task stops); a
    worker run past the worker-run budget is refused (the run stops); a `STOP` file
    halts the run at the next step boundary. Every brake posts its reason on the map
    issue. The budget is the `worker_run_budget` field of the tasks file, set to 4 runs
    for each task the runner builds when the list is written; the owner raises it by
    editing that field. Once the budget has room again, `sousbot task start` resumes the
    stopped task from the step where the brake stopped it.

**State and logs**

18. Each fact has one owner. The runner's progress (task, step, round) is in
    `.sousbot/runs/<run-id>/state.json`, written atomically (write to a temporary file,
    then rename), with handoffs in `handoffs/` and the log in `run-log.jsonl`. Whether
    a task is done, and the state of PRs, CI and reviews, are always read from GitHub,
    never from a local copy. A task that was mid-flight on another machine restarts
    from its beginning.
19. `run-log.jsonl` has one record per worker run (role, task, start, end, duration,
    turns, input and output tokens from Codex's events, exit result, verified) and one
    summary record per run (total time, fix rounds, stops, time paused waiting for the
    owner). Each task's record lists its planned files and the files it actually
    changed, so the retro can see tasks that grew past their plan.

**Hooks**

20. The plugin's hooks block, in repos that have a `## sousbot` section in AGENTS.md
    only (elsewhere they do nothing): `git push` to `main` or `master`; `git commit`
    when the staged diff matches a secret pattern; any command matching the
    stop-commands list. A blocked action prints which rule blocked it. Hooks that block
    exit with code 2, the code that makes Claude Code stop and go back; exit code 1
    does not block.

**Skills**

21. Planning skills, each short (under 150 lines):
    - `interview`: reads the request and existing files first; asks in rounds, each
      round the decisions the rest depend on; tags each question BUSINESS or TECHNICAL
      with a recommended answer; stops when no decision is left open; the real-use
      check is always a BUSINESS question.
    - `to-brief`: writes the brief in this template, including the Real-use check line.
    - `to-tasks`: turns an approved brief into a task list (R5) and runs
      `sousbot tasks check` on it.
22. `/sousbot:run <brief>` loads the planner skill, which: runs to-tasks; shows the
    task list and waits for the owner's approval; commits the approved list by PR;
    then for each task in order runs `task start` and loops on `task wait` until the
    task is done, stopped or needs it, never ending its turn while a task is running.
    The planner runs at high effort, in auto mode.
23. After the last task merges, the planner opens a close-out PR: the brief's Status
    set to Done with the version and PR numbers, a CHANGELOG entry, proposed VISION
    updates and retro proposals (mistakes that repeated, each with a suggested test or
    rule), a Follow-ups section gathering every "later" finding from the brief's PRs
    with duplicates merged and a proposal for which become GitHub issues, and asks the
    owner for an estimate of hands-on minutes. VISION and AGENTS.md changes, and the
    issues, wait for the owner's approval; approved issues are then created and
    skipped follow-ups keep their reason in the close-out. The map issue gets an "in real use?"
    checkbox with the brief's real-use check.

### Chosen design
Hybrid, following Cursor's orchestrate: an agent session plans and decides; a script
with a JSON state file runs the mechanical loop (start workers, wait, recheck, save
handoffs, enforce brakes). Rejected: a pure agent loop (drifts over long runs; brakes
would be words, not code) and a pure script that calls the agent for each decision
(surprises it does not model become stops for the owner).

### Constraints for the future
- One worktree per task, so running tasks in parallel later needs no redesign.
- Workers are called through one interface (role, prompt, schema, sandbox), with
  `codex exec` as its first implementation, so other tools can be added.
- The handoff schema carries a version number.
- The rule that each fact has one owner (R18) holds when cloud workers are added.

### Tests (red/green, offline)
All tests run offline with a fake `codex` and a fake `gh` (small scripts on the PATH
that return canned events, handoffs and GitHub responses).
- `tasks check`: each error case in R6 fails with the right task and field named; a
  valid list passes.
- Stop list: globs match and miss as expected; a `go` task touching a stop file is
  set to `stop` and stays `stop`.
- Steps: a task with a passing build and clean review merges; one with findings goes
  through triage and a fix round; a 4th fix round is refused; a worker run past the
  budget is refused and the run stops, and after the budget is raised `task start`
  resumes the task; a `STOP` file halts at the next step.
- Recheck: a failing test sets `verified_by_runner` to `no` even when the handoff
  claims the tests passed; a secret in the diff stops the task; an invalid handoff is
  retried once, then stops.
- Waiting: `task wait` returns within its timeout plus 5 seconds in every status; a
  worker with no events past the stall limit gives `needs_planner` with "likely stall".
- Resume: tasks whose PRs are merged are skipped; an open PR from another run is
  refused; a crash mid-write leaves a readable `state.json`.
- Init: running twice changes nothing; an existing different file is never
  overwritten; outside a git repo it exits 1.
- Setup: each missing tool is reported with its fix command and exit code 1; it says
  whether GitHub enforces a rule protecting `main`.
- Init: the pre-push hook is enabled in a repo without hooks; in a repo that already
  has hooks or a `core.hooksPath` setting, nothing changes without a yes.
- Start: `task start` refuses when the pre-push hook is not active.
- Merge: a Codex review with status `failed` stops the task and never merges it.
- `tasks check`: more than 10 files with a `wide_reason` passes with a warning; without
  one it fails. The run log records planned and actual files.
- Init: the deny and allow rules are added to `.claude/settings.json` once, existing
  rules are kept, and a second run adds nothing.
- Recheck: the handoff records whether the test run was sandboxed.
- Hooks: every blocking hook exits with code 2.
- Hooks: a push to main, a secret in a commit and a stop command are each blocked in
  a sousbot repo and allowed in a repo without the `## sousbot` section.

Checked by hand during the self-build, and recorded in the run log notes:
- Whether the runner's test run can use a sandbox on Windows, and how.
- That an overnight run is never stalled by a permission prompt in the planner session.
- Whether automatic reviews fire when a PR first opens. On PR #4, the review on push
  ran automatically (👍 plus an updated `codex-review-state:v1` marker for the latest
  commit), but no review ran when the PR opened.
- Whether Claude Code reliably wakes the planner when a background command finishes;
  if it does, the planner may use that in place of `task wait` loops.
- Two or three of the planner's hardest decisions rerun at max effort, compared with
  high on quality and usage.

### Tasks
The approved task list is [0001-tasks.json](0001-tasks.json).

Bootstrapping: tasks are built by hand with the playbook prompts until the runner can
take one task through build, recheck, review and a saved handoff. From then on, the
runner builds the remaining tasks.
