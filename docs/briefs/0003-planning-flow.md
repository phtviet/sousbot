Status: Done | Version: 0.0.58 | Task PRs: #75, #76, #77, #78, #79, #80, #81, #82, #83 | Real use: pending owner confirmation

# Brief: the planning flow

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
The owner wants to say what to build, or nothing at all, and have sousbot plan and build
it without being told how to split tasks or what the real-use check is. Today:

- **The interview asks about everything from scratch.** It gives a pick on every
  question, business ones included, which anchors the owner (#47). It does not draft
  answers the files already settle, and it remembers nothing between briefs (#50.1,
  #50.2).
- **Planning takes three commands and two approvals**, one for the brief and one for
  the task list, and there is no clean way to change course mid-brief (#50.3 to #50.5).
- **Close-out leaves loose ends.** Follow-up issues wait for a separate owner approval
  (#49), the map issue drifts out of date, and a brief's real-use status lives in two
  places that disagree (#50.6). Brief 0002's interview offered "make the repo public"
  although it was already done.
- **Small planner habits cost the owner time.** It claimed an effort setting it cannot
  read, and in brief 0002's R8 session the owner had to ask an outside chat how to
  answer almost every prompt.
- **A flaky stall test stops go tasks** for an owner review on Ubuntu CI (#66).
- **App repos start with no stop-files.** `sousbot init` writes an empty list, so a go
  task in a new app repo could change its AGENTS.md, settings or briefs.

### Outcome
- `/sousbot:run` with no argument suggests what to build next. With a request it starts
  the interview, and with a brief path it runs that brief, as today.
- The interview drafts what the files settle and asks only what it cannot infer.
  BUSINESS questions come without a pick unless the owner asks for one. It reads and
  updates `CONTEXT.md` and `docs/decisions/`, so later interviews ask only about what is
  new.
- The brief and its task list are approved together, once, in one planning PR.
- Close-out creates follow-up issues labelled `proposed`, and keeps the map issue and
  the briefs' real-use status current. The next brief starts by reviewing those issues
  in one line.
- `sousbot init` gives new app repos a default stop-files list covering the safety and
  planning files.
- The stall test passes reliably, for a named cause.

### Real-use check
Real-use check: brief 0003's close-out and brief 0004's planning run on the new flow,
after the owner updates the plugin. The owner checks. Evidence: (1) the close-out
creates each follow-up as an issue labelled `proposed` plus `technical` or `business`,
with a recommendation, edits the map issue's body and lists those edits; (2)
`/sousbot:run` with no argument shows the proposed-issues table, answered in one line,
and two or three candidate briefs, #50 item 7 among them; (3) the interview drafts the
answers the files settle, and BUSINESS questions come without a pick; (4) the brief and
its tasks get one approval and one planning PR. Not covered: changing course mid-brief
and "you decide", which happen only if they come up.

### Serious harm
1. A stop-level action (a live write, a delete, a push to main, a change to hooks or
   stop rules) happening without a person.
2. Work reported as done or verified when its tests did not run or did not pass.
3. A run that is stuck or stopped without anyone being told.
4. The planner acts on something the owner did not approve: a `proposed` issue becomes
   work, an agent default is recorded as an owner decision, or a map-issue edit loses
   the owner's text.

R1 touches harm 3. R6 to R8 and R12 to R20 touch harm 4. R22 touches harm 1.

### Owner decisions
- Scope: #47, #49, #50 items 1 to 6 with the four add-ons in its comments, and #66 as
  the first task. Nothing else. #50 item 7 (independent review at checkpoints) is brief
  0004, and 0.1.0 comes after brief 0004.
- Brief 0002's real-use check is this brief's run. This brief does not wait for its
  box; the owner ticks it at this brief's close-out. (R15)
- Real-use check and serious harm as above, including harm 4.
- #66: find whether the cause is test timing or a race in the stall retry and fix that
  cause, with a deterministic test. No reruns and no wider timeouts. (R1)
- The planner skill keeps its core loop in `SKILL.md`; run start and close-out move to
  their own files in the skill folder, read only at that step. (R23)
- Code where a command already exists: `sousbot tasks check` warns above 6 tasks, and
  `sousbot closeout` drafts proposed issues. Everything else is skill text with phrase
  tests. (R18, R21, R24)
- `/sousbot:run` with no argument starts the interview in suggestion mode; with a brief
  path it runs that brief; with other text it starts the interview with that request.
  `/sousbot:interview` runs through the single approval and the planning PR, then
  stops before building. (R10)
- The planner creates missing labels with `gh label create`, which prompts once per
  label per repo; no allow-list change. (R17, R19)
- `sousbot init` writes these default stop-files when it creates the `## sousbot`
  section: `AGENTS.md`, `VISION.md`, `.claude/settings.json`, `.githooks/**`,
  `docs/briefs/**`, `docs/decisions/**`, `CONTEXT.md`. An existing section is left
  unchanged: `init` notes which defaults it lacks and does not fail for it (exit 0 if
  nothing else fails). The owner always merges the planning PR, and memory files change
  only in planning PRs. The `init.py` task is stop-level: the owner merges changes to
  safety defaults. (R9, R22)
- `gh issue close` joins the allow list (bare and ` *`, Bash and PowerShell) in
  `init`'s list and sousbot's own `.claude/settings.json`, built in R22's task. Reason:
  R12 closes dropped proposed issues at every brief start, which would otherwise prompt
  each time. (R12, R22)
- A follow-up already tracked by an open issue is linked to it instead of creating a
  duplicate. (R19)
- Before the close-out, the planner tells the owner to update the plugin and restart
  the planner session, so the close-out runs on the new skills. (Manual checks)
- sousbot's own stop-files already include `docs/decisions/**` and `CONTEXT.md`
  (PR #72, 0.0.46) and `src/sousbot/init.py` and `src/sousbot/hooks.py` (PR #73,
  0.0.47). The planning PR is 0.0.48, from an updated `origin/main`.
- A task seeds sousbot's `docs/decisions/` from the owner decisions in briefs 0001 to
  0003, plus a short `CONTEXT.md` glossary. A record is marked "owner" only where the
  owner decided it in a brief; otherwise "agent default". The task is stop-level. (R8)
- Changing course mid-brief follows brief 0002's t08 precedent: a docs PR for the brief
  and the tasks not yet started, merged by the owner. (R11)
- Versions stay on 0.0.x patch bumps.

### Not in scope
- #50 item 7: subagent and Codex review at checkpoints, checkpoint files and
  `docs/brief-review.md` (brief 0004).
- Tagging 0.1.0, the freeze gate and the README's early-release note.
- Any allow-list change other than `gh issue close`, which is the one addition.
  `gh label create` stays off the list and prompts.
- Changing an existing `## sousbot` section in a repo that already has one.
- The other map-issue follow-ups.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this. It may be as long as it needs to be.

### Required behavior

**Flaky stall test (#66)**

1. The builder finds why
   `tests/test_stall.py::test_stall_yields_and_retry_starts_a_fresh_worker` fails
   intermittently (seen: `step == "build"` where `"push"` was expected, and 3 builder
   calls where 2 were expected). The handoff names the cause with evidence: either a
   test timing race or a race in the stall retry (for example the stalled worker still
   running or recording after the retry starts). The fix addresses that cause. A test
   that forces the timing deterministically fails before the fix and passes after it.
   No reruns, retries or wider timeouts in the tests. If the cause is in the runner, the
   fix keeps the stall behavior of brief 0001: the stalled worker is stopped and the
   planner is told. If no deterministic cause is found, the task stops for the planner.

**Interview (#47, #50.1, #50.2)**

2. **BUSINESS questions, owner first.** For an open BUSINESS question the interview
   shows the options and trade-offs without a pick, takes the owner's answer, then
   gives its own view and pushes back if it differs. When the owner asks "what would you
   pick?" it answers at once. TECHNICAL questions keep the recommendation first, with a
   short reason grounded in the code. Exceptions: suggestion mode (R4) and the size
   check (R5) may say which option they would start with.
3. **Propose, don't ask.** For anything the files or earlier answers settle (outcome,
   real-use check, serious harm, not in scope, task split, levels), the interview drafts
   an answer and asks the owner to confirm or correct it. It asks open questions only
   for what it cannot infer. When the owner answers "you decide", the agent picks,
   gives its reason, and records the choice as an agent default.
4. **Suggestion mode.** With no request, the interview reads the open issues, the map
   issue's follow-ups and Fog, VISION and the last close-out's retro (in an app repo,
   the app's own map issue too). It proposes two or three candidate briefs, each with
   what it is, why now and its rough size, and may say which it would start with. The
   owner picks one or says none, and the interview continues from there.
5. **Size check.** Before the brief is drafted, the interview checks that the brief has
   one outcome that a single real-use check covers. If not, it proposes a split into
   two briefs and says which to do first.
6. **Memory.** The interview reads `CONTEXT.md` and `docs/decisions/` before asking
   anything, and asks only about what is new or changed. When the owner uses a term that
   is ambiguous or missing from `CONTEXT.md`, it asks for a definition. New or changed
   durable answers (users, the usual real-use check, risk appetite, brief size, terms)
   are written into the planning PR (R9), never into a task or a direct commit.
   - A decision record is `docs/decisions/NNNN-slug.md` with these lines: `Decision:`,
     `Reason:`, `Date:` (YYYY-MM-DD), `Decided by: owner` or `Decided by: agent default`,
     and `Source:` (the brief and section, or the interview's planning PR).
   - A changed decision gets a new record whose `Supersedes:` line names the old one;
     the old record gets a `Superseded by:` line and is otherwise kept.
   - `Decided by: owner` is written only for an answer the owner gave. An inferred
     draft the owner confirmed counts as the owner's. "You decide" is an agent default.
   - `CONTEXT.md` lists each term with its definition, its synonyms across systems, and
     a link to the decision behind it where there is one.
7. **No invented answers.** Silence is not agreement, and an agent default is never
   shown or recorded as an owner decision.
8. **Seed records for sousbot.** `docs/decisions/` holds one record per durable owner
   decision in briefs 0001 to 0003. These cover at least versioning, the shape of the
   real-use check, brief size, BUSINESS questions answered first, the go/stop levels,
   and the PowerShell rule format. A record says `Decided by: owner` only when its
   `Source:` is a brief's Owner decisions section (or an "Added during the run" owner
   decision there); every other record says `Decided by: agent default`. `CONTEXT.md`
   defines at least: brief, task, go/stop level, stop file, real-use check, planner,
   runner, worker, handoff, brake, map issue, proposed issue, each with the document
   that defines it. Public-repo rule (AGENTS.md): no names, paths or business details.

**Flow (#50.3 to #50.5)**

9. **One approval.** After the interview, the brief (to-brief) and its task list
   (to-tasks, checked with `sousbot tasks check`) are drafted together. The owner sees
   one summary: outcome, real-use check, decisions made by default (agent defaults,
   listed separately from owner decisions), the task list with levels and dependencies,
   the worker-run budget, and every checker warning. One explicit approval covers both.
   Validation or silence is not approval. The planner commits the brief, the task list,
   any decision records and `CONTEXT.md` changes, and any real-use status updates (R14)
   in one planning PR on a `plan/NNNN` branch from `origin/main`, with the version bump
   and CHANGELOG entry. The planner never merges a planning PR; it confirms on GitHub
   that the owner merged it before the first task start.
10. **Entry points.** `commands/run.md`:
    - no argument: start the interview in suggestion mode (R4), then R9, then the build
      and close-out;
    - a path to an existing brief: run that brief as today (with its approved task list,
      or to-tasks if there is none);
    - any other text: start the interview with that text as the request.
    The argument is never run as shell code. `/sousbot:interview` runs through R9's
    approval and planning PR, then stops and says how to start the build
    (`/sousbot:run <brief>`).
11. **Change course mid-brief.** When the owner asks for a change during a run, the
    planner lets the running task reach its next stop, done or needs_planner point, and
    starts no new task. It updates the brief (an "Added during the run (date)" owner
    decision, as in brief 0002) and the tasks not yet started, shows only the change
    for approval, records any durable decision (R6), and opens a docs PR that the owner
    merges. Then it continues. Merged tasks are not redone; anything already built that
    has to change becomes a new task. A budget change still needs the owner. After a
    brief is closed, changes go into the next brief or into issues.

**Run start (#49, #50 add-ons)**

12. **Proposed-issues review.** At the start of `/sousbot:run` for a new brief, the
    planner lists the open issues labelled `proposed` in chat as a table: number, kind,
    title, recommendation. The owner answers in one line (for example "technical as
    recommended; #44 into this brief"). The planner applies it on GitHub: it removes
    `proposed` from kept issues, closes dropped ones with a comment giving the reason,
    and for folded ones removes `proposed` and comments a link to the brief. It reports
    each change. With no open `proposed` issues it says so in one line.
13. **Proposed issues are not work.** The planner never builds a brief or task from an
    issue that still has the `proposed` label and is not folded into an approved brief.
14. **Real-use status sync.** At the start of a new brief, the planner reads the map
    issue's `in real use?` checkboxes. For each ticked box whose brief's Status line
    still says `Real use: pending owner confirmation`, the planning PR changes it to
    `Real use: confirmed <date>`, the date the planner saw the tick unless the owner
    gives one.
15. **Don't block on the next brief.** When an earlier brief's real-use check is this
    brief's run, the planner starts this brief anyway, says so, and at this brief's
    close-out asks the owner to tick the earlier box.
16. **Ask, don't claim, settings it cannot read.** The planner asks once per session
    whether effort is set to high, and accepts the answer. For any setting it cannot
    read, it asks, and never states a value without evidence. `commands/run.md` says the
    same.
17. **Expected answers in prompts.** When the planner runs a command for which it needs
    the owner to answer a permission prompt in a specific way, the command's description
    starts with a short tag and the answer, for example `CHECK: answer No` or
    `LABELS: answer Yes`.

**Close-out (#49, #50.6)**

18. **Draft (code).** `sousbot closeout`'s Follow-ups section lists each merged finding
    as a proposed issue to create: the finding, its sources, and placeholders for kind
    (`technical` or `business`) and recommendation (`keep`, `drop` or
    `fold into a brief`). Its instructions say to create each as an issue, and no longer
    say that issues wait for owner approval. The draft also has a "Map issue edits"
    section with placeholders for Sequence ticks, Fog answers and corrected lines, and a
    reminder line for any earlier brief whose real-use check is this brief's run (R15).
    The command stays read-only: it creates, edits and posts nothing.
19. **Issues (planner).** At close-out the planner creates any missing `proposed`,
    `technical` or `business` label with `gh label create`, using R17's description tag.
    It creates every follow-up as an issue with `gh issue create`, labelled `proposed`
    plus its kind, with its sources and recommendation (keep, drop or fold, with a
    reason) in the body. A finding already tracked by an open issue is linked to that
    issue instead of creating a duplicate. It no longer asks the owner to approve each
    issue first. The close-out PR links every issue created or linked. VISION and
    AGENTS.md changes still wait for the owner.
20. **Map issue upkeep.** At close-out the planner edits the map issue's body with
    `gh issue edit`: it ticks the Sequence steps the brief completed, marks answered Fog
    questions with a link to the answer, and corrects lines the brief made out of date.
    It changes only those lines; every other line of the owner's text stays as it was.
    It lists each edit (old line, new line) in the close-out summary and the close-out
    PR description.

**Brief size (#47)**

21. `sousbot tasks check` prints a warning, and still exits 0 when there are no errors,
    when a task list has more than 6 tasks:
    `warning: N tasks (more than 6); consider splitting into two briefs with real use in between`.
    to-tasks shows the warning and suggests where to cut the list into two briefs.

**Default stop-files (init)**

22. When `sousbot init` creates the `## sousbot` section, it writes a `stop-files:` list
    with `AGENTS.md`, `VISION.md`, `.claude/settings.json`, `.githooks/**`,
    `docs/briefs/**`, `docs/decisions/**` and `CONTEXT.md`, as backticked bullet lines in
    the form `stoplist.py` reads (as in sousbot's own AGENTS.md), and an empty
    `stop-commands:`. A second run changes nothing. An existing section is never
    changed. Today (`init.py:163-166`) a section that differs from the default prints a
    diff and makes `init` exit 1; instead, `init` prints a note naming the default
    stop-files the section lacks (or nothing if it has them all) and does not count it
    as a failure. Other failures keep their exit code. The README says what the defaults
    are and why.
    The same task adds `gh issue close` to `init.ALLOW`, as `Bash(gh issue close)`,
    `Bash(gh issue close *)`, `PowerShell(gh issue close)` and
    `PowerShell(gh issue close *)`, and to sousbot's own `.claude/settings.json`, which
    stays equal to `init`'s lists plus the two `uv run sousbot *` rules (brief 0002, R7).
    Reason, for the PR description: R12 closes dropped proposed issues at every brief
    start.

**Skills and tests**

23. The planner skill is split: `skills/planner/SKILL.md` keeps the core task loop and
    says when to read `skills/planner/start.md` (run start: R10 to R17 and the
    interview hand-off) and `skills/planner/closeout.md` (close-out: R18 to R20 and the
    existing close-out rules). Every rule in today's `SKILL.md` survives in one of the
    three files. Each file is under 150 lines.
24. `tests/test_plugin.py` checks each skill and planner file for its requirements' key
    phrases, and that each is under 150 lines.

### Chosen design
- **Skill files read on demand (R23)** over raising the 150-line cap: each step loads
  only what it needs (VISION principle 5), and tasks touching run start and close-out
  do not all edit one file, so they need not run one after another.
- **Code only where a command already exists (R18, R21, R22):** the size warning and
  the issue draft are mechanical, so they are checked in code (VISION principle 3).
  Behavior that is judgment (what to ask, what to infer) is skill text with phrase tests.
  Considered: a `sousbot` command that applies the one-line proposed-issues answer. More
  code to review for an action the planner does with listed `gh` commands.
- **Labels created on demand with a prompt (R19)** over an allow-list change: a
  once-per-repo action does not justify a stop-level settings change.
- **Proposed issues instead of approval at close-out (R12, R13, R19):** the owner
  still reviews every issue before it drives work, but in one line at planning time.
- **Default stop-files in init (R22):** enforced by the runner's stop-file check, not
  by skill text, so a go task can never change the safety or planning files of a new
  app repo. Only a new section gets them, matching how brief 0002 left existing
  settings alone.
- **Decision records with supersede lines (R6)** over editing a record in place: later
  interviews can see what changed and when.

### Constraints for the future
- Planning PRs are always merged by a person. Memory files (`CONTEXT.md`,
  `docs/decisions/`) change only in planning PRs.
- `Decided by: owner` only for answers the owner gave; never for agent defaults.
- A `proposed` issue is never work until the owner has reviewed it.
- `sousbot closeout` stays read-only.
- Planner skill files each stay under 150 lines; new step-specific rules go in the
  file for that step.
- This brief replaces brief 0001's R21 ("with a recommended answer" for every
  question), R22 (`/sousbot:run <brief>` only) and R23's "issues wait for the owner's
  approval".

### Tests (red/green, offline)
- **R1:** a test that forces the suspected timing deterministically fails before the
  fix and passes after it; the existing stall test passes unchanged in intent.
- **R2 to R7, R9 to R17, R19, R20, R23:** `tests/test_plugin.py` phrase checks, for
  example: the interview separates BUSINESS (no pick, owner first, "what would you
  pick?") from TECHNICAL (recommendation first); it names suggestion mode, the size
  check, `CONTEXT.md`, `docs/decisions/` and "you decide"; `commands/run.md` handles no
  argument, a brief path and other text; the planner files name the `proposed` label,
  the one-line answer, `gh label create`, `gh issue create`, `gh issue edit`, the
  map-issue Sequence and Fog, `Real use: confirmed`, effort as a question, and the
  description tag. Each skill and planner file is under 150 lines.
- **R8:** every file in `docs/decisions/` has the five required lines with a valid
  date; every `Decided by: owner` record's `Source:` names a brief's Owner decisions;
  `CONTEXT.md` defines the listed terms.
- **R18:** with fake GitHub data, the draft lists each finding with the kind and
  recommendation placeholders, no longer says issues wait for owner approval, has the
  Map issue edits section, and makes no write call.
- **R21:** a 7-task list gets the warning and exit 0; a 6-task list gets no warning.
- **R22:** `init` in an empty repo writes the section with the seven stop-files, and
  `stoplist.py` reads them back; a second run changes nothing. An existing section
  that lacks some defaults is not changed, the note names the missing ones, and `init`
  exits 0 when nothing else fails; a section with all defaults gives no note.
  `init.ALLOW` holds the four `gh issue close` rules; no rule ends in `:*`; the existing
  R7 test still shows sousbot's `.claude/settings.json` equals `init`'s lists plus the
  two `uv run sousbot *` rules.

Manual checks (not tests):
- The real-use check above. Before the close-out, the planner tells the owner to update
  the plugin and restart the planner session with `/sousbot:run` on this brief, so the
  close-out runs on the new skills.
- Brief 0002's real-use check, observed during this brief's run.

### Tasks
(Filled in when the brief is broken into tasks.)
