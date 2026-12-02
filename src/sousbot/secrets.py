"""Secret patterns, checked against the added lines of a diff (R12, later R20).

A match stops the task for a person. The secret itself is never printed: a
hit names the file, the line and the kind of secret.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[0-9A-Za-z]{20,}")),
    (
        "secret assigned in code",
        re.compile(
            r"""(?i)\b(?:api[_-]?key|secret|access[_-]?token|auth[_-]?token|passw(?:or)?d)\b"""
            r"""["']?\s*[:=]\s*["'](?=[^"'\s]*\d)(?=[^"'\s]*[A-Za-z])[A-Za-z0-9/+_\-.]{20,}["']"""
        ),
    ),
]


@dataclass(frozen=True)
class SecretHit:
    file: str
    line: int
    rule: str

    def describe(self) -> str:
        return f"{self.file}:{self.line} ({self.rule})"


def scan_line(text: str) -> str | None:
    """The name of the first rule that matches, or None."""
    for name, pattern in RULES:
        if pattern.search(text):
            return name
    return None


def scan_diff(diff: str) -> list[SecretHit]:
    """Check the added lines of a unified diff.

    Lines are split on newlines only, and hunk line counts tell content from
    headers, so an added line that starts with `++ ` is still content.
    """
    hits: list[SecretHit] = []
    current = ""
    line_no = 0
    old_left = new_left = 0
    for raw in diff.split("\n"):
        if old_left > 0 or new_left > 0:
            if raw.startswith("+"):
                rule = scan_line(raw[1:])
                if rule:
                    hits.append(SecretHit(current, line_no, rule))
                line_no += 1
                new_left -= 1
            elif raw.startswith("-"):
                old_left -= 1
            elif raw.startswith("\\"):
                pass  # "\ No newline at end of file"
            else:
                old_left -= 1
                new_left -= 1
                line_no += 1
            continue
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            current = path[2:] if path.startswith("b/") else path
        elif raw.startswith("@@"):
            match = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", raw)
            if match:
                old_left = int(match.group(1)) if match.group(1) is not None else 1
                line_no = int(match.group(2))
                new_left = int(match.group(3)) if match.group(3) is not None else 1
    return hits
