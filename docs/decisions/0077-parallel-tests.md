# parallel tests

Decision: The test suite runs in parallel with pytest-xdist, set in `pyproject.toml` as `-n auto --maxprocesses 6`, locally and in CI, and must give the same passed and skipped counts as a serial run. Workers keep running the full suite; no test-selection step. Ruff checks pyflakes and pycodestyle errors (`E4`, `E7`, `E9`, `F`, selected explicitly) in CI and before each worker handoff. The runner and everything it starts run at below-normal priority.
Reason: The suite's cost is spread across about 1,200 tests (675 s serial on an 8-core machine), so parallel runs cut it most; test selection could miss tests. The cap of 6 and the lower priority keep the owner's machine usable.
Date: 2026-12-17
Decided by: owner
Source: [0008-faster-tasks.md: Owner decisions](../briefs/0008-faster-tasks.md#owner-decisions)
