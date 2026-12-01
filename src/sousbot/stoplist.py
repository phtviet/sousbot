"""Read the `## sousbot` section of AGENTS.md and match stop-files globs.

The section looks like this:

    ## sousbot

    map-issue: 1

    stop-files:
    - `hooks/**`
    - `docs/briefs/**`

    stop-commands:
    - `gh release create`

Globs are matched against paths relative to the repo root, with `/` as the
separator and ignoring case (Windows file names are case-insensitive). `*` and `?` stay inside one folder; `**` crosses folders.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

SECTION_HEADING = "## sousbot"


@dataclass
class SousbotConfig:
    present: bool = False
    stop_files: list[str] = field(default_factory=list)
    stop_commands: list[str] = field(default_factory=list)
    map_issue: int | None = None


def read_config(repo_root: Path) -> SousbotConfig:
    """Read the sousbot section from AGENTS.md at the repo root."""
    agents = repo_root / "AGENTS.md"
    if not agents.is_file():
        return SousbotConfig()
    return parse_config(agents.read_text(encoding="utf-8"))


def parse_config(text: str) -> SousbotConfig:
    config = SousbotConfig()
    in_section = False
    current: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## ") or line == "##":
            in_section = line == SECTION_HEADING
            config.present = config.present or in_section
            current = None
            continue
        if not in_section or not line:
            continue
        if line.startswith("# "):
            in_section = False
            continue
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if sep and key == "stop-files":
            current = config.stop_files
        elif sep and key == "stop-commands":
            current = config.stop_commands
        elif sep and key == "map-issue":
            current = None
            number = value.strip().lstrip("#")
            config.map_issue = int(number) if number.isdigit() else None
        elif line.startswith("- ") and current is not None:
            item = _unquote(line[2:].strip())
            if item:
                current.append(item)
        else:
            current = None
    return config


def _unquote(item: str) -> str:
    if len(item) >= 2 and item[0] == item[-1] and item[0] in "`'\"":
        return item[1:-1].strip()
    return item


def normalize_path(path: str) -> str:
    """Repo-relative path with `/`, and `.` and `..` segments resolved."""
    path = path.replace("\\", "/")
    if not path:
        return path
    return posixpath.normpath(path).lstrip("/")


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    pattern = pattern.replace("\\", "/")
    while pattern.startswith("./"):
        pattern = pattern[2:]
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    # Case-insensitive: on Windows `agents.md` is the same file as `AGENTS.md`.
    return re.compile("".join(out) + r"\Z", re.IGNORECASE)


def matching_globs(path: str, globs: list[str]) -> list[str]:
    """Return the globs that match the path."""
    path = normalize_path(path)
    return [g for g in globs if glob_to_regex(g).match(path)]


def stop_file_matches(paths: list[str], globs: list[str]) -> dict[str, list[str]]:
    """Map each path that matches a stop-files glob to the globs it matches."""
    result: dict[str, list[str]] = {}
    for path in paths:
        found = matching_globs(path, globs)
        if found:
            result[normalize_path(path)] = found
    return result
