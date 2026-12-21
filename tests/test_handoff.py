import copy
import json

import pytest

from sousbot.events import CommandRun, EventSummary
from sousbot.handoff import (
    WORKER_OUTPUT_SCHEMA,
    build_handoff,
    load_schema,
    parse_worker_output,
    render_markdown,
    unbacked_quality_words,
    validate_handoff,
)

OUTPUT = {
    "status": "done",
    "summary": "Added the parser.",
    "files_changed": ["src/app.py"],
    "claims": ["`uv run pytest` printed \"5 passed\"", "All tests pass."],
    "questions": [],
    "follow_ups": ["Add a test for empty input."],
    "findings": [],
    "door": "two-way",
    "blast_radius": "The parser only.",
}

FINDING = {"advisor_decision": 0, "priority": "P1", "title": "Off by one", "body": "Loop skips the last item.",
           "file": "src/app.py", "line": 12}


def test_valid_output_passes() -> None:
    data, errors = parse_worker_output(json.dumps(OUTPUT))
    assert errors == [] and data == OUTPUT


def test_output_in_a_code_fence_passes() -> None:
    data, errors = parse_worker_output("```json\n" + json.dumps(OUTPUT) + "\n```")
    assert errors == [] and data == OUTPUT


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda o: o.pop("summary"), "$.summary: missing"),
        (lambda o: o.update(status="finished"), '$.status: must be one of "done", "blocked", "failed"'),
        (lambda o: o.update(claims="tests pass"), "$.claims: must be array"),
        (lambda o: o.update(extra=1), "$.extra: not allowed"),
        (lambda o: o.update(door="sideways"), '$.door: must be one of "one-way", "two-way"'),
        (lambda o: o.update(findings=[dict(FINDING, priority="P9")]), "$.findings[0].priority: must be one of"),
        (lambda o: o.update(findings=[dict(FINDING, line=True)]), "$.findings[0].line: must be integer"),
    ],
)
def test_invalid_output_names_the_field(change, expected: str) -> None:
    broken = copy.deepcopy(OUTPUT)
    change(broken)
    data, errors = parse_worker_output(json.dumps(broken))
    assert data is None
    assert any(e.startswith(expected) for e in errors), errors


@pytest.mark.parametrize("text", [None, "", "  ", "{not json", "[]"])
def test_unusable_output(text) -> None:
    data, errors = parse_worker_output(text)
    assert data is None and errors


def test_worker_schema_is_strict_for_codex() -> None:
    """Codex structured output needs every property required, no extras, no minimum."""
    def check(schema: dict) -> None:
        assert "minimum" not in schema
        if schema.get("type") == "object":
            assert schema.get("additionalProperties") is False
            assert set(schema["required"]) == set(schema["properties"])
        for child in schema.get("properties", {}).values():
            check(child)
        if "items" in schema:
            check(schema["items"])
    check(load_schema(WORKER_OUTPUT_SCHEMA))


def events() -> EventSummary:
    return EventSummary(
        commands=[CommandRun("uv run pytest", 1, "failed"), CommandRun("echo `x`", 0, "completed")],
        turns=2, input_tokens=100, cached_input_tokens=10, output_tokens=20,
    )


def make_handoff(**overrides) -> dict:
    args = dict(
        task="t1", role="builder", attempt=1, output=OUTPUT, events=events(), worker_exit="ok",
        files_changed=["src/app.py", "tests/test_app.py"], verified_by_runner="no",
        recheck_sandboxed="yes", test_exit_code=1,
    )
    args.update(overrides)
    return build_handoff(**args)


def test_handoff_takes_commands_from_events_and_labels_claims() -> None:
    handoff = make_handoff()
    assert validate_handoff(handoff) == []
    assert handoff["schema_version"] == 1
    assert handoff["commands"][0] == {"command": "uv run pytest", "exit_code": 1, "status": "failed"}
    assert "files changed: src/app.py" in handoff["claims"]
    assert handoff["files_changed"] == ["src/app.py", "tests/test_app.py"]
    assert handoff["verified_by_runner"] == "no"


def test_handoff_schema_rejects_a_bad_value() -> None:
    handoff = make_handoff()
    handoff["verified_by_runner"] = "probably"
    assert validate_handoff(handoff)


@pytest.mark.parametrize("role, fix_round", [("builder", 0), ("reviewer", 1), ("fixer", 2)])
def test_handoff_records_and_renders_fix_round(role: str, fix_round: int) -> None:
    handoff = make_handoff(role=role, fix_round=fix_round)
    assert handoff["fix_round"] == fix_round
    assert validate_handoff(handoff) == []
    assert render_markdown(handoff).splitlines()[0] == (
        f"### Handoff: {role} for t1 (fix round {fix_round})"
    )


def test_older_handoff_without_fix_round_validates_and_renders_as_before() -> None:
    handoff = make_handoff()
    assert "fix_round" not in handoff
    assert validate_handoff(handoff) == []
    assert render_markdown(handoff).splitlines()[0] == "### Handoff: builder for t1 (attempt 1)"


@pytest.mark.parametrize("value", [-1, True, "2", None, 1.5])
def test_handoff_schema_rejects_invalid_fix_round(value) -> None:
    handoff = dict(make_handoff(), fix_round=value)
    assert any(error.startswith("$.fix_round:") for error in validate_handoff(handoff))


def test_markdown_shows_verification_and_claims() -> None:
    text = render_markdown(make_handoff())
    assert "**Verified by runner: no**" in text
    assert "exit code 1, sandboxed: yes" in text
    assert "- Claim: All tests pass." in text
    assert "- exit 1: `uv run pytest`" in text
    assert "- exit 0: `` echo `x` ``" in text
    assert "Door: two-way" in text
    assert "- Add a test for empty input." in text


def test_markdown_for_a_reviewer_lists_findings() -> None:
    output = dict(OUTPUT, findings=[FINDING])
    text = render_markdown(make_handoff(role="reviewer", output=output, verified_by_runner="n/a",
                                        recheck_sandboxed="n/a", test_exit_code=None))
    assert "**Verified by runner: n/a**" in text
    assert "Runner's test run" not in text
    assert "- **P1** Off by one (`src/app.py:12`): Loop skips the last item." in text


def test_markdown_labels_round_files_and_branch_stop_files() -> None:
    text = render_markdown(make_handoff(stop_files_changed=["hooks/guard.py"]))
    assert "**Files changed in this round (from git)**" in text
    assert "**Stop files changed on the branch**" in text


def test_quality_words_without_quotes_are_flagged() -> None:
    assert unbacked_quality_words(["The change was successful.", "A robust fix"]) == ["successful", "robust"]
    assert unbacked_quality_words(['pytest printed "1 successful run"', "`--comprehensive` flag"]) == []
    assert unbacked_quality_words(["unsuccessful attempt"]) == []


def test_negative_line_is_refused_locally() -> None:
    data, errors = parse_worker_output(json.dumps(dict(OUTPUT, findings=[dict(FINDING, line=-1)])))
    assert data is None and errors == ["$.findings[0].line: must be at least 0"]


@pytest.mark.parametrize("number", [0, 1, 999])
def test_advisor_decision_number_is_preserved(number):
    finding = dict(FINDING, advisor_decision=number)
    output, errors = parse_worker_output(json.dumps(dict(OUTPUT, findings=[finding])))
    assert errors == []
    handoff = build_handoff(task="a", role="reviewer", attempt=1, output=output,
                            events=EventSummary(), worker_exit="ok", files_changed=[])
    assert validate_handoff(handoff) == []
    assert handoff["findings"] == [finding]


def test_missing_advisor_decision_fails_schema():
    finding = {k: v for k, v in FINDING.items() if k != "advisor_decision"}
    output, errors = parse_worker_output(json.dumps(dict(OUTPUT, findings=[finding])))
    assert output is None
    assert "$.findings[0].advisor_decision: missing" in errors


@pytest.mark.parametrize("value", [True, 1.5, "1", None])
def test_advisor_decision_requires_integer(value):
    output, errors = parse_worker_output(json.dumps(dict(
        OUTPUT, findings=[dict(FINDING, advisor_decision=value)])))
    assert output is None
    assert "$.findings[0].advisor_decision: must be integer" in errors


def test_handoff_requires_advisor_decision():
    handoff = build_handoff(task="a", role="reviewer", attempt=1,
                            output=dict(OUTPUT, findings=[FINDING]),
                            events=EventSummary(), worker_exit="ok", files_changed=[])
    handoff["findings"] = [{k: v for k, v in FINDING.items() if k != "advisor_decision"}]
    assert "$.findings[0].advisor_decision: missing" in validate_handoff(handoff)
