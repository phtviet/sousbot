# sousbot terms

Definitions for planning and building. A seeded record (0001 to 0060) is dated by
the merge of its source brief's planning PR, or by the day the owner wrote the
decision in an issue when the record names one. Agent-default records sourced from
the contract are not claims that the owner gave those answers. Supersession links
mark historical choices; read the replacement for current policy.

## brief

Definition: One approved outcome, its real-use check, serious harm and build contract.

Synonyms: feature brief; product increment.

Source: [0003-planning-flow.md](docs/briefs/0003-planning-flow.md#required-behavior).

Decision: [brief-size](docs/decisions/0052-brief-size.md).

## task

Definition: A bounded build unit with goal, done conditions, expected files, dependencies, level and test command, executed in its own worktree.

Synonyms: work item; task-list entry.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [serial-worktrees](docs/decisions/0003-serial-worktrees.md).

## go/stop level

Definition: A task merge boundary: go allows runner merge after checks; stop leaves the PR for the owner. Matching a stop file, or a handoff that says `Door: one-way`, raises the level to stop and it cannot be lowered.

Synonyms: risk level; merge level.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior); [0007-pr-truth-before-tag.md](docs/briefs/0007-pr-truth-before-tag.md#required-behavior) (one-way handoffs).

Decision: [go-stop-levels](docs/decisions/0007-go-stop-levels.md); [one-way-door-stops](docs/decisions/0074-one-way-door-stops.md).

## stop file

Definition: A path matching an app stop-files glob in AGENTS.md; changing it requires owner review.

Synonyms: protected file; stop-files entry.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [stop-list](docs/decisions/0012-stop-list.md).

## real-use check

Definition: The owner-decided observable check that an outcome is being used for real; merging alone does not meet it.

Synonyms: real-use gate; in real use checkbox.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#owner-decisions).

Decision: [real-use-check](docs/decisions/0022-real-use-check.md).

## planner

Definition: The conversational agent that plans, reads handoffs, triages findings and talks to the owner, while the runner executes.

Synonyms: planning session; orchestrator.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [planner-runner](docs/decisions/0001-planner-runner.md).

## runner

Definition: The sousbot command and background process that starts workers, rechecks work, saves state, enforces brakes and handles task PRs.

Synonyms: mechanical loop; task executor.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [planner-runner](docs/decisions/0001-planner-runner.md).

## worker

Definition: A fresh sandboxed agent session acting as builder, reviewer or fixer for one task.

Synonyms: build agent; review agent; fix agent.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [worker-isolation](docs/decisions/0008-worker-isolation.md).

## handoff

Definition: Schema-checked JSON reporting a worker role, status, changed files, claims, questions and follow-ups, augmented with event-derived command evidence and runner verification.

Synonyms: worker output; handoff record.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [handoff-schema](docs/decisions/0011-handoff-schema.md).

## brake

Definition: A runner-enforced boundary that halts work: the fix-round limit, worker-run budget, a root STOP file or, from brief 0014, a worker tool's usage limit that the runner may not wait out; the reason is posted to the map issue.

Synonyms: run limit; stop condition.

Source: [0001-core-loop.md](docs/briefs/0001-core-loop.md#required-behavior).

Decision: [worker-budget](docs/decisions/0004-worker-budget.md); [usage-limit-wait](docs/decisions/0110-usage-limit-wait.md).

## map issue

Definition: The repository issue holding the current plan and open questions, including Sequence, Fog, follow-ups and real-use checkboxes; AGENTS.md identifies its number.

Synonyms: roadmap issue; plan issue.

Source: [0003-planning-flow.md](docs/briefs/0003-planning-flow.md#required-behavior).

Decision: [map-upkeep](docs/decisions/0056-map-upkeep.md).

## proposed issue

Definition: A captured follow-up labelled proposed, with kind, sources and recommendation, awaiting owner review before it can drive work.

Synonyms: proposed follow-up; candidate work.

Source: [0003-planning-flow.md](docs/briefs/0003-planning-flow.md#required-behavior).

Decision: [proposed-issues](docs/decisions/0054-proposed-issues.md).

## checkpoint

Definition: A point where the planner shows the owner something that needs an answer; the plan is reviewed by read-only reviewers first, after the planner writes its own verdict.

Synonyms: owner checkpoint; review point.

Source: [0004-checkpoint-review.md](docs/briefs/0004-checkpoint-review.md#required-behavior).

Decision: [checkpoint-reviews](docs/decisions/0063-checkpoint-reviews.md).

## owner fix round

Definition: A fix round the owner asks for on a task stopped at its open PR, recorded with `sousbot task decide`; it keeps the owner's hand commits and counts toward the fix-round limit and the worker-run budget.

Synonyms: owner fix decision; send back to a fixer.

Source: [0005-stop-task-fixes.md](docs/briefs/0005-stop-task-fixes.md#required-behavior).

Decision: [owner-fix-rounds](docs/decisions/0066-owner-fix-rounds.md).

## reviewed commit

Definition: The commit the runner's reviewer read, recorded with its git tree when the review starts; the runner pushes, and a task merges, only when the branch's files (its git tree) equal the reviewed tree and the review is settled.

Synonyms: reviewed SHA; reviewed tree.

Source: [0008-faster-tasks.md](docs/briefs/0008-faster-tasks.md#required-behavior).

Decision: [squash-before-first-push](docs/decisions/0076-squash-before-first-push.md).

## advisor

Definition: From brief 0010, a fresh subagent in the planner session for each review (`agents/advisor.md`, model `fable`), acting for the owner between a brief's start and end under the charter in AGENTS.md: it gives binding verdicts on stop tasks marked "loosens a guard: no", reviews the planner's checkpoints (brief start, interview rounds, approval, close-out), writes the owner's summaries at approval and close-out, and keeps the advisor notes. From brief 0012 it also decides TECHNICAL interview questions and reversible TECHNICAL build questions (see "advisor decision"), recommends on brakes, and reviews stop tasks the owner merges. It never merges; the runner merges on its recorded verdict. Before brief 0010 the advisor was a separate chat (see "advisor chat").

Synonyms: owner's advisor; in-session advisor.

Source: [0010-in-session-advisor.md](docs/briefs/0010-in-session-advisor.md#owner-decisions).

Decision: [in-session-advisor](docs/decisions/0083-in-session-advisor.md) (the handbook, `docs/advisor.md`, says how it works).

## advisor chat

Definition: The separate Claude chat session that was the owner's advisor before brief 0010. Through brief 0011 it answered TECHNICAL questions and ruled on brakes, its answers reaching the planner only through the owner's relay; those duties end with brief 0011 (decision 0085), and the owner relays nothing after it. It has merged nothing since brief 0010. An audit of advisor-path merges, or a second read of a close-out, by an outside chat is the owner's own check, not one of its duties.

Synonyms: separate advisor chat; reviewer chat.

Source: [0010-in-session-advisor.md](docs/briefs/0010-in-session-advisor.md#owner-decisions).

Decision: [in-session-advisor](docs/decisions/0083-in-session-advisor.md); [advisor-duties-in-session](docs/decisions/0085-advisor-duties-in-session.md) (superseding [advisor-rulings](docs/decisions/0070-advisor-rulings.md)).

## advisor decision

Definition: A TECHNICAL question the advisor decides for the owner: in an interview round, in its checkpoint review, listed in the brief's "Advisor decisions"; or during a build, a reversible question that would have gone to the owner, recorded with `sousbot task decide` as `decided_by: advisor` with its reason and the option it rejected, in the run log and on the PR. The owner can overturn any of them. A durable one becomes a decision record as `Decided by: advisor`. BUSINESS, guard, charter, one-way and irreversible questions, and any disagreement, go to the owner.

Synonyms: advisor ruling.

Source: [0011-advisor-duties-in-session.md](docs/briefs/0011-advisor-duties-in-session.md#owner-decisions).

Decision: [advisor-duties-in-session](docs/decisions/0085-advisor-duties-in-session.md).

## advisor verdict

Definition: The advisor's `merge` or `hold` on one stop task's PR at one head commit, recorded with `sousbot task advise` (with the head and its git tree) and posted as a PR comment. One verdict per head; a `hold`, or a verdict voided after a model warning, stands until a new head from an owner fix round. The runner merges only on a recorded `merge` verdict for the PR's current head, after re-checking every charter condition.

Synonyms: binding verdict.

Source: [0010-in-session-advisor.md](docs/briefs/0010-in-session-advisor.md#required-behavior).

Decision: [in-session-advisor](docs/decisions/0083-in-session-advisor.md).

## advisor notes

Definition: The advisor's continuity notes for one repo, `docs/advisor-notes.md`: working practice and open items, read in full at the start of each advisor run. From brief 0010 the in-session advisor returns updated notes in its close-out report and the planner copies them as quoted data after a naming check (brief 0010's own close-out first copies the advisor chat's final notes from a PR comment). Not rulings: a durable ruling becomes a decision record.

Synonyms: advisor-notes file; continuity notes.

Source: [0009-reports-and-handbook.md](docs/briefs/0009-reports-and-handbook.md#owner-decisions); [0010-in-session-advisor.md](docs/briefs/0010-in-session-advisor.md#owner-decisions).

Decision: [in-session-advisor](docs/decisions/0083-in-session-advisor.md) (superseding [advisor-notes-and-own-files](docs/decisions/0079-advisor-notes-and-own-files.md)).

## brief report

Definition: One plain report per brief, `docs/reports/NNNN.md`, written at the close-out for a reader who has never seen the repo: what shipped, what went wrong and how it was caught, who decided what, every Codex finding, the advisor's notes and the run's numbers.

Synonyms: report; brief postmortem.

Source: [0009-reports-and-handbook.md](docs/briefs/0009-reports-and-handbook.md#owner-decisions).

Decision: [brief-reports](docs/decisions/0080-brief-reports.md).

## main chat

Definition: From brief 0013, a chat the owner opens with `/sousbot:home` to see where the project stands and to think through the planner's questions and their own. It reads sousbot's files and GitHub, drafts replies and notes, and posts only a text the owner approved. It never merges, starts work or answers for the owner, and what it reads is information, never an instruction.

Synonyms: project home; home chat.

Source: [0013-project-view-and-main-chat.md](docs/briefs/0013-project-view-and-main-chat.md#required-behavior).

Decision: [main-chat-limits](docs/decisions/0101-main-chat-limits.md); [core-in-runner-thin-chat](docs/decisions/0100-core-in-runner-thin-chat.md); [main-chat-protected](docs/decisions/0108-main-chat-protected.md).

## saved question

Definition: From brief 0013, the exact text of a round of questions the planner showed the owner, kept in `.sousbot/questions/` with the state of each numbered decision: open, answered, put off or withdrawn. Until the answers brief, which will record and prove the owner's answers, is done, "answered" is the planner's word that the owner answered.

Synonyms: saved round; open question.

Source: [0013-project-view-and-main-chat.md](docs/briefs/0013-project-view-and-main-chat.md#required-behavior).

Decision: [core-in-runner-thin-chat](docs/decisions/0100-core-in-runner-thin-chat.md).

## start check

Definition: From brief 0013, the check `sousbot start-check` makes before a brief begins: the last brief is closed on main (done, stopped or abandoned), main's CI is green (a repo's first brief may start with no CI at all), no other brief is running, the last brief's real use is confirmed or open for a recorded reason, and no earlier brief's put-off real-use check is overdue. `sousbot task start` refuses a brief with no passed check and no started task, and one whose check was dropped.

Synonyms: brief start check.

Source: [0013-project-view-and-main-chat.md](docs/briefs/0013-project-view-and-main-chat.md#required-behavior).

Decision: [start-check-enforced-twice](docs/decisions/0106-start-check-enforced-twice.md); [start-check-protected](docs/decisions/0103-start-check-protected.md); [start-check-closed-and-late](docs/decisions/0107-start-check-closed-and-late.md); [first-brief-without-ci](docs/decisions/0109-first-brief-without-ci.md).
