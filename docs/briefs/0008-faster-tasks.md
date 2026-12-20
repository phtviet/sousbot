Status: Done | Version: 0.1.7 | Task PRs: #145, #146, #147, #148, #149, #150 | Real use: confirmed 2026-12-18; part 2 met on brief 0010's run (decision 0087)

# Brief: faster tasks

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
Each task takes about 50 minutes, and most of that is tests and waiting, not work.

- **The test suite is slow and runs serially.** About 1,200 tests take 675 s on the
  owner's 8-core Windows machine and 12 minutes on Windows CI (#138). The runner's
  re-check alone is 12 to 14 minutes of a go task. Brief 0007's go tasks t02 and t03
  took 48.1 and 49.3 minutes from their builder's start to their merge: builder about
  13, re-check 12 to 14, reviewer about 10, CI after the PR opened about 13. The cost is
  spread across the whole suite (about 0.44 s per test), which points to per-test
  set-up such as a fresh git repo per test.
- **Workers and tests compete with the owner's own use of the machine** at normal
  priority (#138).
- **No linter runs** (#139), so undefined names in untested branches and unused code
  are caught only by chance.
- **Three small repeated mistakes** (brief 0007's retro): text the runner posts to
  GitHub can carry the owner's home folder, which this public repo forbids (#140);
  workers' multi-line `python -c` commands break on PowerShell quoting (#142); and the
  checkpoint reviewer cannot read the brief and task list a checkpoint relies on (#141).
- **A builder commit that failed review is still published.** When a review's findings
  lead to a fix before the first push, the runner pushes both commits, so the failed
  one is public in the PR's history.

### Outcome
- Tests run in parallel, locally and in CI, with the same passed and skipped counts as
  a serial run. Workers keep running the full suite.
- Per-test git repos are copied from a template made once per session.
- The runner and everything it starts run at below-normal priority.
- Ruff checks the code in CI and workers run it before handoff.
- Before a task's first push, the runner squashes its commits into one with the same
  files, so a commit that failed review is never published. Every push and every merge
  needs the branch's files to equal the files the reviewer passed.
- The run log records each re-check and each push, so per-phase times can be reported.
- The home folder is replaced with `~` in all text the runner posts; workers avoid
  multi-line `python -c`; `sousbot review` copies the brief, task list and run evidence
  into a checkpoint folder; the to-tasks skill says how to size tasks to their overhead.

### Real-use check
Real-use check: brief 0009's run (GitHub inbox, brief reports, advisor handbook), run
from a checkout whose local main includes all of brief 0008. The owner checks; the
planner gathers the evidence at brief 0009's close-out and reports per-phase times for
every task whether or not part 1 passes: builder, re-check, reviewer, each fix round,
CI after the push, waiting for the merge, and planner waits. Evidence:
1. **Speed.** For each go task: from its builder's start (run log) to its merge (GitHub),
   minus planner waits (`waited_s` in the run log's decision records). The median is 30
   minutes or less. Fewer than two go tasks is inconclusive, and part 1 then waits for
   the next brief with go tasks.
2. **Review before push.** For every task, its first push record (run log) comes after
   its reviewer's run ended with no findings or with findings the planner accepted. Every
   task whose first push followed a pre-push fix round has a commit count of 1 in that
   record; if no task has a pre-push fix round, this item is inconclusive, not passed.
   No task is merged, by anyone, unless the merged head's tree equals the reviewed tree
   (shown as `Reviewed tree:` in the PR description and in R8's state excerpt). Any
   other case fails.
3. **No flaky tests.** On a failed runner re-check the planner triages as today (fix or
   stop). At brief 0009's close-out the planner checks every runner re-check failure
   (run log and re-check logs) and every failed CI run on a task PR: a test that fails
   on a commit and passes on the same commit elsewhere (CI on that commit, or a rerun of
   the CI job), or passes on the next re-check with no change to the test or the code it
   covers, is flaky. Any flaky test fails this part. With no re-check or CI failure in
   the whole run, this part passes: every re-check and CI run is an observation.
4. **Nothing skipped, and the small fixes hold.** At brief 0009's close-out the planner
   runs the suite on main serially (`uv run pytest -n 0`) and in parallel
   (`uv run pytest`): the passed and skipped counts are equal. No runner-posted comment or
   PR description in brief 0009 contains the home folder in the forms R7 covers (#140).
   No worker's Codex events log (under the run's `workers/` folder) shows a `python -c`
   command failing with `SyntaxError` (#142). Every brief 0009 checkpoint
   folder holds the brief and task list named on its `Brief:` and `Tasks:` lines, and no
   plan-reviewer report says it could not read them (#141). CI's Ruff step runs on every
   brief 0009 task PR. Any miss fails this part.

Brief 0007's real-use parts 2 and 3 are judged on this brief's run, so this brief starts
before brief 0007's box is ticked, as briefs 0003 to 0007 did.

### Serious harm
1. A task merged, by anyone, without a passing review of its final files or without
   green CI on its final commit.
2. Tests reported as passing that did not run: parallel runs that collect fewer tests,
   or a worker or CI quietly running a subset.
3. Flaky tests: false fix rounds, or a real failure dismissed as flaky.
4. The Ruff clean-up changing behaviour instead of only style or dead code.
5. Text the runner posts to GitHub still carrying the home folder in the forms R7 covers.
6. A stop task merged by anyone other than the owner or the advisor under the charter.
7. A one-way task merged by anyone but the owner.

R1 and R2 touch harms 2 and 3. R3 touches harm 4. R4 to R6 touch harms 1, 6 and 7.
R7 touches harm 5.

### Owner decisions
All answered by the owner on 2026-12-17 at this brief's interview.
- Effort is set to high for this session.
- Proposed-issue review at this brief's start: #138 and #139 kept (label `technical`
  added); #140, #141 and #142 folded into this brief; none dropped.
- Brief 0006's real-use box is ticked on the map issue; its Status line becomes
  `Real use: confirmed 2026-12-17` in the planning PR.
- **Order.** This brief (faster tasks: #138 and #139, with #140, #141 and #142) comes
  first; brief 0009 is the GitHub inbox (#106), brief reports (#104) and advisor handbook
  (#131). This supersedes decision 0073's line naming brief 0008, whose other part (the
  0.1.0 tag after brief 0007) is done.
- **Review stays before the push.** The owner considered opening the PR before the
  review (#138's item A), so CI runs alongside the reviewer, and running the reviewer
  alongside the re-check in a second worktree. Both were dropped: the first publishes
  commits before review, and the second saves at most about 4 minutes per review round
  against a second worktree and two-process state in the runner. Today's order stays:
  build, re-check, review, push, PR, merge.
- **Squash before the first push.** Before a task's first push, if the branch has more
  than one runner commit, the runner replaces them with one commit with the same files,
  so a commit that failed review is never published. Commits after the first push are
  added, never rewritten. The merge needs the PR head's files (its git tree) to equal the
  reviewed commit's, and the review's findings to be none or accepted.
- **Real-use target:** a median of 30 minutes, with per-phase times reported either way.
- **Early read at this brief's close-out:** the planner reports t04's per-phase times as
  an early read on speed. It is not the real-use check and passes or fails nothing.
- **Serious harm:** the list above, including harm 7, added by the owner.
- **Parallel tests:** `-n auto --maxprocesses 6` in `pyproject.toml`'s pytest settings,
  so CI's 4-core runners use 4 and the owner's 8-core machine uses 6; CI's workflow does
  not change for it. Workers keep running the full suite; no test-selection fallback is
  built. If t03's re-check takes more than 4 minutes (the manual check below), the
  planner asks the owner.
- **Dependencies:** pytest-xdist and Ruff are added to the dev group in `pyproject.toml`
  and locked in `uv.lock` in the planning PR (owner's OK to install them), since workers
  run offline and cannot add them.
- **Ruff:** pyflakes and pycodestyle errors only, as #139 proposed, selected explicitly
  as `E4`, `E7`, `E9` and `F` (the planner's wording: Ruff's documented default set is now
  a much longer list, https://docs.astral.sh/ruff/default-rules/, so "the defaults" would
  no longer mean these); clean-up, config and a CI step in one stop task;
  workers run `uv run ruff check` before handoff. `ruff format --check` and a type
  checker are out.
- **Priority:** the runner starts at below-normal priority on Windows (nice 10
  elsewhere), so the workers, re-checks and test runs it starts inherit it.
- **Six tasks**, with old t03 (priority) folded into t02.
- **Task levels and markings** (approved with this list): t03, t05 and t06 are stop
  (stop files), each `loosens a guard: no`; t01, t02 and t04 are go.

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- **The home-folder rewrite (R7)** guards honest mistakes. It covers the home folder
  from `Path.home()`, either slash direction, any letter case, and doubled backslashes as
  in escaped JSON, in every string of every payload sent through `gh_api`
  (`src/sousbot/github.py`), matched only where the folder ends at a path separator, a
  quote, whitespace or the end of the string, so a longer sibling folder name is left
  alone. Other forms (8.3 short names, `%USERPROFILE%`, `/c/Users/...`,
  WSL paths) rate P2 or lower. Hand-written planner posts stay covered by review
  checklist item 5.
- **The reviewed tree (R4)** is HEAD's tree when the reviewer starts, stored in task
  state with HEAD's SHA. The PR description shows `Reviewed tree: <tree sha>` (the
  reviewed commit itself may be squashed and never published) and the reviewer's handoff
  carries both as a runner note in its claims. No handoff schema field is added.
- **The squash (R5)** builds one commit with `git commit-tree` (HEAD's tree, the task
  base as parent, a message listing the rounds) and moves the branch with
  `git update-ref` naming the old HEAD, which per git's documentation refuses the update
  if the branch no longer points there (https://git-scm.com/docs/git-update-ref,
  https://git-scm.com/docs/git-commit-tree), so an interruption leaves either the old
  commits or the new one; t05's interruption tests check this. The push step refuses a dirty worktree or a branch with no commit over
  the base. "First push" means no push is recorded in the task's state.
- **The push check (R4)** was added at approval review (both reviewers): the owner's
  decision checks the tree at merge; checking it before every push as well means a commit
  made after the review, for example before a resumed push, is never published.
- **Run-log records (R6):** a `recheck` record (task, role, round, start, end,
  `duration_s`, test exit code, verified) and a `push` record (task, SHA,
  `commits_over_base`, `first`, time). Existing record types do not change.
- **Checkpoint file lines (R8):** `Brief: docs/briefs/NNNN-slug.md`,
  `Tasks: docs/briefs/NNNN-tasks.json` and, for a close-out, `Run: .sousbot/runs/<run-id>`,
  each at the start of a line. Briefs mentioned in prose are never matched. Paths must be
  relative and inside `docs/briefs/` (Brief, Tasks) or `.sousbot/runs/` (Run); anything
  else is refused. Like the plugin hooks, this guards the planner's honest mistakes, not
  deliberate evasion; bypasses that need a hand-crafted line rate P2 or lower.
- **The priority check** is read from t03's re-check log, the first re-check run by a
  runner that includes t02 (a runner's code is fixed when `task start` launches it).
  Per Microsoft's process-creation documentation, a process created without a priority
  flag by a below-normal process is below-normal too
  (https://learn.microsoft.com/windows/win32/procthread/process-creation-flags; not
  fetched here), and Python 3.12 on Windows has `subprocess.BELOW_NORMAL_PRIORITY_CLASS`
  (checked locally: 16384, which is `0x00004000`; it does not exist on Linux, so the code
  uses the hex constant). Whether Codex's Windows sandbox passes the priority on is unverified;
  if t03's log does not show below-normal, the planner asks the owner.
- **pytest-xdist behaviour**
  (https://pytest-xdist.readthedocs.io/en/stable/distribution.html): `-n auto` uses as
  many workers as there are physical CPU cores, `--maxprocesses` caps that count, and
  `-n 0` runs all tests in the main process. A serial run is therefore
  `uv run pytest -n 0`; `-p no:xdist` would leave the `-n` option in `addopts`
  unrecognised. The worker count each run uses is in pytest's output, and t01 quotes it.
  That `tmp_path_factory` is separate per xdist worker and that `pytest_report_header`
  prints under xdist are unverified; t02's tests and t03's re-check log show them.
- **`.ruff_cache/`** goes in `.gitignore` (t03), so `uv run ruff check` in a worktree never
  leaves files for the runner's `git add -A` to commit.
- **t06 combines** #141 and the task-sizing guidance (#138 comment B) for size only.
- **Order** t01 to t06, each after the one before: t01 and t02 make every later test run
  faster; t03 must land before t04 adds the worker rule to run Ruff; t05 changes the
  runner's own flow, so it runs late and brief 0009 is its first full use. The planner
  watches brief 0009's first go merge.
- **Worker-run budget 24:** 4 per task.
- **Versions:** patch bumps from 0.1.0: the planning PR is 0.1.1 and the tasks 0.1.2 to
  0.1.7.

### Not in scope
- Brief 0009: #104, #106 and #131.
- Opening the PR before the review, and running the reviewer alongside the re-check.
- A test-selection fallback (#138 step 4's fallback), unless the owner asks after t02.
- `ruff format --check` and a type checker.
- First-app readiness (#38, #43, #54, #69).
- Changing CI's workflow for parallel runs (the pytest settings cover it).
- Rewriting commits after the first push.
- Scrubbing hand-written planner posts in code.
- Any other open issue.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this.

### Required behavior

**Tests (`pyproject.toml`, `tests/`)**

1. **Parallel runs (#138).** `pyproject.toml`'s `[tool.pytest.ini_options]` gains
   `addopts = "-n auto --maxprocesses 6"` (pytest-xdist is already in the dev group and
   lock). Every test passes under parallel runs. A test that is not parallel-safe (it
   shares the working folder, environment variables, git config or fixed files) is
   fixed to use its own temporary state. If that cannot be done, the builder sets its
   status to `blocked` with a question naming the test; it does not use `xdist_group`,
   change `addopts` or add a locking dependency. The builder runs the suite once serially
   (`uv run pytest -n 0`) and five times in parallel (`uv run pytest`); every parallel run
   passes with the same passed and skipped counts as the serial run, and all six summary
   lines, wall times and worker counts go in the handoff's claims as quotes. Test-run
   output stays in the console or under `.tmp`; no output file is added to the diff.
2. **Cheaper test repos and lower priority (#138).** In `tests/conftest.py`, the git
   repos tests build are copied from a template made once per session (per xdist
   worker) under pytest's `tmp_path_factory`, instead of running `git init` and the setup
   commits for every test. A test still gets a fresh repo of its own. Before the change
   the builder profiles one slow end-to-end test, with any profile output under `.tmp/`
   or pytest's temporary folders and none of it in the diff, and reports the before and after serial
   suite times (`uv run pytest -n 0`) in the handoff. In `src/sousbot/background.py`, `spawn_detached` starts
   the process at below-normal priority: the below-normal priority class (`0x00004000`,
   written as a hex constant like the module's other flags, since `subprocess` defines
   it only on Windows) in its creation flags on Windows, and niceness raised by 10 elsewhere. A `pytest_report_header` hook in
   `tests/conftest.py` prints one line naming the test process's priority (Windows
   priority class, or niceness elsewhere).

**Ruff (`pyproject.toml`, CI)**

3. **Ruff (#139).** `pyproject.toml` gains `[tool.ruff.lint]` with
   `select = ["E4", "E7", "E9", "F"]` (pyflakes and pycodestyle errors). Existing warnings
   are fixed without changing behaviour. `extend-exclude` lists `.uv-python`,
   `.uv-cache`, `.tools` and `.tmp`, the worktree folders git ignores only through its
   own exclude file. These are never fixed silently; each gets `# noqa: <code>` with a
   reason and is listed in the handoff's `questions` (status stays `done`); the PR note
   says the planner answers them in a PR comment before anyone merges: an undefined name (F821), since fixing it changes what the line does; an
   unused import that may be a re-export or a side-effect import (in `__init__.py`, or
   one named in `__all__`); and any warning in a stop file other than an unused import
   or unused variable. Every changed stop file is listed in the handoff with its
   changes. `.gitignore` gains `.ruff_cache/`. `.github/workflows/ci.yml` runs
   `uv run ruff check` as a step before `Run tests`. `uv run ruff check` exits 0 on the
   branch.

**Review before push (`engine.py`, `merge.py`, `prbody.py`, `gitops.py`)**

4. **Reviewed tree, push check and merge check.** When the reviewer starts, the runner
   records HEAD's SHA and tree (`git rev-parse HEAD^{tree}`) in task state. The
   reviewer's handoff carries `runner note: reviewed commit <sha>, tree <tree>` in its
   claims, and the PR description shows `Reviewed tree: <tree>`. `step_push` pushes only
   when HEAD's tree equals the reviewed tree and the latest review's findings are none
   or were accepted by a planner decision; otherwise it fails with the reason
   `branch files differ from the reviewed tree; not pushing` (or the unsettled-review
   reason) and publishes nothing, also on a resume after an interrupted or failed push.
   `step_merge` (`src/sousbot/merge.py`) merges, and sends a stop-level "ready for your
   review", only when the PR head's tree equals the reviewed tree and the review is
   settled in the same way; otherwise it stops with
   `PR files differ from the reviewed tree; do not merge as is; an owner fix round
   re-reviews it` (or the unsettled-review reason) and never merges. A task with no recorded reviewed tree
   (state from before this change) stops with that reason rather than pushing or
   merging.
5. **Squash before the first push.** In `step_push`, when no push is recorded in the
   task's state and the branch has more than one commit over the task base, the runner
   replaces them with one commit: `git commit-tree` with HEAD's tree, the task base as
   parent and a message `<task id>: squashed before first push (rounds: builder, fixer
   (fix round 1), ...)`, then `git update-ref` of the branch with the old HEAD as the
   expected value. The tree is unchanged, so the secrets scan, the stop level and the
   handoffs stay valid. The push step refuses a dirty worktree, or a branch with no
   commit over the base, with a failure naming the reason. After the first push no
   commit is rewritten. An interruption before or after `update-ref` resumes to a
   correct push. The push check in R4 runs after the squash and before every push.
6. **Run-log records.** After each runner re-check, the run log gets a `recheck` record:
   task, role, fix round, start, end, `duration_s`, test exit code and verified. After
   each successful push, a `push` record: task, SHA, `commits_over_base`, `first` (true
   for the task's first push) and time.

**Worker text (`github.py`, `prompts.py`)**

7. **Home folder and worker rules.** `gh_api` (`src/sousbot/github.py`) replaces the
   home folder with `~` in every string of its payload before writing the JSON input
   file: the folder from `Path.home()`, matched in any letter case, with either slash
   direction, and with doubled backslashes, only where it ends at a path separator, a
   quote, whitespace or the end of the string. Handoff comments, PR descriptions and
   notices are covered because they all go through `gh_api`. `_rules` in
   `src/sousbot/prompts.py` adds: for Python longer than one simple expression, pipe a
   here-string to `uv run python -`, never `python -c`; if a script file is unavoidable,
   delete it before handoff, since the runner commits every file left in the worktree.
   When the repo configures Ruff (its `pyproject.toml` has a `[tool.ruff` section), the
   rules also say to run `uv run ruff check` before handoff and report its result; an app
   repo without Ruff does not get that line, since workers cannot install it. Both
   appear in the builder, reviewer and fixer prompts.

**Checkpoints and task sizing (`review.py`, skills)**

8. **Checkpoint files (#141).** `sousbot review <checkpoint.md>` (with or without
   `--prepare-only`) reads lines in `checkpoint.md` that start with `Brief: `, `Tasks: `
   or `Run: ` and copies the named brief and task list into the checkpoint folder. For a
   `Run:` line it copies the run's `run-log.jsonl` and writes `state-excerpt.md` (per
   task: level, base SHA, round bases, fix round, PR number, reviewed commit and tree,
   last pushed SHA), with the home folder replaced by `~` in both. Paths must be
   relative to the repo root and inside `docs/briefs/` (`Brief:`, `Tasks:`) or `.sousbot/runs/` (`Run:`);
   an absolute path, a `..` path or one elsewhere is refused. A refused or missing path
   makes the command exit non-zero with a message naming it, before any reviewer
   starts. Briefs mentioned
   anywhere else in the text are not matched. `skills/planner/review.md` tells the
   planner to add these lines whenever the named file exists (an interview round held
   before the brief is written has none) and stays under 150 lines.
9. **Task sizing.** `skills/to-tasks/SKILL.md` says each task carries a fixed overhead
    (worktree set-up, re-check, review and CI), so related small low-risk changes go in
    one task rather than several, while tasks stay small enough to review; it stays
    under 150 lines.

**Planning PR (not a task)**

10. Decision records `docs/decisions/0075-brief-order-after-tag.md` (supersedes 0073,
    which gains `Superseded by:`), `0076-squash-before-first-push.md` and
    `0077-parallel-tests.md`; CONTEXT.md gains "reviewed commit"; brief 0006's Status
    line; pytest-xdist and Ruff in the dev group and `uv.lock`; version 0.1.1 in
    `pyproject.toml`, `uv.lock` and `.claude-plugin/plugin.json`, with a CHANGELOG entry.
11. The folded issues (#140, #141, #142) and the kept ones (#138, #139) get a comment
    linking this brief once the planning PR exists.

### Chosen design
- **Parallel runs through pytest settings (R1)** over flags in CI's workflow: the same
  command runs everywhere, and the workflow (a stop file) does not change. The cap of 6
  leaves the owner two cores.
- **Full suite every time (R1)** over test selection: selection can miss tests, which is
  harm 2. Revisit only if t03's re-check takes more than 4 minutes.
- **Template repos (R2)** because the cost is spread evenly (about 0.44 s per test);
  profiling first so the saving is measured, not assumed.
- **Priority at the runner's launch (R2)** so every child inherits it with one change.
- **Review before push (R4, R5)** over opening the PR early or reviewing alongside the
  re-check: nothing is published before review, and no second worktree enters the
  runner's core loop.
- **Squash by tree (R5)** over a soft reset: atomic, so an interruption cannot leave a
  reset branch with staged changes; and the tree is unchanged, so the review, the
  secrets scan and the stop level still describe what is pushed.
- **Push and merge checks by tree (R4)** over by SHA: the squash changes the SHA but not
  the files. Checking before every push, not only at merge, means a commit added after
  the review (for example before a resumed push) is never published.
- **Scrub at `gh_api` (R7)**, the one place all runner text leaves for GitHub.
- **Explicit file lines (R8)** over matching briefs in prose, which would copy the wrong
  file or refuse a checkpoint that mentions a brief in passing.

### Constraints for the future
- The suite runs in parallel and gives the same passed and skipped counts as a serial
  run.
- No commit is published before the reviewer has passed it; after the first push,
  commits are only added.
- The runner pushes, merges, or asks a person to merge, only when the branch's tree
  equals the reviewed tree and the review is settled.
- All runner text to GitHub goes through `gh_api`, which removes the home folder.
- Free text to GitHub goes through `gh_api` with a JSON body file.

### Tests (red/green, offline)
- **R1:** the full suite passes with `uv run pytest` (parallel) and with
  `uv run pytest -n 0` (serial), with equal counts; the handoff quotes them; no
  test-output file is in the diff.
- **R2:** `tests/test_task_start.py` (or a new `tests/test_background.py`) shows
  `spawn_detached` passes the below-normal flag (`0x00004000`) on Windows and raises niceness
  elsewhere (with `subprocess.Popen` replaced by a fake); the session header line shows
  a priority; a test shows two tests get separate repos copied from one template.
- **R3:** `uv run ruff check` exits 0; `tests/test_plugin.py` or a new test shows
  `.github/workflows/ci.yml` runs `uv run ruff check` before the tests, `pyproject.toml`
  selects exactly `E4`, `E7`, `E9` and `F`, and `.gitignore` lists `.ruff_cache/`.
- **R4:** `tests/test_merge.py`: a go task whose PR head tree equals the reviewed tree
  merges; one whose tree differs stops with the reason and is not merged; one with no
  recorded reviewed tree stops; a stop-level task reaches "ready for your review" only
  when the trees match; accepted findings count as settled. `tests/test_engine.py`: a
  clean commit added after the review (and one added before a resumed push) is refused
  by the push check and nothing is pushed. `tests/test_pr_step.py`: the description
  shows `Reviewed tree: <tree>`.
- **R5:** `tests/test_engine.py` (or `tests/test_pr_step.py`): a branch with a builder
  and a fixer commit is pushed as one commit with the same tree and the base as parent;
  a branch with one commit is pushed unchanged; a second push adds commits without
  rewriting; a dirty worktree and a branch with no commit over the base are refused; a
  run interrupted after `commit-tree` and one interrupted after `update-ref` each resume
  to one correct pushed commit.
- **R7:** `tests/test_github.py`: a payload whose strings hold a made-up home folder in
  both slash directions, another letter case and with doubled backslashes is written
  with `~`, and a longer sibling folder name (the home folder plus extra letters) is
  left unchanged; `tests/test_worker.py`: the builder, reviewer and fixer prompts carry the
  `python -c` rule with the delete-before-handoff line, and carry the
  `uv run ruff check` rule for a repo whose `pyproject.toml` has `[tool.ruff` and not for
  one without it.
- **R6:** `tests/test_engine.py`: a re-check appends a `recheck` record with the listed
  fields; a first push and a later push append `push` records with `first` true and
  false.
- **R8:** `tests/test_review.py`: a made-up checkpoint with `Brief:`, `Tasks:` and `Run:`
  lines gets the brief, task list, run log and state excerpt copied, with a made-up home
  folder replaced by `~`, and the excerpt carries the reviewed tree and last pushed SHA;
  a missing named file, an absolute path, a `..` path and a path outside the two
  folders each exit non-zero naming it; a brief named only in prose is not copied. `tests/test_plugin.py`: `skills/planner/review.md` names
  the lines and stays under 150 lines.
- **R9:** `tests/test_plugin.py`: `skills/to-tasks/SKILL.md` carries the sizing guidance
  and stays under 150 lines.
- **R10:** `tests/test_decisions.py` passes on the new records and the supersede pair.

Manual checks (not tests):
- t01's runner re-check runs the branch's parallel settings inside Codex's Windows
  sandbox, which nothing has tested. If it fails because xdist cannot start its workers
  there (not a test failure), the planner does not choose fix or stop alone: it asks the
  owner, with the re-check log as evidence.
- At t03's stop the planner answers each question in t03's handoff in a PR comment
  before the owner or advisor merges.
- t03's re-check log (the first run by a runner that includes t02) shows the
  below-normal header line; if not, the planner asks the owner.
- t03's re-check duration, read as the gap between its builder's end and its reviewer's
  start in the run log (the re-check plus a few seconds of runner work, minus any
  planner wait in that gap; the `recheck` record arrives only with t05): above 4 minutes
  (240 s), the planner asks the owner about test selection.
- At this brief's close-out the planner reports t04's per-phase times as an early read
  on speed, labelled as not the real-use check: builder, re-check (read as the gap
  between builder end and reviewer start, since t04 runs before t05's `recheck` and
  `push` records exist), reviewer, push to PR, CI, and planner waits, from the run log
  and GitHub's PR and check times. t04 is the first go task to run with t01's parallel
  tests and t02's template repos.
- The real-use check above, at brief 0009's close-out.

### Tasks
See [0008-tasks.json](0008-tasks.json).
