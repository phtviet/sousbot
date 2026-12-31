"""Read Codex `exec --json` events (R13, R19).

The commands a worker actually ran, with their exit codes, come from these
events and never from the worker's own report. Unknown events and lines that
are not JSON are skipped, so a newer Codex that adds events does not break
the runner.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass
class CommandRun:
    command: str
    exit_code: int | None
    status: str


@dataclass
class EventSummary:
    commands: list[CommandRun] = field(default_factory=list)
    running: list[str] = field(default_factory=list)
    turns: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    last_message: str | None = None
    errors: list[str] = field(default_factory=list)
    turn_failures: list[str] = field(default_factory=list)
    event_count: int = 0
    last_event_type: str | None = None
    thread_id: str | None = None


def _command_text(item: dict) -> str:
    command = item.get("command", "")
    if isinstance(command, list):
        return " ".join(str(part) for part in command)
    return str(command)


def _item_type(item: dict) -> str:
    return str(item.get("type") or item.get("item_type") or "")


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def parse_events(lines: Iterable[str]) -> EventSummary:
    summary = EventSummary()
    started: dict[str, str] = {}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        kind = str(event.get("type", ""))
        summary.event_count += 1
        summary.last_event_type = kind or None

        if kind == "thread.started":
            summary.thread_id = event.get("thread_id")
        elif kind == "turn.started":
            summary.turns += 1
        elif kind == "turn.completed":
            usage = event.get("usage") or {}
            if isinstance(usage, dict):
                summary.input_tokens += _int(usage.get("input_tokens"))
                summary.cached_input_tokens += _int(usage.get("cached_input_tokens"))
                summary.output_tokens += _int(usage.get("output_tokens"))
        elif kind == "turn.failed":
            error = event.get("error") or {}
            message = error.get("message") if isinstance(error, dict) else str(error)
            summary.turn_failures.append(str(message or "turn failed"))
        elif kind == "error":
            summary.errors.append(str(event.get("message") or "error"))
        elif kind in ("item.started", "item.updated", "item.completed"):
            item = event.get("item")
            if not isinstance(item, dict):
                continue
            item_type = _item_type(item)
            item_id = str(item.get("id", ""))
            if item_type == "command_execution":
                if kind == "item.completed":
                    started.pop(item_id, None)
                    exit_code = item.get("exit_code")
                    summary.commands.append(
                        CommandRun(
                            command=_command_text(item),
                            exit_code=exit_code if isinstance(exit_code, int) else None,
                            status=str(item.get("status", "completed")),
                        )
                    )
                else:
                    started[item_id] = _command_text(item)
            elif item_type == "agent_message" and kind == "item.completed":
                text = item.get("text")
                if isinstance(text, str):
                    summary.last_message = text
    summary.running = list(started.values())
    return summary


def parse_events_file(path: Path) -> EventSummary:
    if not path.exists():
        return EventSummary()
    with open(path, encoding="utf-8", errors="replace") as handle:
        return parse_events(handle)
