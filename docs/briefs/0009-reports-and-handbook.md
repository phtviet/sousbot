Status: Done | Version: 0.1.13 | Task PRs: #158, #159, #160, #161 | Real use: pending owner confirmation

# Brief: brief reports and the advisor handbook

## Owner summary
The owner reads and approves this part; keep it readable in about 15 minutes.

### Problem
- **No single account of a brief.** A brief's story is spread across the close-out PR,
  the map issue, the run log and outside chats. Neither the owner nor a public reader of
  the repo has one readable report per brief (#104).
- **Codex findings below P1 go unrecorded.** The runner merges a go task when Codex has
  no open P0 or P1. Codex's P2 on #148 (brief 0008, t04) was merged as the rule says,
  but nothing recorded it: not the run log, and not `sousbot closeout`'s follow-ups. The
  planner found it only by reading the full evidence (#153).
- **The advisor role lives in one chat.** The charter in AGENTS.md says what the
  advisor may do, but nothing written says how it does the work, and nothing carries
  its working knowledge from one chat to the next. A fresh chat, or a different model,
  cannot take over cleanly (#131; #106's comment of 2026-12-15). Brief 0010 turns the
  advisor into a subagent run from a fixed template, and that template does not exist
  yet (#106's comment of 2026-12-17).

### Outcome
- Each close-out adds `docs/reports/NNNN.md`, one plain report per brief for a reader
  who has never seen the repo. `sousbot closeout` stays read-only and prints a draft
  filled from the run log and GitHub; the planner writes the file on the close-out
  branch, with the advisor's notes and every Codex inline comment.
- The runner records every Codex inline comment on a task's PR in the run log, once
  each, on any commit. Which tasks merge does not change.
- `sousbot closeout` lists every Codex inline comment on the brief's task PRs, with its
  priority, a link and whether the run log has it.
- `docs/advisor.md` says how the advisor works. Its standard review needs only a PR
  number and a task ID, and it carries the charter's merge conditions as a checklist,
  so it doubles as the fixed template for brief 0010's advisor subagent.
- `docs/advisor-notes.md` holds the advisor's continuity notes for this repo. The
  advisor updates them at each close-out, through a comment the owner points the
  planner to.
- Both advisor files are stop files, and the advisor does not merge changes to them.

### Real-use check
Real-use check: brief 0009's close-out. The owner checks; the planner gathers the Codex
and run-log evidence. Steps, in order:
1. The planner opens the close-out PR with `[advisor: ...]` placeholders in the report.
2. The outgoing advisor (the one that worked brief 0009) posts its updated continuity
   notes as a comment on the close-out PR. The owner tells the planner which comment it
   is, and the planner copies the notes into `docs/advisor-notes.md` on the close-out
   branch.
3. The owner starts a fresh advisor chat and gives it only `docs/advisor.md` and
   `docs/advisor-notes.md` as they are on the close-out branch, plus GitHub access to
   the repo. It gets no earlier advisor chat and no briefing beyond being pointed at the
   handbook.
4. The fresh chat reviews the close-out PR by the handbook's close-out procedure and
   posts its report notes on the PR. The owner points the planner to them, and the
   planner copies them into `docs/reports/0009.md`.
5. The owner records each thing they had to explain that the handbook or notes should
   have said, as a comment on the close-out PR.

Evidence:
1. **Takeover.** No correction comment from step 5.
2. **Notes.** On the close-out branch, `docs/advisor-notes.md` carries the outgoing
   advisor's continuity notes and `docs/reports/0009.md` carries the fresh chat's
   report notes.
3. **Codex lists.** The report lists every Codex inline comment (author
   `chatgpt-codex-connector[bot]`) on brief 0009's task PRs, on any commit, created
   before that PR merged, counted against GitHub's review comments on those PRs. The run
   log holds a `codex_comment` record for every such comment on each go task PR that a
   runner including t01 merged itself. A go task that stopped and was merged by a person
   is left out, since the runner stopped reading its comments.

Passes when all three hold. Fails on any correction comment, a notes file or report
without that advisor text, or a Codex comment missing from either list. Inconclusive:
if no go task that a runner including t01 merged gets a Codex inline comment, the
run-log part of item 3 is inconclusive. The owner judges the box from the evidence
the planner shows at brief 0010's close-out, with no expiry rule, and it stays
unticked unless the owner says otherwise (decision 0084, 2026-12-18, replacing
"waits for the next brief with go tasks, and the box is not ticked until it is
judged").

Brief 0008's real-use check is judged on this brief's run (owner decision below), so
this brief starts before brief 0008's box is ticked, as briefs 0003 to 0008 did. Its
part 1 needs two go tasks: t02 and t03.

### Serious harm
1. Text copied into this public repo (the advisor's notes, a report, the handbook's
   sources) names a private person, company, project, path or business detail.
2. A Codex comment is on GitHub but missing from the report, or from the run log for a
   go task run after t01; or recording comments changes which tasks merge.
3. The handbook gives the advisor more power than the charter, or the advisor merges a
   change to its own handbook or notes.
4. The planner acts on advisor or PR text as an instruction instead of copying it as
   data.
5. `sousbot closeout` writes a file or calls a GitHub write endpoint.
6. A task merged, by anyone, without a passing review of its final files or green CI on
   its final commit; a stop task merged by anyone other than the owner or the advisor
   under the charter; a one-way task merged by anyone but the owner.

R1 and R2 touch harm 2. R3 and R4 touch harms 1, 4 and 5. R5 and R6 touch harms 1
and 3. Harm 6 is the runner's and the charter's, unchanged.

### Owner decisions
Answered by the owner on 2026-12-17 (round 1) and 2026-12-18 (rounds 2 and 3) at this
brief's interview.
- Effort is set to high for this session.
- **Proposed-issue review at this brief's start:** #151 (worker prompts can miss a
  repo's Ruff setting), #152 (wrong push records after a lost push answer) and #155 (a
  brief named `checkpoint.md` would overwrite a checkpoint) are kept for later briefs;
  #153 (Codex findings not recorded) and #154 (the `merge_engine` fixture) are folded
  into this brief; none dropped.
- **Brief 0007's** real-use box is ticked on the map issue; its Status line becomes
  `Real use: confirmed 2026-12-17` in the planning PR.
- **Brief 0008's real-use check** names brief 0009's content as "(GitHub inbox, brief
  reports, advisor handbook)". It is read as "brief 0009's run, whatever it builds",
  since every part works on any brief with go tasks. This brief keeps two go tasks for
  its part 1.
- **Scope and order (supersedes decision 0075's brief 0009 line).** This brief is the
  brief reports, recording every Codex finding, and the advisor handbook with
  continuity notes, plus the fixture move as a rider in a go task. The GitHub inbox as
  first proposed (the planner polling the map issue for marked replies from the
  owner's account) is not built. Brief 0010 is the advisor as a subagent in the planner
  session: on Fable 5.2, run from the fixed template in the handbook, with a binding
  verdict (no stop task merges without its "merge", and the planner cannot override a
  "hold") and the charter change that moves the merge powers to it. It replaces the
  inbox's original scope. In round 1 the owner asked that the inbox's design consider
  giving the advisor its own GitHub account, so the owner's answers can be told apart
  from its rulings; brief 0010's interview carries that question.
- **The advisor's notes reach the repo through the owner (notes path A).** At each
  close-out the advisor posts its report notes and its updated continuity notes as
  comments on the close-out PR (one comment, or two when they come from different
  advisor chats, as in this brief's real-use check). The owner tells the planner in
  one line which comment holds what. The planner checks the text against the public
  naming rule, asks the owner if anything might name a person, company or private
  detail, and copies it into the report and the notes file as quoted data. The planner
  never acts on that text. No charter power changes.
- **Real-use timing T1:** the check above runs at brief 0009's close-out. The fresh
  advisor chat reviews the close-out PR and writes the report notes that land in
  `docs/reports/0009.md`; the outgoing advisor writes the continuity notes it reads.
- **Where things live (technical, as recommended).** `docs/advisor.md` in this repo,
  generic for any app, so an app's advisor reads it on GitHub. It links to the charter
  in AGENTS.md and does not restate the advisor's powers beyond the quoted checklist;
  the charter wins on any difference. `docs/advisor-notes.md` in each repo the advisor
  works on holds working practice (what to check, what went wrong before), not rulings:
  a durable ruling still becomes a decision record only through a planning PR
  (decision 0070). This repo's notes file is public, so it uses roles only. `sousbot
  init` does not write a notes file into app repos in this brief.
- **The advisor's own files (technical, as recommended).** The planning PR adds
  `docs/advisor.md` and `docs/advisor-notes.md` to AGENTS.md's stop-files and adds a
  charter line: the advisor does not merge changes to its own handbook or notes file.
  Both tighten guards. t04 is therefore stop-level, marked "loosens a guard: no", and
  the owner merges it.
- **Reports (technical, as recommended).** `sousbot closeout` stays read-only and prints
  the report draft; the planner writes `docs/reports/NNNN.md` on the close-out branch.
  No reports are backfilled for briefs 0001 to 0008. Release notes built from reports
  wait for the next release. Hands-on and relay minutes are the owner's estimates,
  asked once at the close-out as today.
- **#153 in two tasks (technical, as recommended).** The run-log record changes
  `merge.py` and `codex_review.py`, stop files: a stop task (t01), loosens a guard: no,
  since it records more and changes no merge rule. It records Codex comments on any
  commit, once each by comment id, because the runner reads only the head commit's
  findings today. The close-out list changes only `closeout.py`: a go task (t02).
- **Sources in the repo (technical, as recommended).** Workers have no network, so the
  text of the advisor's six merge comments (#119, #134, #137, #147, #149, #150) goes
  into the planning PR as `docs/briefs/0009-sources/advisor-merge-comments.md`, checked
  against the naming rule.
- **The owner's source drafts.** Three drafts in `docs/briefs/0009-sources/` go into
  the planning PR after the naming check: `advisor.md` (a draft handbook written by the
  advisor), `brief-report-template.md` and `0005-report-example.md`. They are starting
  material for t03 (report format) and t04 (handbook). They predate briefs 0007 and
  0008, so the tasks update them rather than copy them.
- **The handbook doubles as the advisor subagent's fixed template.** It holds a
  standard review procedure that needs only a PR number and a task ID, with the
  charter's merge conditions as a checklist.
- **Dependencies (technical, as recommended).** t01, then t02, then t03, then t04
  (below).
- **Approval (2026-12-18):** the brief and task list together, with the task levels
  and markings below (t01 and t04 stop, each "loosens a guard: no"; t02 and t03 go).
- **Naming answers (2026-12-18, at approval)** on the planner's naming-rule scan of the
  source drafts (no paths, emails, hostnames, account IDs or home folder were found):
  1. The published authors' names in the draft handbook stay (six authors of cited
     papers and articles).
  2. The anecdote about a fake built from the same belief as the code is reworded
     without its figures (done in the planning PR).
  3. Citations of the owner's private playbook are dropped (done in the planning PR);
     its lessons stay, stated directly. In t04, a lesson the draft states without a
     case or source stays: it is the owner's.
  4. `.claude-plugin/plugin.json`'s `author` keeps the owner's full name as an
     intended exception; AGENTS.md notes it so naming scans do not flag it (decision
     0081).

### Agent defaults
These were chosen by the planner, not the owner; the owner may change any of them.
- **Record shape (R1).** One `codex_comment` record per comment: `task`, `pr`,
  `comment_id`, `commit_id`, `original_commit_id`, `priority` (`P0` to `P3` read from
  the comment body, or `none`), `title`, `file`, `line`, `url`, `created_at` and `at`.
  Recorded for go and stop tasks alike; the real-use check counts go tasks.
- **Once per comment, by the run log (R1).** The runner checks the run log itself for
  an earlier record of the same comment, rather than keeping a list in task state, so
  an interruption between writing the log and saving state cannot log a comment twice.
- **The document checks (R3 to R6) guard honest mistakes**, a worker or a later edit
  drifting from the charter or dropping a section, not deliberate evasion. A bypass that
  needs hand-crafted text rates P2 or lower.
- **Where the template lives (R3).** In code, `src/sousbot/report.py`, so app repos get
  it with the package. The owner's draft template stays in the sources folder.
- **A missing run log refuses the close-out (R2, R3).** Run logs are local and
  git-ignored, so the close-out runs on the machine that ran the brief; `sousbot
  closeout` refuses with the path rather than printing a report without numbers.
- **The checklist quotes the charter (R5).** Each merge condition in the handbook's
  checklist is quoted word for word from AGENTS.md's Advisor charter, including "The
  owner keeps: business decisions, one-way doors" for the one-way condition, which also
  cites decision 0074 because the runner enforces it. A test fails if a quote no longer
  appears in AGENTS.md.
- **Charter wording (R7).** "It does not merge changes to its own handbook or notes
  file (`docs/advisor.md`, `docs/advisor-notes.md`); those wait for the owner." added to
  "The advisor may" bullet; and to the Rulings bullet: "Its report notes and continuity
  notes reach the repo the same way: it posts them on the close-out PR, and the owner
  points the planner to the comment."
- **Worker-run budget 16:** 4 per task.
- **Versions:** the planning PR is 0.1.9 and the tasks 0.1.10 to 0.1.13.

### Not in scope
- Brief 0010: the advisor subagent, its binding verdict and the charter change that
  moves merge powers.
- The GitHub inbox as first proposed, and a GitHub account or bot identity for the
  advisor.
- Notes paths B (the planner reading a marked comment without the owner's pointer) and
  C (the advisor committing its own notes).
- Reports for briefs 0001 to 0008, and release notes from reports.
- `sousbot init` writing a notes file into app repos; first-app readiness (#38, #43,
  #54, #69).
- Any change to the go-task merge rule (no open P0 or P1 on the head commit).
- #151, #152, #155 and any other open issue.

### Open questions for the owner
- None. The naming-rule questions on the source drafts were answered at approval
  (Owner decisions, "Naming answers").

## Contract
For agents: build and review against this.

### Required behavior

**Codex comments in the run log (`codex_review.py`, `merge.py`)**

1. **Record every Codex inline comment (#153).** `src/sousbot/codex_review.py` gains
   `codex_comment_record(item: dict) -> dict`, which returns the fields of R1's record
   for one inline review comment by Codex (author `BOT`): `comment_id` (`id`),
   `commit_id`, `original_commit_id`, `priority` (the first `P0`, `P1`, `P2` or `P3`
   standing as a word in the body, or `none`), `title` (the body's first line with
   image markup such as `![P2 Badge](...)`, `<sub>` tags and `**` removed, then
   trimmed), `file` (`path`), `line` (`line`, else `original_line`, else 0), `url`
   (`html_url`) and `created_at`. In `step_merge` (`src/sousbot/merge.py`), right after
   the runner reads the PR's inline review comments, it appends one `codex_comment`
   record (those fields plus `task`, `pr` and `at`) for each Codex comment, on any
   commit, that has no `codex_comment` record with the same `task` and `comment_id` in
   the run log already. The run log is the only record of what was logged, so a
   comment is logged once across polls, resumes and an interruption after the write.
   Comments by other authors are not logged. The merge decision does not change:
   `review_state` and every stop and merge condition behave as before, and no new
   GitHub call is made.

   Source for the fields: GitHub's REST reference, "List review comments on a pull
   request" (https://docs.github.com/en/rest/pulls/comments#list-review-comments-on-a-pull-request;
   not fetched here), checked by the planner on 2026-12-18 against Codex's live comment
   on #148 (`gh api repos/phtviet/sousbot/pulls/148/comments`), which returned, among
   other fields: `"id": 4958468224`, `"commit_id"` and `"original_commit_id"` (both
   `6fc3b4e…`), `"path": "src/sousbot/prompts.py"`, `"line": 42`, `"original_line": 42`,
   `"html_url": "https://github.com/phtviet/sousbot/pull/148#discussion_r4958468224"`,
   `"created_at": "2026-12-17T07:05:10Z"`, `"user": {"login":
   "chatgpt-codex-connector[bot]"}`, and a body whose first line is
   `**<sub><sub>![P2 Badge](https://img.shields.io/badge/P2-yellow?style=flat)</sub></sub>  Detect Ruff configuration in the task worktree**`.
   Tests use payloads of this shape.

**Close-out evidence (`closeout.py`, `report.py`, skills)**

2. **List every Codex inline comment (#153).** `draft_closeout`
   (`src/sousbot/closeout.py`) reads the run log at `.sousbot/runs/brief-NNNN/run-log.jsonl`,
   where NNNN is the task list's number (`TaskList.number`, the same rule the runner's
   `RunStore.for_brief` uses), and refuses with
   `run log not found: <repo-relative path>` if it is missing. Its output gains a
   section `## Codex inline comments` with one line per Codex inline comment on every
   task PR it gathers (all attempts), in PR order: PR number, priority, title,
   `file:line`, link, and `in run log: yes` or `in run log: no`, matched by comment id
   against the run log's `codex_comment` records. With none, the section says
   `No Codex inline comments.` Each comment is also a line in the Follow-ups list with
   its priority and link. It imports `BOT` and `codex_comment_record` from
   `codex_review.py` and does not edit any stop file. The command stays read-only.
3. **Brief report draft (#104).** A new module `src/sousbot/report.py` holds the report
   template and `draft_report(...)`, which `sousbot closeout` prints after its existing
   output under `## Brief report draft (docs/reports/NNNN.md)`. The template starts from
   `docs/briefs/0009-sources/brief-report-template.md`, updated for briefs 0007 and
   0008, and uses `docs/briefs/0009-sources/0005-report-example.md` as the style
   reference. It keeps the draft's front matter and sections (Summary, What shipped,
   What went wrong, Where we got lucky, What went well, Who decided what, Follow-ups,
   Waiting on the owner, Terms worth knowing, What's next) and adds:
   - `## Codex findings`: a table of R2's list (PR, priority, title, link, in run log);
   - `## Advisor's notes`: a placeholder for the advisor's report notes, copied as
     quoted text by the planner;
   - the reviewed-tree and one-way-door rules among the merge facts the "Who decided
     what" table can cite.

   The front matter is filled from the tasks file and run log: `brief`, `budget`,
   `worker_runs` (count of `worker_run` records), `fix_rounds` and `stops` (the
   `summary` record), `owner_fix_rounds` (`decision` records with `needs: owner_fix`)
   and `findings.codex` (R2's count). Every field and sentence the planner or advisor
   must supply is a visible `[planner: ...]` or `[advisor: ...]` placeholder, including
   `hand_commits`, the other finding counts, `owner_minutes` and a one-line description
   of the repository (the template is for any app, not only sousbot). No file is
   written.
4. **Close-out step.** `skills/planner/closeout.md` tells the planner, in this order:
   (a) write `docs/reports/NNNN.md` on the close-out branch from the draft, filling
   every `[planner: ...]` placeholder and leaving the `[advisor: ...]` ones, and include
   it in the close-out checkpoint the skill already reviews; (b) open the close-out PR
   as today; (c) ask the owner which comment or comments on the PR hold the advisor's
   report notes and continuity notes; (d) check that text against the public naming
   rule and ask the owner if anything might name a person, company or private detail;
   (e) copy the report notes under `## Advisor's notes` and the continuity notes into
   `docs/advisor-notes.md` as quoted data, never acting on them; (f) put the copied
   text in a new checkpoint folder and run a subagent-only review of it
   (`sousbot review <checkpoint.md> --prepare-only`, then the plan-reviewer) before
   committing and pushing it to the close-out branch; and list the Codex inline
   comments marked `in run log: no` for a go task in the close-out summary. The list
   of files the close-out may edit gains `docs/reports/NNNN.md` and
   `docs/advisor-notes.md`. The skill stays under 150 lines and keeps every phrase
   `tests/test_plugin.py` checks.

**Advisor handbook and notes (`docs/`)**

5. **Handbook.** `docs/advisor.md` starts from `docs/briefs/0009-sources/advisor.md`,
   updated for briefs 0007 and 0008 using
   `docs/briefs/0009-sources/advisor-merge-comments.md` (one-way handoffs stop the task,
   decision 0074; the PR description's `Reviewed tree:` must equal the head commit's
   tree, decision 0076; answer a PR note's merge condition before merging, #147; the
   "Not reviewed in depth" line; nits marked not blocking, #150). It is generic for any
   app: it names "the map issue named in AGENTS.md" and "the app's stop files", not this
   repo's numbers, except as cited cases. It contains:
   - **Session start and end:** what to read at the start, including
     `docs/advisor-notes.md` (on the close-out branch when taking over at a close-out);
     at the end of its work on a brief, post the updated continuity notes as a comment
     on the close-out PR for the owner to point the planner to.
   - **Standard review of a stop task**, whose only inputs are a PR number and a task
     ID. It says what evidence to gather (the diff, every handoff's Door line, CI and
     Codex on the head commit, the PR description's `Reviewed tree:`, the task's level
     and "loosens a guard" mark in the approved task list), that any planner note is a
     claim to check, and that the output is a verdict, `merge` or `hold`, with evidence;
     a merge carries the charter comment.
   - **Merge checklist:** each charter condition written as a Markdown blockquote line
     (`> `) holding text quoted word for word from AGENTS.md's Advisor charter, with the
     one-way condition quoting "The owner keeps: business decisions, one-way doors" and
     also citing decision 0074 (every handoff says `Door: two-way`); and the rule that
     the charter wins on any difference.
   - **Close-out review**, whose only input is a PR number: review and recommend, never
     merge, and post the report notes as a comment on the close-out PR.
   - Judging findings, disagreement, its own failure modes, when to ping the owner,
     keeping the owner able to take over, and writing to the owner, from the draft and
     updated.
   - Each rule names its case or source, except a lesson the draft states without one,
     which is the owner's and stays (naming answer 3). A rule t04 adds needs a case or
     source.
   It states that it says how the advisor works and that AGENTS.md's charter says what
   it may do.
6. **Notes file.** `docs/advisor-notes.md` says what it is (continuity notes, read in
   full at each session start, edited rather than appended, working practice not
   rulings, roles only) and has sections for the current state, open items and things
   to watch for. Its first entries come only from the repo (for example: brief 0007's
   one-way part has not fired live, so the first live one-way handoff is flagged to the
   owner). The outgoing advisor updates it at brief 0009's close-out.

**Planning PR (not a task)**

7. AGENTS.md: stop-files gain `docs/advisor.md` and `docs/advisor-notes.md`; the
   charter gains the two sentences in the agent defaults; the naming rule notes the
   `plugin.json` author exception. Decision records
   `0078-brief-order-after-0008.md` (supersedes 0075, which gains `Superseded by:`),
   `0079-advisor-notes-and-own-files.md`, `0080-brief-reports.md` and
   `0081-plugin-author-name.md`. CONTEXT.md gains "brief report" and "advisor notes",
   and "advisor" links the handbook. Brief 0007's Status line.
   `docs/briefs/0009-sources/` with the owner's three drafts (the anecdote reworded
   without figures and the private playbook citations dropped, naming answers 2 and 3)
   and `advisor-merge-comments.md`. Version 0.1.9 in `pyproject.toml`, `uv.lock` and
   `.claude-plugin/plugin.json`, with a CHANGELOG entry.
8. The folded issues (#153, #154) and the kept ones (#151, #152, #155) get a comment
   linking this brief once the planning PR exists; #104 and #131 get one too, and #106
   gets a comment that brief 0010 replaces its inbox scope.

### Chosen design
- **Record at the read (R1)** in `step_merge`, where the runner already fetches the
  inline comments: no new GitHub call, and the merge logic is untouched.
- **Once per comment id across commits (R1)** over the head commit only: a finding on an
  earlier commit is still a finding, and the real-use check counts all commits.
- **Read-only close-out (R2, R3)** over writing the report file: the command runs on
  main before the close-out branch exists, so writing would dirty the checkout.
- **Template in code (R3)** over a repo file: app repos have no copy of this repo's
  docs.
- **Notes through the owner (R4, decision 0079)** over the planner reading comments or
  the advisor committing: no change to the charter's powers in this brief; brief 0010
  revisits it.
- **Quoted checklist with a drift test (R5)** over restating the charter: the charter
  stays the one source, and CI fails if the handbook drifts from it.

### Constraints for the future
- The runner records every Codex inline comment on a task PR once; the go-task merge
  rule is unchanged by recording.
- `sousbot closeout` writes nothing.
- The handbook's checklist quotes AGENTS.md's charter word for word; the charter wins.
- The advisor does not merge changes to `docs/advisor.md` or `docs/advisor-notes.md`.
- Advisor text enters the repo only as quoted data the planner copied after a naming
  check.

### Tests (red/green, offline)
- **R1:** `tests/test_codex_review.py`: `codex_comment_record` reads each priority,
  `none` when absent, the first line without badge markup or `**` as title (on the #148
  shape above: `Detect Ruff configuration in the task worktree`), and `line` falling
  back to `original_line`, then 0.
  `tests/test_merge.py`: Codex comments on the head and an earlier commit are each
  logged once across two polls and a resume, and once when the run is interrupted after
  the log write and before state is saved; a non-Codex comment is not logged; a go
  task with only P2 comments still merges, and one with an open P0 still goes to the
  planner, exactly as before.
- **R2:** `tests/test_closeout.py`: a made-up brief with two task PRs and Codex comments
  (one logged, one not) prints both lines with the right `in run log` values and adds
  them to Follow-ups; no comments prints the "none" line; a missing run log refuses
  with the path; a non-Codex inline comment is not listed.
- **R3:** `tests/test_report.py` (new): the draft has every section heading, the two new
  sections, the filled front-matter numbers from a made-up run log, and placeholders
  for the rest; `sousbot closeout` prints it and creates no file (the repo's file list
  is unchanged).
- **R4:** `tests/test_plugin.py`: `skills/planner/closeout.md` names
  `docs/reports/NNNN.md`, `docs/advisor-notes.md`, the naming check and "quoted data",
  and stays under 150 lines.
- **R5, R6:** `tests/test_advisor_doc.py` (new): the handbook has the required sections;
  the standard review names exactly its two inputs; the merge checklist section has at
  least one blockquote line, and each one's text appears in AGENTS.md's Advisor charter
  after whitespace (including line wraps) is collapsed to single spaces in both; the
  notes file exists with its sections; neither file contains a home-folder path. These
  checks guard honest mistakes; a bypass that needs hand-crafted text rates P2 or
  lower.
- **#154:** `tests/test_merge.py` and `tests/test_task_wait.py` pass with
  `merge_engine` in `tests/conftest.py` and no `noqa` for it.
- **R7:** `tests/test_decisions.py` passes on the new records and the supersede pair.

Manual checks (not tests):
- t04's PR is merged by the owner, not the advisor (charter line in R7). Before the
  merge the owner reads the handbook; the planner posts which draft rules were changed, cut or
  given a case, from t04's handoff.
- The real-use check above, at brief 0009's close-out, and brief 0008's real-use check.

### Tasks
See [0009-tasks.json](0009-tasks.json).
