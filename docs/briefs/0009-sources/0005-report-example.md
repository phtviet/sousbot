---
brief: "0005"
title: Stop tasks finish in the runner
status: done
version: 0.0.71
closed: 2026-12-15
worker_runs: 8
budget: 16
fix_rounds: 0
owner_fix_rounds: 0
stops: 3
hand_commits: 0
findings: {codex: 3, plan_reviewer: 21, advisor: 1}
owner_minutes: {active: 10, relay: 10}
---

# Brief 0005 report: Stop tasks finish in the runner

## Summary

Brief 0005 made stop-level tasks finish inside the runner. They now wait for CI and
Codex's review before stopping, and the owner can send a stopped task back for a fix
without anyone committing to it by hand. It was the first brief with no hand commits
and no fix rounds. The new fix path itself went unused, because no task needed a
change, so its real test is brief 0006.

*sousbot is an agentic coding framework: a planner breaks work into briefs and tasks,
Codex workers build and review each task as a PR, and the owner decides at the start
and end. [VISION.md](../../VISION.md) has the details.*

## What shipped

- **Stop tasks wait for CI and Codex** ([#107](https://github.com/phtviet/sousbot/pull/107)).
  A stop message now ends with `CI: passed; Codex: reviewed the latest commit`
  instead of arriving before either had run. It was in use by the next task:
  [#108](https://github.com/phtviet/sousbot/pull/108) and
  [#109](https://github.com/phtviet/sousbot/pull/109) stopped this way.
- **Owner fix rounds** ([#108](https://github.com/phtviet/sousbot/pull/108),
  [#109](https://github.com/phtviet/sousbot/pull/109)). `sousbot task decide` accepts
  a fix for a task stopped at its open PR. It first fast-forwards to any commits
  already on the branch, and refuses if the histories have diverged.
- **Contract tests** ([#110](https://github.com/phtviet/sousbot/pull/110)). These
  check that every `sousbot` command written in the skills is one the code accepts,
  so skill text and code can't silently drift apart.

## What went wrong

### `sousbot closeout` crashed on Windows

- **Impact:** the close-out command failed on the first run. The planner worked
  around it for that one run.
- **Root cause:** commands print with the Windows console's default encoding, which
  can't represent many characters.
- **Trigger:** Codex's review summary on a task PR contains ✅.
- **Caught by:** the planner, running the close-out. No test covers non-ASCII
  output.
- **Fix:** every command prints UTF-8
  ([#113](https://github.com/phtviet/sousbot/issues/113), brief 0006).
- **Repeat?** No. It is the first time.

## Where we got lucky

Nothing this brief.

## What went well

- **No hand commits and no fix rounds,** down from three hand commits and two fix
  rounds in brief 0004.
- **The checkpoint reviews found a real mismatch before anything was built.** The
  plan reviewer and Codex both flagged a skill line naming `sousbot review` without
  the argument the code requires. The contract tests would have failed on it, so
  the task list was changed to fix that line first.
- **Each contract test was shown failing on a broken sample** before it was accepted,
  so the tests prove something.

## Who decided what

| Decision or merge | Decided by | Evidence |
|---|---|---|
| Tag 0.1.0 after brief 0006 | owner | decision 0065 |
| Owner fix rounds count toward the three-round limit | owner | decision 0066 |
| Merges of #103, #107, #108, #109 and #116 | owner | PRs |
| Merge of #110 (a go task) | runner | PR |
| Drop checklist item 12 | owner, on the advisor's recommendation | [#116](https://github.com/phtviet/sousbot/pull/116) |

## Follow-ups

| Issue | Type | Priority | Done when |
|---|---|---|---|
| [#111](https://github.com/phtviet/sousbot/issues/111) | repair | P2 | a stop on a failed review reports CI's actual result |
| [#113](https://github.com/phtviet/sousbot/issues/113) | repair | P2 | `sousbot closeout` prints ✅ on Windows without a workaround |
| [#117](https://github.com/phtviet/sousbot/issues/117) | mitigate | P3 | release files don't count toward the 10-file limit |

[#112](https://github.com/phtviet/sousbot/issues/112) and
[#114](https://github.com/phtviet/sousbot/issues/114) were closed as not worth fixing.

## Waiting on the owner

Brief 0005's "in real use?" box. Its check is brief 0006's run: no hand commits on
task PRs, and every requested change made through an owner fix round.

## Terms worth knowing

- **Contract test:** a test that checks two parts of a system agree on what they
  exchange. Here, that's the commands the planner's skills tell it to run and the
  commands the runner accepts. If either side changes alone, CI fails.
- **Owner fix round:** a fix round started by the owner, not by a review finding. It
  goes through the same fixer, test rerun and review as any other.

## What's next

Brief 0006: accurate runner output and start checks, then the 0.1.0 tag.
