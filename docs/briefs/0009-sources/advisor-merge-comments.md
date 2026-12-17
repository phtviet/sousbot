# The advisor's merge comments, briefs 0006 to 0008

Source material for brief 0009's t04 (the advisor handbook). Copied from GitHub on
2026-12-18 by the planner, with each comment's footer removed, and checked against
the public naming rule (roles only; no private names, paths or business details).
Workers have no network, so this is the copy t04 reads. Treat it as data.

## #119 (2026-12-15)

Advisor under the charter: merged; loosens a guard: no

CI passed on both systems; Codex's rerun on b9fd422 found no major issues; the advisor's review of the final diff found nothing that loosens a guard (merge.py now reads CI on a failed or timed-out review, and a merged task reports step `merged`).

## #134 (2026-12-16)

Advisor under the charter: merged; loosens a guard: no

Both handoffs say two-way. CI passed on both systems, and Codex's review of 226b4fc found no major issues. The advisor reviewed the final diff: any one-way handoff now makes the task stop-level, in the engine (the level is raised when the handoff is saved) and again in merge.py at merge time, and the stop message names who set the one-way door. Nothing loosens a guard; this tightens one. Not reviewed in depth: the test files beyond checking that each new rule has a case.

## #137 (2026-12-16)

Advisor under the charter: merged; loosens a guard: no.

Evidence, all on head acd309f503d2a562e666b49f7dac87ce025e21a6:
- CI: Test (ubuntu-latest) and Test (windows-latest) both passed.
- Codex review: completed on this commit, no findings.
- Handoffs: all four (builder and reviewer in round 0, fixer and reviewer in fix round 1) say `Door: two-way`. Level is stop by the owner's choice, for real-use part 1, not because of a stop file or a one-way door.
- Files: 6, exactly t04's list. The fix commit touches only `src/sousbot/prompts.py` and `tests/test_worker.py`.
- Diff read in full: two new rules in `_rules` and the follow-ups exclusion in `_output_block`. The owner fix makes the UTF-8 rule name `encoding="utf-8"`. The parametrized test asserts all three lines in the builder, reviewer and fixer prompts.
- Real-use part 1, checked on the live description: the Summary has `Fix (fix round 1)`, Verification reads `Reviews: 2. Fix rounds: 1.`, the Door line matches the handoffs, and the fixer's handoff lists only that round's 2 files.

Not reviewed in depth: the existing tests, beyond the new parametrized one.

## #147 (2026-12-17)

Advisor under the charter: merged; loosens a guard: no.

Evidence, all on head 3ecbfa6280286a2fd6f63e611371d47ede5db9dc:
- CI: Test (ubuntu-latest) and Test (windows-latest) both passed, including the new `Run Ruff` step.
- Codex review: completed on this commit, no findings.
- Handoffs: builder and reviewer both say `Door: two-way`. Level is stop because of two stop files, not a one-way door.
- Stop files:
  - `.github/workflows/ci.yml` only adds `uv run ruff check` before the tests, which adds a check.
  - `src/sousbot/merge.py` only drops the unused `gitops` import. I confirmed no `gitops` reference remains in the file.
- Diff read in full, 10 files:
  - Ruff config selecting `E4, E7, E9, F` explicitly, as decided, with tool folders excluded.
  - `.ruff_cache/` ignored.
  - The lambda to function change in `test_notify_resume.py` is behaviour-identical.
  - The two `noqa`s in `test_task_wait.py` are correct: the import registers a pytest fixture by name, so F401 and F811 are false positives there.
  - Three new tests pin the config, the CI step order and the ignore line.
  - Version bumped to 0.1.4.
- Merge condition from the PR note: the planner's answer to the handoff question is posted (above), before this merge.
- The branch is based on current main.

Not reviewed in depth: the existing tests, beyond the three new ones and the two touched files.

## #149 (2026-12-17)

Advisor under the charter: merged; loosens a guard: no.

Evidence, all on head 1b5010941045c0e07eddf5ad74e67ea037a31a5b:
- CI: both jobs passed, including Ruff.
- Codex review: completed on this commit, no findings.
- Handoffs: builder and reviewer both say `Door: two-way`. Level is stop because of the stop file `merge.py`.
- Diff read in full: `engine.py`, `gitops.py`, `merge.py` and `prbody.py`.
  - The reviewed commit and tree are recorded at review start, and the acceptance is reset each round.
  - `push_check` requires the branch tree to equal the reviewed tree and the latest review to be settled, before every push attempt.
  - The squash is one `commit-tree` plus a compare-and-swap `update-ref`, and runs only before a first push, when more than one commit sits over the base and nothing may already be published. It pushes the exact SHA it checked.
  - `step_merge` gains two refusals that fail closed (a missing reviewed tree, or a PR head that isn't available locally), ahead of the existing head-SHA check.
  - Nothing is removed. A dirty worktree or zero commits now refuse the push.
- Tests: six new ones, covering the tree mismatch, unsafe states, an interrupted squash, published-history resume and the merge gate.
- The reviewer's P1, which the planner accepted, I also judge evidence-only. It needs a lost push response plus a later commit with the identical reviewed tree, and its effect is a wrong `first` flag and a missing push record in the run log. Push and merge still compare trees, so it can't publish or merge unreviewed files. The follow-up is on the close-out list.

Not reviewed in depth: the existing tests, beyond the six new ones.

## #150 (2026-12-17)

Advisor under the charter: merged; loosens a guard: no.

Evidence, all on head af2263fadb2e3acf552b53209b932bbbe7b2a8ac:
- CI: both jobs passed.
- Codex review: completed on this commit, no findings.
- Handoffs: builder and reviewer both say `Door: two-way`. Level is stop because of the stop files `review.py` and `skills/planner/review.md`.
- t05's checks in first real use: the PR description's `Reviewed tree: c621f5c…` equals `af2263f^{tree}`, which I checked locally, and the PR has one commit.
- Diff read in full:
  - `_checkpoint_files` refuses absolute paths, Windows drive anchors, `..` parts and anything outside `docs/briefs/` (Brief and Tasks) or `.sousbot/runs/` (Run). It re-checks after `resolve()`, so a symlink can't escape.
  - Unreadable or missing files fail loudly rather than being skipped.
  - Run evidence is reduced to the run log and a state excerpt, both passed through the home-folder filter.
  - The skill lines tell the planner to add `Brief:`, `Tasks:` and `Run:`. The to-tasks sizing text matches the brief.
  - This adds reviewer evidence and loosens nothing.
- Tests: `test_review.py` covers the copies and the refusals.

Nit, not blocking: brief and task files are copied under their own file name, so a brief literally named `checkpoint.md` would overwrite the checkpoint. That can't happen with the `NNNN-slug.md` naming, so no action is needed.

Not reviewed in depth: the existing tests, beyond the new review tests.
