Status: Done | Version: 0.0.80 | Task PRs: #119, #120, #121, #122, #123, #124, #125, #126 | Real use: pending owner confirmation

# Brief: runner output and start checks before the freeze

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
Before the 0.1.0 tag, the runner still tells the owner things that are wrong or hard to
read, and can start work from stale code:

- **PR text.** Titles are cut mid-word. Every fix handoff is labelled "attempt 1". The
  same follow-up can appear twice with different spacing or case. The Door line can say
  one-way with nothing saying which handoff set it (#31, a small go task). A task that
  is done still reports step `pr_open`. There is no place in the PR description for text
  the brief requires there, so in brief 0003 the planner posted a required reason as a
  comment instead (#82).
- **A stop on a failed or timed-out Codex review** says `CI: not checked` without saying
  why, because the merge step stops before it reads CI. Brief 0005's real-use check
  fails on that wording.
- **`sousbot closeout` crashes on Windows** when PR text holds a character the console
  cannot print. Codex's summary comment, now on every PR, contains one, so every Windows
  close-out hits it.
- **Merged into what.** `task start` treats a task as merged if any PR from its branch
  merged, whatever branch that PR went into, so a dependency merged elsewhere could let
  the next task start out of order.
- **Stale code.** `task start` reads the tasks file and runs the runner from the local
  checkout. In brief 0002 four tasks ran on a local main that was behind `origin/main`.
- **Guards.** `gh repo delete` is only asked about, not denied. The planner's
  fast-forward commands are not on the allow list, so they prompt.
- **The 10-file limit** counts the four release files every task must list, leaving six
  for the task's own work.
- **Merge waits.** Every stop task waits for the owner to merge. The owner wants an
  advisor to take that work between a brief's start and end, under written rules.

### Outcome
- Task PRs have whole-word titles, fix handoffs labelled by role and fix round, no
  repeated follow-ups, a Door line that says which handoff set it, and a section for
  text the brief requires. A done task reports its final step.
- A stop on a failed or timed-out review gives the CI result.
- Every `sousbot` command prints any character on Windows.
- `task start` counts only PRs merged into main, and refuses to start from a checkout
  that is missing commits on `origin/main`, naming the commands that fix it.
- `gh repo delete` is denied. `git switch main`, `git merge --ff-only origin/main` and
  `git pull --ff-only` are allowed.
- The four release files no longer count toward the 10-file limit.
- The advisor charter is in force from this brief's build: the advisor may merge stop
  tasks marked "loosens a guard: no" at approval, and leaves a comment that says so.

### Real-use check
Real-use check: the later tasks of brief 0006 and its close-out. The owner checks.
Evidence: (1) every task PR opened from a checkout whose local main already included
the output fixes (R2 to R6) has a whole-word title, fix handoffs labelled by role and
fix round, and a Door line that matches the handoffs; fewer than two such PRs makes
this part inconclusive, not passed; (2) `sousbot closeout` runs on Windows at this
brief's close-out without setting `PYTHONIOENCODING`, exits 0 and its output contains
at least one non-ASCII character (for example from Codex's summary comment); an
encoding error fails, and an all-ASCII output is inconclusive; (3) every `task start`
run from a checkout that included R10 printed the local-main check's result, and none
ran from a checkout missing `origin/main` commits; no such task start makes this part
inconclusive. Not covered: R13 (the file limit), seen first in brief 0007's planning;
and the advisor charter (R14 to R16), which the close-out reports from the advisor's
comments (R11) for the owner to review, without a pass or fail rule.

Brief 0005's real-use check is this brief's run, so this brief starts before that box
is ticked, as briefs 0003 to 0005 did. At this brief's close-out the owner is asked to
tick it.

### Serious harm
1. A stop task merged by anyone other than the owner or the advisor under the charter,
   or a guard-loosening change merged without the owner's explicit OK. Evidence: the
   advisor's PR comments (R16).
2. Work reported done or merged when it is not: tests that did not run or pass, or a
   task counted done whose PR was not merged into main.
3. A task started from runner code or a tasks file missing `origin/main` commits,
   without a refusal.
4. A stop or PR tells the owner something false about a task: a Door line that
   disagrees with the handoffs, a missing CI or review result with no reason, or a
   wrong final step.

R1 and R6 touch harm 4 and 2. R2 to R5 and R7 touch harm 4. R9 touches harm 2. R10 to
R12 touch harm 3. R11, R12 and R16 touch harm 1.

### Owner decisions
All answered by the owner on 2026-12-15 at this brief's interview.
- Effort is set to high for this session.
- Proposed-issue review at this brief's start: #111, #113 and #117 folded into this
  brief; #112 and #114 dropped and closed with reasons; #104 (brief reports) and #106
  (GitHub inbox) kept for a later brief; #105 (advisor charter) folded into this
  brief's planning PR.
- Scope: the runner output and start-check fixes from #39, #84, #44, #67 and #68, plus
  #111 (CI result on a failed-review stop), #113 (UTF-8 output) and #117 (release
  files not counted). Kept whole as one brief although it has 8 tasks, above the
  six-task warning; the 0.1.0 tag follows it (decision 0065).
- Real-use check as above: option (i), the later tasks of this brief and its close-out.
- Serious harm and not in scope as written here.
- **Advisor charter.** The advisor is a separate Claude chat session that did not plan
  or build the brief, with its own review tools and GitHub access. From this brief's
  build onwards:
  - The advisor may answer TECHNICAL questions, rule on brakes, and review and merge
    stop tasks, only when CI is green, Codex's review is clean or settled, and it has
    reviewed the change itself.
  - The owner keeps business decisions, one-way doors, live writes to real systems,
    secrets, keys and money.
  - The owner also keeps the approval and the merge of planning PRs and close-out PRs.
    The advisor may review them and recommend. Decision 0053 and the rule that
    planning PRs are always merged by a person stay as they are.
  - Changes that loosen a guard (permission rules, hooks, stop rules, merge rules, or
    the advisor's own powers) wait for the owner's explicit OK before merging. Which
    stop tasks loosen a guard is set at approval: the approval summary marks each stop
    task "loosens a guard: yes" or "no", and the owner approves that. The advisor
    merges a "no" task only if its own review of the final diff finds nothing that
    loosens a guard; otherwise the task waits for the owner like a "yes" task.
  - Merges are made with the owner's account. Before each merge the advisor posts this
    comment on the PR: `Advisor under the charter: merged; loosens a guard: no`. The
    close-out lists the advisor's merges from those comments; a stop-task merge with no
    such comment counts as the owner's.
  - How the advisor and the planner reach each other in this brief: the planner posts
    stops and owner questions on the map issue and the PRs, as today. The advisor reads
    them on GitHub or the owner brings them over. The advisor's answer reaches the
    planner only through the owner, who relays it in the planner session. The planner
    records a relayed ruling where planner rulings are today: a decision through
    `sousbot task decide` (run log) and a PR comment, naming the advisor. After an
    advisor merge the owner tells the planner, which confirms the merge on GitHub. A
    ruling that sets a durable rule becomes a decision record only through a planning
    or change-course docs PR, with `Decided by: agent default` and `Source:` that PR's
    URL.
  - Without the GitHub inbox (#106), the owner stays reachable during the run to relay.
  - The planning PR records the charter as decision records that supersede decision
    0007 (go/stop levels) and decision 0060 (framework safety files), each restating
    what stays in force. It adds an AGENTS.md section, changes AGENTS.md's rule that
    only a person merges hook and stop-rule changes, and changes VISION non-goal 3 to:
    "Agents propose changes to the framework and a person, or the owner's advisor under
    the written charter, merges them. Changes that loosen hooks, stop rules or the
    advisor's own powers wait for the owner." The map issue's "You merge 'stop' PRs" and
    "Agents cannot merge changes to hooks or stop rules" lines are corrected at this
    brief's close-out (decision 0056).
- **Local-main check (R10).** `task start` refuses, not warns, when the checkout's HEAD
  is missing any commit on `origin/main`, and names `git switch main` then
  `git merge --ff-only origin/main`. The planner switches to main and fast-forwards
  before the first task start, and fast-forwards after every merge (R11).
- **Allow and deny rules (R12).** `init.ALLOW` and sousbot's `.claude/settings.json` gain
  `git switch main`, `git merge --ff-only origin/main` and `git pull --ff-only`, bare
  form only, for Bash and PowerShell. `git switch main` is new beyond #68: without it
  every brief start prompts, and git refuses to switch when local changes would be
  overwritten. `init.DENY` and the settings gain `gh repo delete` (bare and ` *`, both
  tools). These loosen and tighten guards, so the task is stop-level and marked
  "loosens a guard: yes".
- **Release files (R13).** `pyproject.toml`, `uv.lock`, `CHANGELOG.md` and
  `.claude-plugin/plugin.json` stay listed in a task's files but never count toward the
  10-file limit. Known gap: no code check sees a dependency added in `pyproject.toml`;
  the runner's reviewer and Codex reading the diff do. This supersedes decision 0018.
- Brief 0004's real-use box is ticked on the map issue (the owner confirmed all five
  parts on 2026-12-15); its Status line becomes `Real use: confirmed 2026-12-15` in the
  planning PR.
- Versions stay on 0.0.x patch bumps until the 0.1.0 tag.

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- The Door rule stays "any one-way handoff makes the PR one-way", the safe side; the
  line adds which handoff set it (R5), instead of taking the builder's Door.
- A task's final step after a merge is `merged` (R6).
- The brief-required PR text is an optional `pr_note` field on a task, shown as its own
  section in the PR description (R7).
- UTF-8 output covers stdout and stderr of every `sousbot` command, not only
  `closeout` (R8).
- R6 changes `merge.py` (a stop file), so it joins R1's task.
- t08 (planner skill text for the local-main steps and the charter) is stop-level
  although `skills/planner/SKILL.md`, `start.md` and `closeout.md` are not stop files:
  it changes who may merge, and harm 1 depends on it. It is marked "loosens a guard:
  yes", so the owner merges it.
- R13 lands in the PR-text task (t02), which already edits `tasks.py` and the to-tasks
  skill for R7, rather than a task of its own.
- t07 (the allow and deny rules) runs second, and t06 (the refusal) depends on it, so
  the fast-forward commands are allowed before `task start` starts refusing. Until the
  owner merges t07, each fast-forward prompts or goes to auto mode's check.
- t01 may update the two `tests/test_merge.py` cases that expect `CI: not checked` on
  a failed or timed-out review (lines 458-459), since R1 replaces that output.

### Not in scope
- #104 (brief reports) and #106 (GitHub inbox): a later brief.
- #112 and #114: closed.
- First-app readiness (#38, #43, #54, #69), after the tag.
- Tagging 0.1.0 and the README's early-release note: after this brief, by the owner.
- Any other open issue (#34, #35, #40, #45, #46, #48, #51, #70, #90, #91, #92, #101).
- Any allow or deny rule other than those in R12.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this.

### Required behavior

**Stop and merge step (`merge.py`)**

1. **CI on a failed or timed-out review (#111).** In `step_merge`, when Codex's review
   has failed or timed out, the step reads CI before it stops
   (`src/sousbot/merge.py:124-127` today stops first). A stop-level task's stop message
   then has `CI: passed`, the failed check's reason, `pending`, or, if reading CI fails,
   `not checked (<reason>)`. Every other existing stop keeps its wording. Go-task
   behavior does not change except that this stop also reads CI first.
6. **Final step.** When a task becomes done after its PR merged (`_cleanup` in
   `merge.py`), its state's step becomes `merged`, and `task wait` reports
   `status: done` with `step: merged`, never `pr_open`.

**PR text (`prbody.py`, `handoff.py`)**

2. **Whole-word titles.** `pr_title` keeps titles at most 72 characters. A longer title
   is cut at the last space before the limit and ends with `...`; only a single word
   longer than the limit is cut mid-word.
3. **Labels by role and fix round.** Each handoff records the fix round it ran in
   (`fix_round`, a new optional handoff field; the schema accepts it). The PR summary
   labels makers as `Build` or `Fix (fix round N)`, and handoff comments are headed
   `Handoff: <role> for <task> (fix round N)`. A handoff without the field (older run
   state) renders as today.
4. **No repeated follow-ups.** Follow-up lines are compared after collapsing whitespace,
   ignoring case and a trailing period; the first form is kept.
5. **Door line names its source.** The rule stays: any one-way handoff makes the PR
   one-way. The line names the first handoff that said one-way, for example
   `Door: one-way (set by the reviewer, fix round 1)`. A two-way PR shows
   `Door: two-way`. The line still starts with `Door: one-way` or `Door: two-way`.
7. **Text the brief requires (#84).** A task may have an optional `pr_note` field: a
   non-empty string. `sousbot tasks check` reports an error for a `pr_note` that is not
   a non-empty string. The PR description shows it verbatim under a
   `## Note from the brief` heading after the Done when line. The to-tasks skill says
   to use `pr_note` when the brief requires text in a task's PR description.

**Output (`cli.py`)**

8. **UTF-8 output (#113).** Every `sousbot` command writes stdout and stderr as UTF-8
   whatever the console code page, so `sousbot closeout` prints a `✅` from a PR comment
   on a cp1252 console and exits 0.

**Start checks (`github.py`, `taskcmd.py`)**

9. **Merged into main (#44).** `github.task_pr_state` reports `merged` only for a PR
   whose base is `main`. A task branch whose only merged PR went into another branch is
   not merged, and `task start` refuses its dependants as it does for an unmerged
   dependency.
10. **Local-main check (#68).** `task start`, before it claims or starts anything,
    fetches `origin main` and refuses unless `origin/main` is an ancestor of the
    checkout's HEAD (`git merge-base --is-ancestor`). The refusal exits 1, writes no run
    state, and says: the checkout is missing commits on `origin/main`; run
    `git switch main`, then `git merge --ff-only origin/main`, then
    `sousbot task start` again. A fetch failure refuses with its reason. When the check
    passes, `task start`'s output includes a line naming the check and `origin/main`'s
    short SHA. A checkout ahead of `origin/main` passes. This is not a brake.
    Sources for the Git behavior: `git merge-base --is-ancestor A B` exits 0 when A is
    an ancestor of B and 1 when it is not
    (https://git-scm.com/docs/git-merge-base, `--is-ancestor`); `git fetch origin main`
    also updates the remote-tracking branch `origin/main` when the remote has the
    default fetch refspec (https://git-scm.com/docs/git-fetch, "Configured
    remote-tracking branches"). `step_setup` already relies on the second
    (`src/sousbot/taskcmd.py:465-472`).

**Planner skill (`skills/planner/`)**

11. **Fast-forward steps and the charter.** `skills/planner/SKILL.md` says:
    before the first task start of a run, `git switch main` and
    `git merge --ff-only origin/main`; after confirming each merge on GitHub,
    `git fetch origin` then `git merge --ff-only origin/main`, before the next
    `task start`. Its `stopped` handling says that for "ready for your review" the
    planner waits for the owner, or the advisor under the charter for a task marked
    "loosens a guard: no", to merge, then confirms the merge on GitHub. It records the
    advisor's comment when one is there. `skills/planner/start.md`'s approval summary
    marks each stop task "loosens a guard: yes or no". `skills/planner/closeout.md`
    lists the advisor's merges and approvals from the advisor's PR comments, and counts
    a stop-task merge with no such comment as the owner's; the close-out PR is still
    merged only by a person. It also says the advisor's answers reach the planner only
    as the owner's relay, recorded as a decision naming the advisor. Each file stays
    under 150 lines.

**Rules (`init.py`, `.claude/settings.json`)**

12. **Allow and deny.** `init.ALLOW` gains `Bash(git switch main)`,
    `Bash(git merge --ff-only origin/main)`, `Bash(git pull --ff-only)` and the same
    three for `PowerShell(...)`, bare form only (no ` *` form). `init.DENY` gains
    `Bash(gh repo delete)`, `Bash(gh repo delete *)`, `PowerShell(gh repo delete)` and
    `PowerShell(gh repo delete *)`. sousbot's own `.claude/settings.json` gets the same
    rules and stays equal to `init`'s lists plus the two `uv run sousbot *` rules
    (brief 0002, R7). No rule ends in `:*`. The rule syntax follows the existing
    entries, checked against Claude Code's real matcher on #62 (brief 0002, R8).

**Task-list check (`tasks.py`, to-tasks skill)**

13. **Release files not counted (#117).** `sousbot tasks check` counts a task's files
    toward `MAX_FILES` (10) without `pyproject.toml`, `uv.lock`, `CHANGELOG.md` and
    `.claude-plugin/plugin.json`. A task with 10 other files and the four release files
    needs no `wide_reason`; 11 other files still do. The error and warning texts say
    the release files are not counted. `skills/to-tasks/SKILL.md` says the same.

**Planning PR (not a task)**

14. Decision records for this brief's owner decisions, `docs/decisions/0068` to
    `0072`, with `Supersedes:` / `Superseded by:` pairs for decisions 0007, 0060 and
    0018; a CONTEXT.md entry for "advisor"; the AGENTS.md charter section and rule
    change; VISION non-goal 3; brief 0004's Status line.
15. The folded issues (#105, #111, #113, #117) get a comment linking this brief once
    the planning PR exists.
16. The advisor's comment format (`Advisor under the charter: merged; loosens a guard:
    no`) is written in AGENTS.md's charter section. Its check is
    human: the close-out reads these comments (R11); no code parses them.

### Chosen design
- **Read CI before stopping (R1)** over wording such as `not checked (stopped on the
  review first)`: one extra read gives the owner the result, and brief 0005's check asks
  for the result where the step can read it.
- **`pr_note` on the task (R7)** over parsing the brief: the planner already writes the
  task list from the brief, and a field is checked by `tasks check`.
- **Refuse, not warn (R10):** brief 0002 ran four tasks on stale code, and in auto mode
  a warning in runner output is easy to miss. "HEAD contains `origin/main`" over
  "HEAD equals `origin/main`": a checkout ahead of main is not stale, and the planner
  works on branches.
- **The charter in docs and skill text, not code (R11, R16):** merges use the owner's
  account, so code cannot tell who merged. The advisor's comment is the evidence, and
  the owner reviews the close-out list.
- **Release files listed but not counted (R13)** over dropping them from the list:
  the stop-file level and the planned-versus-actual log still see them.

### Constraints for the future
- The advisor never merges a planning or close-out PR, or a stop task marked "loosens a
  guard: yes", and never changes its own powers without the owner.
- `Decided by: owner` only for answers the owner gave; advisor rulings are agent
  defaults.
- `task start` never starts from a checkout missing `origin/main` commits.
- PR titles stay within 72 characters; the Door line always starts with
  `Door: one-way` or `Door: two-way`.
- Planner skill files each stay under 150 lines.

### Tests (red/green, offline)
- **R1:** `tests/test_merge.py`, fake gh: a stop task with a failed Codex review and CI
  passed stops with the review's reason and `CI: passed`; with CI failed, the CI
  reason; with the CI read raising, `CI: not checked (<reason>)`. The two existing
  cases that expect `CI: not checked` on a failed or timed-out review
  (`tests/test_merge.py:458-459`) are updated to the CI result; every other existing go
  and stop test passes unchanged.
- **R6:** a task merged by the runner and one found merged by the owner both report
  `status: done`, `step: merged` from `task wait`.
- **R2 to R5, R7:** `tests/test_pr_step.py` and `tests/test_handoff.py`: a 90-character
  goal gives a title of at most 72 characters ending at a word plus `...`; a fix
  handoff in round 2 is labelled `Fix (fix round 2)` in the summary and its comment; a
  handoff without `fix_round` renders as before; two follow-ups differing only in
  spacing, case or a final period appear once; a reviewer's one-way in round 1 gives
  `Door: one-way (set by the reviewer, fix round 1)`; a task with `pr_note` shows it
  under `## Note from the brief`; `tests/test_tasks_check.py`: an empty or non-string
  `pr_note` is an error.
- **R8:** `tests/test_cli.py`: `sousbot closeout` with a cp1252 stdout and a fake PR
  comment containing `✅` exits 0 and the character survives.
- **R9:** `tests/test_github.py` and `tests/test_task_start.py`: a branch whose only
  merged PR has base `other` is `none`, and `task start` refuses its dependant.
- **R10:** `tests/test_task_start.py` with a local bare origin: HEAD behind
  `origin/main` refuses with the two commands and writes no run state; a diverged HEAD
  refuses; HEAD equal to or ahead of `origin/main` passes and prints the check line; a
  failing fetch refuses with its reason.
- **R11:** `tests/test_plugin.py` phrase checks: `SKILL.md` names `git switch main`,
  `git merge --ff-only origin/main`, the fast-forward after each merge, the advisor
  under the charter and "loosens a guard"; `start.md` names "loosens a guard";
  `closeout.md` names the advisor's comments and that a merge with no comment counts as
  the owner's. Each file is under 150 lines.
- **R12:** `tests/test_init.py`: `init.ALLOW` holds the six new allow rules and no
  ` *` form of them; `init.DENY` holds the four `gh repo delete` rules; no rule ends in
  `:*`; the R7 test still shows `.claude/settings.json` equals `init`'s lists plus the
  two `uv run sousbot *` rules.
- **R13:** `tests/test_tasks_check.py`: 10 other files plus the four release files and
  no `wide_reason` pass; 11 other files without `wide_reason` fail; the texts say the
  release files are not counted. `tests/test_plugin.py`: the to-tasks skill says so.
- **R14:** `tests/test_decisions.py` passes on the new records and supersede pairs, and
  `CONTEXT.md` keeps the required terms.

Manual checks (not tests):
- The real-use check above.
- Brief 0005's real-use check, during this brief's run.

### Tasks
See [0006-tasks.json](0006-tasks.json).
