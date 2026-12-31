"""Codex usage limit messages and local reset times, version 1."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Callable, Iterable

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
OPENINGS = ("You've hit your usage limit", "Your workspace is out of credits",
            "You hit your spend cap", "Quota exceeded")
ENDING = re.compile(r"(?: Try again at | or try again at )(.+)\.\Z")
TIME = re.compile(r"(?:(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
                  r"([1-9]|[12][0-9]|3[01])(st|nd|rd|th), ([0-9]{4}) )?"
                  r"([1-9]|1[0-2]):([0-5][0-9]) (AM|PM)")


@dataclass(frozen=True)
class UsageLimit:
    message: str
    reset: datetime | None = None


def local_moment(value: datetime, zone: tzinfo | None = None) -> datetime:
    """Convert local wall time to UTC; aware input asks for the local calendar."""
    if value.tzinfo is not None:
        return value.astimezone(zone)
    local = value.replace(tzinfo=zone) if zone is not None else value.astimezone()
    return local.astimezone(timezone.utc)


def read_limit(messages: Iterable[str], ended: datetime,
               convert: Callable[[datetime], datetime] = local_moment) -> UsageLimit | None:
    """Read only messages taken from top-level failed turns of a failed run."""
    for message in messages:
        if not message.replace("’", "'").startswith(OPENINGS):
            continue
        unknown = UsageLimit(message)
        ending = ENDING.search(message)
        if ending is None:
            return unknown
        match = TIME.fullmatch(ending[1])
        if match is None:
            return unknown
        month, day, suffix, year, hour, minute, meridiem = match.groups()
        try:
            local_day = convert(ended)
            if month:
                day_number = int(day)
                expected = "th" if 10 <= day_number % 100 <= 20 else {
                    1: "st", 2: "nd", 3: "rd"}.get(day_number % 10, "th")
                if suffix != expected:
                    return unknown
                local_day = datetime(int(year), MONTHS.index(month) + 1, day_number)
            wall = datetime(local_day.year, local_day.month, local_day.day,
                            int(hour) % 12 + (12 if meridiem == "PM" else 0), int(minute))
            first = convert(wall.replace(fold=0)).astimezone(timezone.utc)
            second = convert(wall.replace(fold=1)).astimezone(timezone.utc)
            if first != second or first < ended - timedelta(minutes=2):
                return unknown
            return UsageLimit(message, first)
        except (ValueError, OverflowError, OSError):
            return unknown
    return None
