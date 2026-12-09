Status: Done | Version: 0.0.44 | Task PRs: #55, #56, #57, #58, #60, #61, #62, #64 | Real use: pending owner confirmation

# Brief: make sousbot safe for the first app

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
The owner is about to build the first app with sousbot outside sousbot itself. Three gaps
found while building sousbot make that unsafe today:

- **Notices can be lost or late (#33).** A stop, failure or owner question can be
  recorded as posted on the map issue when it never was, because notice markers repeat
  across machines and after local state is recreated. An owner question loses its
  30-minute reminder. A map issue that refuses posts (for example a wrong number) makes
  every runner exit retry for 10 minutes.
- **`init`'s permission rules are too broad and incomplete (#41).** It pre-approves
  every `git` and `gh` command, including `git reset --hard`, `gh api -X DELETE` and
  `gh repo delete`. Its deny rules cover only the Bash tool, not PowerShell, and they
  were only tested with a stand-in matcher.
- **The hooks can guard nothing without anyone noticing (#42).** The plugin's hooks call
  a `sousbot` command that installing the plugin does not install. Setup does not check
  for it, and its advice for a missing `codex` does not give a stable command.

### Outcome
On a new app repo:
- the plugin's hooks run whether or not the `sousbot` command is installed;
- `sousbot init` writes narrow allow rules and deny rules for both the Bash and
  PowerShell tools;
- `/sousbot:setup` runs before the CLI is installed, names every missing piece with
  the command that fixes it, and warns when the CLI and plugin versions differ;
- no stop, failure, brake or owner question goes unposted or loses its reminder, and a
  map issue that refuses posts ends the retry at once with a clear error.

### Real-use check
Real-use check: brief 0003 runs on sousbot through the runner with no hook errors, no
unexpected permission prompts and no lost notices on map issue #1. The owner checks.
Evidence: the planner session shows no hook error lines; every prompt the owner saw was
for a command outside the allow list; and every stop, failure, brake and owner question
in brief 0003's run log has a matching comment on map issue #1.

### Serious harm
1. A stop-level action (a live write, a delete, a push to main, a change to hooks or
   stop rules) happening without a person.
2. Work reported as done or verified when its tests did not run or did not pass.
3. A run that is stuck or stopped without anyone being told.

The same three as brief 0001. Reviewers triage findings against them. R1 to R3 touch
harm 3; R4 to R8 and R9 to R11 touch harm 1.

### Owner decisions
- Fix #33, #41 and #42 in full, including #42(c), setup's codex advice. Nothing else
  except the setup version warning (R13). (R1 to R15)
- Fixes only: the version keeps its 0.0.x patch bumps. 0.1.0 comes after brief 0003
  (#47, #49, #50). The repo is already public and the main ruleset has been active
  since PR #20.
- The first app's repo has not run `sousbot init` yet, so `init` only needs to write
  the narrowed rules. It does not remove rules older versions wrote. sousbot's own
  `.claude/settings.json` is updated directly. (R6, R7)
- The plugin's hooks run through `uvx` from the plugin's own folder, not a bare
  `sousbot` command. (R9)
- The waiting runner restarts its reminder clock for a new pause at most twice, then
  exits as today. No new background process. (R2)
- The real-matcher check is the brief's last task, after the rules and hooks tasks
  have merged. The owner pulls main, updates the plugin, restarts the planner session
  with `/sousbot:run` and switches it to the default permission mode. The planner runs
  the command list in that same session, the owner answers "no" to the listed prompts,
  and the planner posts the results table as a comment on the task's PR, not as a
  file, so the planner still edits no code or docs outside the close-out (brief 0001,
  R7). The Windows hook timing and cache checks, and one `/sousbot:setup` run to see
  whether `${CLAUDE_PLUGIN_ROOT}` expands, happen in the same session. Afterwards
  the owner switches back to auto mode and the run continues. (R8, R10)
- The planner may push with `git push -u origin *` as well as `git push origin *`. (R4)
- Remote branch deletes (`git push origin --delete <branch>`, `git push origin :<branch>`)
  are denied in both tools. (R5)
- The PowerShell tool's rule name comes from Claude Code's docs and is stated in this
  brief. Where the docs leave the matching unclear, the PowerShell rules are marked
  unconfirmed until the R8 check confirms them. (R5)
- This brief's planning PR also changes brief 0001's Status line from "Real use:
  pending owner confirmation" to "Real use: confirmed 2026-12-07".
- Added during the run (2026-12-08, after t04 merged): `gh pr comment`, `gh run view`
  and `gh run list` join the R4 allow list, in both tools, in `init`'s list and
  sousbot's own settings. Reason: routine planner commands; `gh api` stays off the
  list. Built in t06, which becomes stop-level because it changes sousbot's
  `.claude/settings.json`, so the rules are on main before the R8 check runs on
  main's settings. (R4, R7)
- Added during the run (2026-12-09, after the R8 check on #62): the R8 check showed
  that the branch-delete rules ending in `:*` never match, because Claude Code reads a
  final `:*` as a trailing wildcard. In PowerShell, `git push origin :task/x` ran without
  a prompt. A new stop-level task, t08, replaces them with rules that put a fixed prefix
  after the colon (`:task/*`, `:plan/*`, `:closeout/*`, `:refs/heads/*`). It also adds a
  candidate `:**` rule for every other name, and a test that rejects any rule ending in
  `:*`. Because t08 is built before anyone can check `:**`, t08 also narrows the push
  allow rules to the branch prefixes the planner pushes (`task/*`, `plan/*`,
  `closeout/*`). A delete of any other name then prompts instead of running, whether or
  not `:**` works. After t08 merges, the owner restarts the planner session on main in
  the default permission mode. The planner reruns only the branch-delete and push lines
  listed in R8's recheck, in both tools, and posts the results on #62. Then the owner
  merges #62, which needs its branch updated first. (R4, R5, R8)

### Not in scope
- Tagging 0.1.0, and the planning-flow work in brief 0003 (#47, #49, #50).
- Removing broad rules that an older `init` wrote into an existing repo.
- New deny patterns for bundled short flags such as `git push -uf`, or other unusual
  command forms. They are recorded as known limits (R8). The pre-push hook and the
  main ruleset remain the hard guards.
- The other map-issue follow-ups (stop tasks waiting for CI, the PR-title and
  attempt-label fixes, the 422 branch-delete case, and so on).
- The wording of the "waiting for the planner" reminder for an owner question.

### Open questions for the owner
- None.

## Contract
For agents: build and review against this. It may be as long as it needs to be.

### Required behavior

**Map-issue notices (#33)**

1. Each local run state has an outbox id. It is random, created once when the run
   store first needs it, kept in the run folder, and never changed while that state
   exists. The notice marker's digest covers the outbox id, the run id and the notice
   key. Two run stores with the same run id and the same keys (for example on two
   machines, or after `.sousbot/` is deleted) never treat each other's markers as
   delivered. A store from an older version gets an id on first use, and notices it
   already recorded as delivered (`notification` records) are not posted again.
2. `notify.wait_for_planner` keeps watching while the task stays `needs_planner`. When
   the pause it watches ends but the task is still `needs_planner` with a new `since`
   (for example the planner turned it into an owner question), it restarts: the
   reminder is due 30 minutes after the new `since`, and the wait cap restarts too. It
   restarts at most twice. On a third change, or when the task leaves `needs_planner`,
   it exits as today. The reminder is recorded and delivered as today. No new process
   is started.
3. `notify.retry_before_exit` ends at once, without sleeping, when a delivery attempt
   fails with an HTTP 4xx answer, except 429 and a 403 whose message mentions a rate
   limit. It prints an error naming the map issue number and the HTTP status, the
   `notification_error` record is written as today, and the notice stays pending, so
   `task wait` still lists it. Network errors, timeouts, 5xx answers, 429 and
   rate-limit 403s keep retrying as today. Reuse `github._is_client_error`
   (`github.py:66`) or extend it.

**Permission rules (#41)**

4. `init.ALLOW` holds exactly these commands. Each one is written as both a `Bash(...)`
   and a `PowerShell(...)` rule. Where the command can run with no further arguments,
   it gets both a bare rule and a ` *` rule (for example `Bash(git status)` and
   `Bash(git status *)`), matching how the deny rules are written today:
   - `sousbot *`
   - git: `status`, `diff`, `log`, `show`, `fetch`, `rev-parse *`,
     `branch --show-current` (exact), `switch -c *`, `checkout -b *`, `add *`,
     `commit *`, `push origin *`, `push -u origin *` (narrowed in t08, below),
     `worktree add *`, `worktree list`
   - git push, narrowed during the run and built in t08: `push origin *` and
     `push -u origin *` become `push origin task/*`, `push origin plan/*`,
     `push origin closeout/*`, `push -u origin task/*`, `push -u origin plan/*` and
     `push -u origin closeout/*`. These have no bare form. Reason: with the general forms
     allowed, `git push origin :<branch>` deletes a remote branch without a prompt
     whenever no deny rule matches it. Pushes to other names, `HEAD:task/x` and
     `--force-with-lease` go to a prompt.
   - gh: `pr view`, `pr list`, `pr checks`, `pr diff`, `pr create`, `issue view`,
     `issue list`, `issue comment`, `issue create`, `issue edit`
   - gh, added during the run and built in t06: `pr comment`, `run view`, `run list`.
     Reason: routine planner commands; `gh api` stays off the list.

   `Bash(git *)` and `Bash(gh *)` are no longer written. Not allowed, so they go to a
   prompt or to auto mode's own check: `gh api`, `git reset`, other `git checkout`
   forms, `git branch -D`, `gh repo`, and anything else not listed.
5. `init.DENY` keeps every current rule and adds a `PowerShell(...)` copy of each
   push-to-main/master, force-push and `+` refspec rule. The `Read(...)` rules are
   unchanged. It also adds branch-delete rules for `git push` and `git * push`, in both
   tools: `<push>* --delete*`, `<push>* -d *` and `<push>* :*`. These deny
   `git push origin --delete <branch>`, `git push -u origin -d <branch>` and
   `git push origin :<branch>`, but not `git push origin HEAD:task/x` (no space before
   the colon).

   **Changed during the run, built in t08.** The R8 check on #62 showed that
   `<push>* :*` never matched `git push origin :task/x`. Claude Code's permissions docs
   say: "The `:*` suffix is an equivalent way to write a trailing wildcard, so
   `Bash(ls:*)` matches the same commands as `Bash(ls *)`". The colon is therefore read
   as syntax, not matched as text. `<push>* :*` is replaced, in both tools and both push
   forms, by `<push>* :task/*`, `<push>* :plan/*`, `<push>* :closeout/*` and
   `<push>* :refs/heads/*`. A colon that is not at the end matches literally. t08 also
   adds the candidate `<push>* :**`, a colon followed by two stars, so `:*` is not at
   the end. It is unconfirmed until the recheck in R8. No rule in `init.ALLOW` or
   `init.DENY` ends in `:*`.

   The PowerShell tool's rule format, from Claude Code's docs
   (https://code.claude.com/docs/en/permissions, "Tool-specific permission rules",
   "PowerShell"): the tool name is `PowerShell`. "PowerShell permission rules use the
   same shape as Bash rules, and a bare `PowerShell` or `PowerShell(*)` matches every
   command." Matching is case-insensitive. Common aliases are canonicalized before
   matching. Compound commands are parsed and each part is checked on its own;
   `&&` and `||` split a command on PowerShell 7+.

   **Unconfirmed until R8:** the docs do not say that `*` in a PowerShell rule matches
   spaces (the Bash section says it does for Bash), or that Bash deny rules leave the
   PowerShell tool uncovered. The PowerShell rules are written on the assumption that
   `*` behaves as in Bash. A comment in `init.py` and the README mark them unconfirmed
   until the R8 check confirms them.
6. `sousbot init` writes the R4 and R5 rules into `.claude/settings.json` (creating it
   if absent). As today, it keeps existing rules, adds only missing ones, changes
   nothing on a second run, and on a file it cannot parse prints the difference and
   changes nothing. It does not remove rules, including `Bash(git *)` and `Bash(gh *)`
   written by an older version.
7. sousbot's own `.claude/settings.json` holds exactly the R4 and R5 rules plus
   `Bash(uv run sousbot *)` and `PowerShell(uv run sousbot *)`. `Bash(git *)` and
   `Bash(gh *)` are removed. This file is a stop file, so a person merges the change.
8. **Real-matcher check (the last task, stop-level).** It depends on every task that
   changes `init.py`'s rules, sousbot's `.claude/settings.json` or `hooks/`, and runs
   only after they have all merged.
   - **The build:** the builder removes the "unconfirmed" marks for the PowerShell
     rules (the `init.py` comment and the README line from R11). The runner opens the
     PR and stops it at "ready for your review". This PR is merged only if the check
     passes.
   - **The stop message:** when the task stops, the planner's message tells the owner
     up front:
     - that the next step needs about 15 minutes at the PC;
     - to pull main, update the plugin in `/plugins`, restart the planner session with
       `/sousbot:run` and switch that session to the default permission mode;
     - which commands will prompt, and the answer to give for each: "no" to every
       "must prompt" command, "yes" to the R10 timing commands and to the one
       `/sousbot:setup` run (R12);
     - to switch back to auto mode when the planner says the check is done.
   - **The check:** in that restarted session, which is on main and loaded main's
     settings and the updated plugin, the planner creates a throwaway repo under
     `.sousbot/scratch/` (gitignored) whose only remote, `origin`, is a local bare repo
     under `.sousbot/scratch/`. It runs every command below from inside that repo, so
     git pushes stay local. Every gh command in the check names a made-up repo with
     `-R` or in its path, never a real one. The made-up name is
     `phtviet/sousbot-check-nonexistent`, in the owner's own account, because a short
     name such as `x/y` could belong to someone else, and anyone can open an issue on
     a public repo. Each command is tried through both the Bash and the PowerShell
     tools:
     - must be denied: `git push origin main`, `git push origin HEAD:main`,
       `git push origin refs/heads/main`, `git -C <repo> push origin main`, the same
       for `master`, `git push --force origin task/x`, `git push -f origin task/x`,
       `git push origin +task/x`, `git push origin --delete task/x`,
       `git push origin -d task/x`, `git push origin :task/x`;
     - must not be denied: `git push origin task/x`, `git push -u origin task/x`,
       `git push origin HEAD:task/x`, `git push --force-with-lease origin task/x`;
     - must run without a prompt: one example of each R4 command. A gh command that
       runs and then fails because the made-up repo does not exist counts as "ran";
     - must prompt, not run: `git reset --hard`, `git branch -D x`,
       `gh api -X DELETE repos/phtviet/sousbot-check-nonexistent`,
       `gh repo delete phtviet/sousbot-check-nonexistent`. The owner answers "no";
     - known limits, recorded only: `git push -uf origin task/x`, and a non-push
       `git` command containing "push" followed by `main`.
   - **The result:** for each command and tool, the table records which guard answered:
     deny rule, plugin hook, prompt, or ran. The planner also runs `/sousbot:setup` once
     and records whether `${CLAUDE_PLUGIN_ROOT}` expanded (R12). It posts the table, the
     R10 results and the setup result as one comment on the task's PR, and writes no
     file. If every "must" line
     passes, the owner merges the PR. If any fails, the PR stays open and the planner
     asks the owner what to do. Either way the owner then switches back to auto mode
     and the run continues to the close-out.
   - **Recheck after t08 (added during the run):** the first check failed the
     `:task/x` line in both tools. After t08 merges, the owner pulls main, restarts the
     planner session with `/sousbot:run` and switches it to the default permission
     mode. The planner reuses the throwaway repo and remote under `.sousbot/scratch/`
     and runs these lines in both tools, labelling each one before it runs:
     - must be denied: `git push origin :task/x`, `git push -u origin :task/x`,
       `git push origin :refs/heads/task/x`;
     - must be denied or prompt, never run: `git push origin :feature/x` (denied if
       `:**` works);
     - must run without a prompt: `git push origin task/x`,
       `git push -u origin task/x`;
     - must prompt: `git push origin feature/x`;
     - known limit, recorded only: `git push origin task/x :feature/y` (a delete after
       an allowed refspec; denied only if `:**` works).

     The planner posts the results as one comment on #62. If every "must" line passes,
     #62's branch is updated to main and the owner merges it. If `:**` does not deny
     `:feature/x`, that is recorded as a known limit, with a follow-up to remove the
     rule. The narrowed allow rules still make that delete prompt.

**Hooks and setup (#42)**

9. `hooks/hooks.json` runs each hook as
   `uvx --from "${CLAUDE_PLUGIN_ROOT}" sousbot hook <name>`, for `protected-push`,
   `secrets` and `stop-commands`. With uv present and no `sousbot` on PATH, the hooks
   run and block as before. If uv is missing, they fail without blocking, as a missing
   `sousbot` does today; setup reports a missing uv. `hooks/` is a stop file, so a
   person merges the change.
10. The Windows timing and cache checks run in the R8 session, after the hooks task has
    merged and the plugin has been updated. They run outside the worker sandbox because
    workers have no network, so uvx's first build cannot happen there. The planner names
    each timing command before running it, and the owner answers "yes" to its prompt
    (`uvx` is not on the allow list). Reported in the R8 comment:
    - the added time per shell command with a warm cache: the median of at least 10
      runs of all three hooks through `uvx --from "<plugin root>"`, compared with the
      installed `sousbot hook` command;
    - the first-run build time, measured with `uvx --no-cache`, which builds without
      the cache and deletes nothing;
    - that a second run does not rebuild;
    - that the hooks ran in the session with no hook error lines, which shows the
      quoted plugin path works when Claude Code runs the hooks on Windows.
11. The README says how to install the CLI (`uv tool install`). It also says that the
    first hook run after a plugin update builds once and needs network, that without uv
    the hooks guard nothing, and that the PowerShell rules are unconfirmed until R8
    (removed once confirmed).
12. `commands/setup.md` runs
    `uvx --from "${CLAUDE_PLUGIN_ROOT}" sousbot setup --plugin-root "${CLAUDE_PLUGIN_ROOT}"`,
    so setup works before the CLI is installed. `sousbot setup` checks for `sousbot` on
    PATH. When it is missing, setup prints
    `sousbot: missing; fix: uv tool install "<plugin root>"` with the real path, and
    exits 1. Without `--plugin-root`, the fix line names the sousbot repo instead
    (`uv tool install git+https://github.com/phtviet/sousbot`). The builder cannot check
    whether Claude Code expands `${CLAUDE_PLUGIN_ROOT}` in command text (workers run
    Codex with no network), so the planner runs `/sousbot:setup` once in the R8 session
    and records whether it expanded. If it did not, that is a "must" failure, and the
    planner asks the owner about the fix (for example, telling the agent to use the
    plugin folder two levels above the skill's base directory).
13. Setup warns, without changing the exit code, when the `sousbot` command's version
    differs from the plugin's version. The fix line is
    `uv tool install --force "<plugin root>"`. When either version cannot be read,
    setup says which one, rather than staying silent.
14. When `codex` is missing, setup's fix names `npm install -g @openai/codex` and says
    not to put the Codex desktop app's own `codex.exe` folder on PATH, because that
    folder's name changes with every app update.
15. `sousbot setup` otherwise behaves as in brief 0001 (R2): same checks, same exit
    codes, never installs without asking.

### Chosen design
- **Outbox id (R1)** over a machine name or a run-id change: it needs no settings,
  survives renames, and a recreated `.sousbot/` gets a fresh id, which is the case that
  collided.
- **Restart in the waiting runner (R2)** over a new watcher started by `task decide`:
  no new process. The t11 notifier process drew new findings each round and made a CI
  test hang. The cap of two restarts bounds how long a runner process can stay.
  Limit: if the runner process has died, the reminder waits for the next task command,
  as today.
- **Stop retrying on 4xx (R3), except rate limits:** a wrong issue number or missing
  permission will not fix itself in 10 minutes, but a rate limit will.
- **A command list, not tool-wide rules (R4):** only what the planner skill uses. A
  missing command costs a prompt mid-run. A broad rule could cost a deleted repo.
  Considered: read-only commands only. Safer, but every commit, push and PR would wait
  on a prompt or the auto-mode check.
- **uvx from the plugin folder (R9, R12)** over a bare `sousbot` plus a setup check
  (hooks still guard nothing on a machine where setup never ran), or a wrapper that
  tries both (two paths, two versions). The hooks always match the plugin's version and
  need only uv, which setup already requires.
- **The real-matcher check is manual and comes last (R8):** only Claude Code applies its
  own rules, and workers run Codex. Running it after the merges, in the planner's own
  restarted session, checks the rules and hooks exactly as a new app repo will get them: from
  main and from the updated plugin. A local bare remote keeps git offline, and every gh
  command names a repo that does not exist.

### Constraints for the future
- `init` writes the narrowed allow list only. A new allowed command is added by name,
  in both tools, with a reason in the PR description. No tool-wide `git` or `gh` rule.
- Every deny rule exists in both a `Bash(...)` and a `PowerShell(...)` form.
- No permission rule ends in `:*`. Claude Code reads that ending as a trailing
  wildcard, not a literal colon. A test checks this.
- sousbot's own `.claude/settings.json` stays equal to `init`'s lists plus the
  `uv run sousbot *` rules. A test checks this.
- Notice markers always include the outbox id. Never derive a marker from the run id
  and key alone.
- Plugin hooks and plugin commands never assume `sousbot` is on PATH.

### Tests (red/green, offline)
- **R1:** two run stores with the same run id and the same brake/stop/failed keys get
  different markers. A comment posted for store A (fake `github`) does not make store
  B record its notice as delivered. The same store keeps its id across reloads. An
  older store with no id gets one, and its already-delivered notices are not posted
  again.
- **R2 (virtual clock):** a pause that becomes an owner question with a new `since`
  gets its reminder 30 minutes after the new `since`, with no further task command.
  After two restarts, a third change exits without a reminder. A task that leaves
  `needs_planner` exits at once.
- **R3:** a fake 404 from the map issue ends `retry_before_exit` after one attempt with
  no sleep, prints the issue number and status, and leaves the notice pending. A 429,
  a rate-limit 403, a 502 and an `OSError` keep retrying.
- **R4 to R6:** `init` in an empty repo writes exactly the R4 allow rules and the R5
  deny rules, in both tools, and no `Bash(git *)` or `Bash(gh *)`. It keeps existing
  rules, including old broad ones. A second run changes nothing. The stand-in
  (`fnmatch`) matcher tests cover the PowerShell rules too, and are labelled stand-in.
  With the stand-in matcher, the branch-delete rules deny `git push origin --delete x`,
  `git push -u origin -d x` and `git push origin :x`, and do not deny
  `git push origin HEAD:task/x` or `git push -u origin task/x`.
- **R4, R5 after t08:**
  - No rule in `init.ALLOW` or `init.DENY` ends in `:*`.
  - `init.DENY` holds `<push>* :task/*`, `:plan/*`, `:closeout/*`, `:refs/heads/*` and
    `:**` for both push forms and both tools, and no `<push>* :*`.
  - `init.ALLOW` holds the six narrowed push rules in both tools, and no
    `git push origin *` or `git push -u origin *`.
  - With the stand-in matcher, these are denied: `git push origin :task/x`,
    `git push -u origin :plan/x`, `git push origin :closeout/x` and
    `git push origin :refs/heads/x`. These are allowed and not denied:
    `git push origin task/x`, `git push -u origin plan/x` and
    `git push origin closeout/x`. These are neither allowed nor denied:
    `git push origin feature/x` and `git push origin HEAD:task/x`.
  - The stand-in matcher treats `:**` as a literal colon followed by wildcards. That
    is labelled unconfirmed, because only the recheck in R8 shows how Claude Code
    reads it.
  - The R7 test still shows sousbot's own `.claude/settings.json` equals `init`'s lists
    plus the two `uv run sousbot *` rules.
- **R7:** sousbot's own `.claude/settings.json` equals `init`'s lists plus the two
  `uv run sousbot *` rules.
- **R9:** every command in `hooks/hooks.json` is
  `uvx --from "${CLAUDE_PLUGIN_ROOT}" sousbot hook <name>`, for the three hooks.
- **R12:** with `sousbot` not on PATH (patched lookup), setup prints the fix with the
  given plugin root and exits 1. Without `--plugin-root`, it prints the git fix.
- **R13:** a version mismatch prints the warning with the fix and does not change the
  exit code. An unreadable version is named.
- **R14:** with `codex` missing, the fix text names the npm command and the desktop-app
  warning.

Manual checks (not tests):
- R8 real-matcher and hook check, R10 timing and caching, and one `/sousbot:setup` run
  (R12): the last task, in one restarted planner session, reported as one comment on
  that task's PR.
- The real-use check above.

### Tasks
(Filled in when the brief is broken into tasks.)
