"""Brakes, enforced by the runner (R17).

- A 4th fix round is refused: the task stops.
- A worker run past the worker-run budget (`worker_run_budget` in the tasks
  file) is refused: the run stops. Once the owner raises the budget,
  `sousbot task start` resumes the task from the step where it stopped.
- A `STOP` file at the repo root halts the run at the next step boundary.
  Once the file is removed, `sousbot task start` resumes the task.
- A usage limit permits two waits of at most six hours to the reset, with a
  minute's margin. Other limits stop the task and can be continued by its owner.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

MAX_FIX_ROUNDS = 3
STOP_FILE = "STOP"

BRAKE_BUDGET = "budget"
BRAKE_STOP_FILE = "stop_file"
BRAKE_FIX_ROUNDS = "fix_rounds"
BRAKE_USAGE_LIMIT = "usage_limit"
USAGE_LIMIT_MAX_WAIT = timedelta(hours=6)
USAGE_LIMIT_RETRIES = 2
USAGE_LIMIT_MARGIN = timedelta(minutes=1)
RESUMABLE_BRAKES = (BRAKE_BUDGET, BRAKE_STOP_FILE, BRAKE_USAGE_LIMIT)


def usage_limit_wait(reset: datetime | None, ended: datetime, moment: datetime,
                     retries: int) -> datetime | None:
    """The next permitted retry moment, or None when the owner must continue it."""
    if reset is None or reset - ended > USAGE_LIMIT_MAX_WAIT or retries >= USAGE_LIMIT_RETRIES:
        return None
    return max(reset, moment) + USAGE_LIMIT_MARGIN


def stop_file_reason(repo_root: Path) -> str | None:
    if (repo_root / STOP_FILE).exists():
        return f"a {STOP_FILE} file exists at the repo root"
    return None


def budget_reason(used: int, budget: int) -> str | None:
    if used >= budget:
        return (
            f"the worker-run budget is used up ({used} of {budget}); raise "
            "worker_run_budget in the tasks file to resume"
        )
    return None


def fix_round_reason(next_round: int) -> str | None:
    if next_round > MAX_FIX_ROUNDS:
        return f"fix round {next_round} refused: the limit is {MAX_FIX_ROUNDS} fix rounds"
    return None
