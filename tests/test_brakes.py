from pathlib import Path

from sousbot.brakes import MAX_FIX_ROUNDS, budget_reason, fix_round_reason, stop_file_reason


def test_stop_file(tmp_path: Path) -> None:
    assert stop_file_reason(tmp_path) is None
    (tmp_path / "STOP").write_text("")
    assert stop_file_reason(tmp_path) == "a STOP file exists at the repo root"


def test_budget() -> None:
    assert budget_reason(23, 24) is None
    reason = budget_reason(24, 24)
    assert reason is not None and "24 of 24" in reason and "worker_run_budget" in reason
    assert budget_reason(30, 24) is not None


def test_fix_rounds() -> None:
    assert MAX_FIX_ROUNDS == 3
    assert all(fix_round_reason(n) is None for n in (1, 2, 3))
    assert fix_round_reason(4) == "fix round 4 refused: the limit is 3 fix rounds"


def test_usage_limit_policy_boundaries():
    from datetime import datetime, timedelta, timezone
    from sousbot.brakes import RESUMABLE_BRAKES, usage_limit_wait
    end = datetime(2026, 12, 30, 4, tzinfo=timezone.utc)
    assert "usage_limit" in RESUMABLE_BRAKES
    assert usage_limit_wait(end + timedelta(hours=6), end, end, 1) == end + timedelta(hours=6, minutes=1)
    assert usage_limit_wait(end + timedelta(hours=6, seconds=1), end, end, 0) is None
    assert usage_limit_wait(end, end, end, 2) is None
    assert usage_limit_wait(None, end, end, 0) is None
    assert usage_limit_wait(end, end, end + timedelta(seconds=30), 0) == end + timedelta(seconds=90)
