# Changelog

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
