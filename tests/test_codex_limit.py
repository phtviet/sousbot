"""Usage limit reader contract, version 1."""
import json
from datetime import datetime, timedelta, timezone, tzinfo

import pytest

from sousbot.codex_limit import read_limit, local_moment
from sousbot.events import parse_events
from sousbot.worker import CodexWorker
from test_worker import request

UTC = timezone.utc
END = datetime(2026, 12, 30, 4, 0, tzinfo=UTC)
OPENINGS = ["You’ve hit your usage limit", "You've hit your usage limit",
            "You've hit your usage limit for a-model", "Your workspace is out of credits",
            "You hit your spend cap", "Quota exceeded"]


def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@pytest.mark.parametrize("opening", OPENINGS)
@pytest.mark.parametrize("ending", [" Try again at 4:15 AM.", " or try again at 4:15 AM.",
                                    " Try again later.", " or try again later."])
def test_messages(opening, ending):
    message = opening + ending
    limit = read_limit([message], END, utc)
    assert limit.message == message
    assert limit.reset == (None if "later" in ending else END + timedelta(minutes=15))


@pytest.mark.parametrize("month", range(1, 13))
@pytest.mark.parametrize("day,suffix", [(1, "st"), (2, "nd"), (3, "rd"), (11, "th")])
def test_english_dates(month, day, suffix):
    name = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[month - 1]
    limit = read_limit([f"Quota exceeded Try again at {name} {day}{suffix}, 2027 12:05 PM."], END, utc)
    assert limit.reset == datetime(2027, month, day, 12, 5, tzinfo=UTC)


@pytest.mark.parametrize("time,minutes", [("3:59 AM", -1), ("3:55 AM", None),
                                         ("12:05 PM", 485), ("04:15 AM", None),
                                         ("13:15 AM", None), ("Feb 30th, 2027 4:15 AM", None)])
def test_time_validation(time, minutes):
    limit = read_limit([f"Quota exceeded Try again at {time}."], END, utc)
    assert limit.reset == (None if minutes is None else END + timedelta(minutes=minutes))


@pytest.mark.parametrize("hours", [14, -12])
def test_local_calendar_day(hours):
    zone = timezone(timedelta(hours=hours))
    def convert(value):
        return value.replace(tzinfo=zone) if value.tzinfo is None else value.astimezone(zone)
    end = datetime(2026, 12, 30, 12 if hours > 0 else 4, tzinfo=UTC)
    local = end.astimezone(zone)
    assert local.date() != end.date()
    hour = local.hour % 12 or 12
    meridiem = "PM" if local.hour >= 12 else "AM"
    limit = read_limit([f"Quota exceeded Try again at {hour}:15 {meridiem}."], end, convert)
    assert limit.reset == local.replace(minute=15).astimezone(UTC)


def test_midnight():
    end = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)
    assert read_limit(["Quota exceeded Try again at Jan 1st, 2027 12:05 AM."], end, utc).reset == (
        end + timedelta(minutes=6))


class ClockChange(tzinfo):
    """Two possible offsets for either a repeated or a missing local hour."""
    def __init__(self, skipped):
        self.skipped = skipped

    def utcoffset(self, value):
        return timedelta(hours=(value.fold if self.skipped else 1 - value.fold))

    def dst(self, value):
        return timedelta(0)


@pytest.mark.parametrize("skipped", [True, False])
def test_real_conversion_rejects_both_clock_changes(skipped):
    zone = ClockChange(skipped)
    wall = datetime(2026, 12, 30, 4, 15)
    assert wall.replace(tzinfo=zone, fold=0) == wall.replace(tzinfo=zone, fold=1)
    assert local_moment(wall.replace(fold=0), zone) != local_moment(wall.replace(fold=1), zone)
    limit = read_limit(["Quota exceeded Try again at 4:15 AM."], END,
                       lambda value: local_moment(value, zone))
    assert limit.reset is None


@pytest.mark.parametrize("message", ["Quota exceeded Try again at 4:15 AM. trailing",
                                    "Quota exceeded Try again at 4:15 AM.\n",
                                    "Quota exceeded try again at 4:15 AM.", "Quota exceeded"])
def test_unknown_ending_is_limit_without_time(message):
    assert read_limit([message], END, utc).reset is None
    assert read_limit(["worker says " + message], END, utc) is None


@pytest.mark.parametrize("source", ["turn.failed", "error", "agent_message", "command_execution", "file"])
@pytest.mark.parametrize("exit_code", [0, 1])
def test_only_failed_turn_of_failed_run(tmp_path, fake_codex, source, exit_code):
    message = "Quota exceeded Try again later."
    response = {"exit_code": exit_code}
    if source == "turn.failed":
        response["events"] = [{"type": source, "error": {"message": message}}]
    elif source == "error":
        response["events"] = [{"type": source, "message": message}]
    elif source == "agent_message":
        response["raw_output"] = message
    elif source == "command_execution":
        response["events"] = [{"type": "item.completed", "item": {
            "type": "command_execution", "command": "cat note.txt", "aggregated_output": message,
            "exit_code": 1}}]
    else:
        response["write"] = {"note.txt": message}
    fake_codex.set({"builder": [response]})
    worker = CodexWorker(poll_seconds=0)
    result = worker.run(request(tmp_path))
    assert (result.usage_limit is not None) == (source == "turn.failed" and exit_code == 1)


def test_event_sources_are_separate():
    events = parse_events([json.dumps({"type": "error", "message": "generic"}),
                           json.dumps({"type": "turn.failed", "error": {"message": "failed"}})])
    assert events.turn_failures == ["failed"]
    assert events.errors == ["generic"]
