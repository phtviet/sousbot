import json
from pathlib import Path

from sousbot.events import parse_events, parse_events_file

EVENTS = [
    {"type": "thread.started", "thread_id": "th_1"},
    {"type": "turn.started"},
    {"type": "item.completed", "item": {"id": "i0", "type": "reasoning", "text": "thinking"}},
    {"type": "item.started", "item": {"id": "i1", "type": "command_execution",
                                      "command": "bash -lc 'uv run pytest'", "status": "in_progress"}},
    {"type": "item.completed", "item": {"id": "i1", "type": "command_execution",
                                        "command": "bash -lc 'uv run pytest'", "exit_code": 1,
                                        "aggregated_output": "1 failed", "status": "failed"}},
    {"type": "item.started", "item": {"id": "i2", "type": "command_execution",
                                      "command": ["git", "status"], "status": "in_progress"}},
    {"type": "item.completed", "item": {"id": "i2", "type": "command_execution",
                                        "command": ["git", "status"], "exit_code": 0, "status": "completed"}},
    {"type": "item.completed", "item": {"id": "i3", "type": "agent_message", "text": "first"}},
    {"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 50}},
    {"type": "turn.started"},
    {"type": "item.started", "item": {"id": "i4", "type": "command_execution",
                                      "command": "sleep 999", "status": "in_progress"}},
    {"type": "item.completed", "item": {"id": "i5", "type": "agent_message", "text": "{\"final\": true}"}},
    {"type": "turn.completed", "usage": {"input_tokens": 200, "cached_input_tokens": 0, "output_tokens": 20}},
    {"type": "some.future.event", "data": 1},
]


def lines(events: list) -> list[str]:
    return [json.dumps(e) for e in events]


def test_commands_come_from_events() -> None:
    summary = parse_events(lines(EVENTS))
    assert [(c.command, c.exit_code) for c in summary.commands] == [
        ("bash -lc 'uv run pytest'", 1),
        ("git status", 0),
    ]
    assert summary.running == ["sleep 999"]


def test_turns_tokens_and_last_message() -> None:
    summary = parse_events(lines(EVENTS))
    assert summary.turns == 2
    assert (summary.input_tokens, summary.cached_input_tokens, summary.output_tokens) == (1200, 400, 70)
    assert summary.last_message == '{"final": true}'
    assert summary.thread_id == "th_1"
    assert summary.event_count == len(EVENTS)
    assert summary.last_event_type == "some.future.event"


def test_errors_and_junk_lines() -> None:
    summary = parse_events([
        "not json at all",
        "",
        "[1, 2]",
        json.dumps({"type": "error", "message": "stream disconnected"}),
        json.dumps({"type": "turn.failed", "error": {"message": "usage limit reached"}}),
        json.dumps({"type": "item.completed", "item": "not an object"}),
    ])
    assert summary.errors == ["stream disconnected"]
    assert summary.turn_failures == ["usage limit reached"]
    assert summary.event_count == 3


def test_old_item_type_field_is_accepted() -> None:
    summary = parse_events(lines([
        {"type": "item.completed", "item": {"id": "a", "item_type": "command_execution",
                                            "command": "ls", "exit_code": 0, "status": "completed"}},
    ]))
    assert summary.commands[0].command == "ls"


def test_parse_events_file(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    assert parse_events_file(path).event_count == 0
    path.write_text("\n".join(lines(EVENTS)) + "\n" + '{"type": "turn.sta', encoding="utf-8")
    assert parse_events_file(path).turns == 2
