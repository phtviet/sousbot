"""Judge worker progress from events and command lifetimes (R14)."""

import json
from datetime import datetime
from pathlib import Path


class LikelyStall(Exception):
    def __init__(self, detail: dict):
        self.detail = detail
        super().__init__(detail["detail"])


class StallWatch:
    def __init__(self, path: Path, started: datetime):
        self.path = path
        self.last_activity = started
        self.last_event = None
        self.offset = 0
        self.commands: dict[str, tuple[str, datetime]] = {}

    def check(self, moment: datetime) -> dict | None:
        if self.path.exists():
            with self.path.open("rb") as handle:
                handle.seek(self.offset)
                while raw := handle.readline():
                    if not raw.endswith(b"\n"):
                        break  # the worker is still writing this event
                    self.offset = handle.tell()
                    try:
                        event = json.loads(raw)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not isinstance(event, dict):
                        continue
                    self.last_event = event.get("type")
                    self.last_activity = moment
                    item = event.get("item") or {}
                    if not isinstance(item, dict) or item.get("type") != "command_execution":
                        continue
                    key = str(item.get("id", ""))
                    if event.get("type") == "item.completed":
                        self.commands.pop(key, None)
                    elif event.get("type") in ("item.started", "item.updated"):
                        self.commands.setdefault(key, (str(item.get("command", "")), moment))
        command = None
        elapsed = (moment - self.last_activity).total_seconds()
        if self.commands:
            command, started = min(self.commands.values(), key=lambda entry: entry[1])
            elapsed = (moment - started).total_seconds()
            stalled = elapsed > 1800
        else:
            stalled = elapsed >= 600
        if not stalled:
            return None
        return {"elapsed_s": round(elapsed, 1), "last_event": self.last_event, "command": command,
                "detail": f"likely stall: {elapsed:.0f}s elapsed; last event: {self.last_event or 'none'}"
                          + (f"; command: {command}" if command else "")}
