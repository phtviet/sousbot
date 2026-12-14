# release files uncounted

Decision: More than ten files requires a stated reason and a warning, with planned and actual files recorded. The release files (`pyproject.toml`, `uv.lock`, `CHANGELOG.md`, `.claude-plugin/plugin.json`) stay listed in a task's files but do not count toward the ten.
Reason: Every task lists the same four release files, which left six for the task's own work. The limit is about review size; a dependency added in `pyproject.toml` is seen by the runner's reviewer and Codex reading the diff, not by a code check.
Date: 2026-12-15
Decided by: owner
Source: [0006-runner-output.md: Owner decisions](../briefs/0006-runner-output.md#owner-decisions)
Supersedes: [wide-task-warning](0018-wide-task-warning.md)
