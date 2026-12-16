"""Handoffs: what a worker reports, checked and completed by the runner (R13).

A worker returns JSON matching `schemas/worker-output.v1.json` (passed to
`codex exec --output-schema`). The runner adds what it knows for itself, such
as the commands actually run (from Codex's events) and whether its own test
run passed, giving a handoff matching `schemas/handoff.v1.json`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from sousbot.events import EventSummary

HANDOFF_SCHEMA_VERSION = 1
SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
WORKER_OUTPUT_SCHEMA = SCHEMA_DIR / "worker-output.v1.json"
HANDOFF_SCHEMA = SCHEMA_DIR / "handoff.v1.json"

# Words a worker may not use without quoted evidence (R13).
QUALITY_WORDS = (
    "successful",
    "successfully",
    "comprehensive",
    "comprehensively",
    "robust",
    "seamless",
    "seamlessly",
    "flawless",
    "perfect",
    "perfectly",
    "production-ready",
)

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def load_schema(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _is_type(value: object, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    expected = _TYPES.get(name)
    return expected is not None and isinstance(value, expected)


def validate(value: object, schema: dict, where: str = "$") -> list[str]:
    """Check a value against the subset of JSON Schema that sousbot's schemas use."""
    errors: list[str] = []
    types = schema.get("type")
    if types is not None:
        names = types if isinstance(types, list) else [types]
        if not any(_is_type(value, name) for name in names):
            return [f"{where}: must be {' or '.join(names)}"]
    if "enum" in schema and value not in schema["enum"]:
        allowed = ", ".join(json.dumps(v) for v in schema["enum"])
        errors.append(f"{where}: must be one of {allowed}")
    if "minimum" in schema and _is_type(value, "number") and value < schema["minimum"]:
        errors.append(f"{where}: must be at least {schema['minimum']}")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}.{key}: missing")
        for key, item in value.items():
            if key in properties:
                errors.extend(validate(item, properties[key], f"{where}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}.{key}: not allowed")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors.extend(validate(item, schema["items"], f"{where}[{index}]"))
    return errors


def parse_worker_output(text: str | None) -> tuple[dict | None, list[str]]:
    """Parse and validate a worker's final message. Returns (output, errors)."""
    if text is None or not text.strip():
        return None, ["$: the worker gave no final message"]
    stripped = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", stripped, flags=re.S)
    if fenced:
        stripped = fenced.group(1)
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return None, [f"$: not valid JSON ({exc.msg} at line {exc.lineno})"]
    errors = validate(data, load_schema(WORKER_OUTPUT_SCHEMA))
    if not errors:
        # Codex's schema cannot say "minimum", so the runner checks it here.
        errors = [
            f"$.findings[{i}].line: must be at least 0"
            for i, finding in enumerate(data["findings"])
            if finding["line"] < 0
        ]
    return (data if not errors else None), errors


def unbacked_quality_words(texts: list[str]) -> list[str]:
    """Quality words used outside quotes or code spans."""
    found: list[str] = []
    for text in texts:
        bare = re.sub(r"`[^`]*`|\"[^\"]*\"|“[^”]*”", " ", text)
        for word in QUALITY_WORDS:
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", bare, flags=re.I):
                if word not in found:
                    found.append(word)
    return found


def build_handoff(
    *,
    task: str,
    role: str,
    attempt: int,
    output: dict,
    events: EventSummary,
    worker_exit: str,
    files_changed: list[str],
    verified_by_runner: str = "n/a",
    recheck_sandboxed: str = "n/a",
    test_exit_code: int | None = None,
    stop_files_changed: list[str] | None = None,
    secrets_found: list[str] | None = None,
    fix_round: int | None = None,
) -> dict:
    """Combine a valid worker output with what the runner saw for itself."""
    claims = list(output.get("claims", []))
    claimed_files = output.get("files_changed", [])
    if claimed_files:
        claims.append("files changed: " + ", ".join(claimed_files))
    handoff = {
        "schema_version": HANDOFF_SCHEMA_VERSION,
        "task": task,
        "role": role,
        "attempt": attempt,
        "status": output["status"],
        "summary": output["summary"],
        "files_changed": files_changed,
        "claims": claims,
        "commands": [
            {"command": c.command, "exit_code": c.exit_code, "status": c.status}
            for c in events.commands
        ],
        "worker_exit": worker_exit,
        "usage": {
            "turns": events.turns,
            "input_tokens": events.input_tokens,
            "cached_input_tokens": events.cached_input_tokens,
            "output_tokens": events.output_tokens,
        },
        "verified_by_runner": verified_by_runner,
        "recheck_sandboxed": recheck_sandboxed,
        "test_exit_code": test_exit_code,
        "stop_files_changed": stop_files_changed or [],
        "secrets_found": secrets_found or [],
        "unbacked_quality_words": unbacked_quality_words([output["summary"], *claims]),
        "questions": list(output.get("questions", [])),
        "follow_ups": list(output.get("follow_ups", [])),
        "findings": list(output.get("findings", [])),
        "door": output["door"],
        "blast_radius": output["blast_radius"],
    }
    if fix_round is not None:
        handoff["fix_round"] = fix_round
    return handoff


def validate_handoff(handoff: dict) -> list[str]:
    return validate(handoff, load_schema(HANDOFF_SCHEMA))


def _code(text: str) -> str:
    """A markdown code span that survives backticks inside the text."""
    text = text.replace("\r", " ").replace("\n", " ")
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _bullets(items: list[str], prefix: str = "") -> list[str]:
    return [f"- {prefix}{item}" for item in items] if items else ["- None."]


def render_markdown(handoff: dict) -> str:
    """Render a handoff for a PR comment."""
    verified = handoff["verified_by_runner"]
    round_label = (
        f"fix round {handoff['fix_round']}"
        if "fix_round" in handoff
        else f"attempt {handoff['attempt']}"
    )
    lines = [
        f"### Handoff: {handoff['role']} for {handoff['task']} ({round_label})",
        "",
        f"**Verified by runner: {verified}**",
    ]
    if verified != "n/a":
        sandboxed = handoff["recheck_sandboxed"]
        lines.append(
            f"Runner's test run: exit code {handoff['test_exit_code']}, sandboxed: {sandboxed}."
        )
    lines += [
        f"Worker status (claim): {handoff['status']}. Worker exit: {handoff['worker_exit']}.",
        "",
        "**Summary (worker's claim)**",
        "",
        handoff["summary"] or "(empty)",
        "",
        "**Worker's claims**",
        "",
        *_bullets(handoff["claims"], "Claim: "),
        "",
        "**Commands actually run** (from Codex's events, not the worker's report)",
        "",
    ]
    if handoff["commands"]:
        for command in handoff["commands"]:
            code = command["exit_code"]
            lines.append(f"- exit {code if code is not None else '?'}: {_code(command['command'])}")
    else:
        lines.append("- None.")
    lines += ["", "**Files changed in this round (from git)**", ""]
    lines += _bullets([_code(f) for f in handoff["files_changed"]])
    if handoff["stop_files_changed"]:
        lines += ["", "**Stop files changed on the branch**", ""]
        lines += _bullets([_code(f) for f in handoff["stop_files_changed"]])
    if handoff["secrets_found"]:
        lines += ["", "**Possible secrets in the diff**", ""]
        lines += _bullets(handoff["secrets_found"])
    if handoff["unbacked_quality_words"]:
        lines += [
            "",
            "Quality words without quoted evidence: "
            + ", ".join(handoff["unbacked_quality_words"])
            + ".",
        ]
    if handoff["findings"]:
        lines += ["", "**Findings**", ""]
        for f in handoff["findings"]:
            place = f"{f['file']}:{f['line']}" if f["file"] else "general"
            lines.append(f"- **{f['priority']}** {f['title']} ({_code(place)}): {f['body']}")
    lines += ["", "**Questions**", "", *_bullets(handoff["questions"])]
    lines += ["", "**Suggested follow-ups**", "", *_bullets(handoff["follow_ups"])]
    lines += [
        "",
        f"Door: {handoff['door']}",
        f"Blast radius: {handoff['blast_radius']}",
        "",
        f"<sub>handoff schema v{handoff['schema_version']}, turns {handoff['usage']['turns']}, "
        f"tokens in {handoff['usage']['input_tokens']} / out {handoff['usage']['output_tokens']}</sub>",
    ]
    return "\n".join(lines) + "\n"
