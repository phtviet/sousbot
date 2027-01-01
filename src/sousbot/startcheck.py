"""Brief start checks and shared read-only project readers, version 1.

Reader results include errors rather than hiding unavailable evidence. Boxes are
returned in issue order; the final box for a brief is authoritative.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from sousbot import github
from sousbot.state import RunStore, atomic_write_json, iso, now, parse_iso

BRIEF = re.compile(r"[0-9]{4}")
DOCUMENT = re.compile(r"([0-9]{4})-.*\.md")


@dataclass
class BriefStatus:
    brief: str
    line: str | None = None
    closed: bool = False
    errors: list[str] = field(default_factory=list)


def read_status(slug: str, brief: str, path: str | None = None) -> BriefStatus:
    """Read a brief's first Status line on main, including missing evidence."""
    result = BriefStatus(brief)
    try:
        if path is None:
            entries = github.main_folder(slug, "docs/briefs") or []
            matches = [e["path"] for e in entries if e.get("type") == "file"
                       and DOCUMENT.fullmatch(e.get("name", ""))
                       and e["name"].startswith(brief + "-")]
            if len(matches) != 1:
                raise ValueError(f"expected one brief document for {brief}, found {len(matches)}")
            path = matches[0]
        text = github.main_file(slug, path)
        if text is None:
            raise ValueError(f"{path} is missing on main")
        line = text.splitlines()[0] if text.splitlines() else ""
        if not line.startswith("Status:"):
            raise ValueError(f"{path} has no first-line Status line")
        result.line = line
        result.closed = line.startswith(("Status: Done", "Status: Stopped", "Status: Abandoned"))
    except (github.GitHubError, ValueError, KeyError, TypeError) as exc:
        result.errors.append(f"could not read brief {brief} Status on main: {exc}")
    return result


@dataclass
class RealUseBoxes:
    boxes: list[dict] = field(default_factory=list)
    stray: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def read_real_use_boxes(repo_root: Path, slug: str | None = None) -> RealUseBoxes:
    """Return every trusted box and stray comment, plus unavailable inputs."""
    result = RealUseBoxes()
    try:
        text = (repo_root / "AGENTS.md").read_text(encoding="utf-8")
        match = re.search(r"^map-issue:\s*([0-9]+)\s*$", text, re.MULTILINE)
        if not match:
            raise ValueError("AGENTS.md has no map-issue line")
        slug = slug or github.repo_slug(repo_root)
        comments = github.api_list(f"repos/{slug}/issues/{match[1]}/comments")
        for comment in comments:
            brief = None
            for line in (comment.get("body") or "").splitlines():
                named = re.match(r"^Brief ([0-9]{4})\b", line)
                if named and brief is None:
                    brief = named[1]
                box = re.match(r"^- \[([ x])\] in real use\?", line, re.IGNORECASE)
                if not box:
                    continue
                item = {"brief": brief, "ticked": box[1].lower() == "x",
                        "comment": comment.get("html_url") or comment.get("id"),
                        "author_association": comment.get("author_association"),
                        "body": comment.get("body", "")}
                if brief and comment.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR"):
                    result.boxes.append(item)
                else:
                    result.stray.append(dict(item, brief=None))
    except (OSError, UnicodeError, ValueError, TypeError, github.GitHubError) as exc:
        result.errors.append(f"could not read map-issue real-use boxes: {exc}")
    return result


def _timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return parse_iso(value).utcoffset() is not None
    except ValueError:
        return False


def _valid_pass(data: object, brief: str, *, history: bool = False) -> bool:
    if not isinstance(data, dict):
        return False
    if (type(data.get("format")) is not int or data["format"] != 1
            or data.get("brief") != brief or not BRIEF.fullmatch(brief)
            or not isinstance(data.get("project"), str)
            or not _timestamp(data.get("passed_at"))
            or not isinstance(data.get("notes"), list)
            or not all(isinstance(n, str) for n in data["notes"])
            or not isinstance(data.get("drops"), list)):
        return False
    if "dropped_at" in data or "drop_reason" in data:
        if (not _timestamp(data.get("dropped_at")) or not isinstance(data.get("drop_reason"), str)
                or not data["drop_reason"].strip()):
            return False
    if history and "dropped_at" not in data:
        return False
    if "anyway" in data:
        a = data["anyway"]
        if (not isinstance(a, dict) or not isinstance(a.get("words"), str) or not a["words"].strip()
                or not _timestamp(a.get("at"))
                or a.get("recorded_from") not in ("an agent's session", "a terminal")):
            return False
    return all(_valid_pass(d, brief, history=True) and d["project"] == data["project"]
               for d in data["drops"])


def _read_record(path: Path, slug: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("project") != slug:
        raise ValueError("record belongs to another project")
    if not _valid_pass(data, path.stem):
        raise ValueError("damaged start-check record")
    return data


@dataclass
class StartCheckRecords:
    records: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def read_records(repo_root: Path, slug: str | None = None) -> StartCheckRecords:
    """Return this project's full records, including drops and anyway evidence."""
    result = StartCheckRecords()
    try:
        slug = slug or github.repo_slug(repo_root)
        try:
            with os.scandir(repo_root / ".sousbot/start-checks") as entries:
                paths = sorted(Path(entry.path) for entry in entries
                               if Path(entry.name).match("*.json"))
        except FileNotFoundError:
            return result
        for path in paths:
            try:
                result.records.append(_read_record(path, slug))
            except (OSError, ValueError, UnicodeError, RecursionError) as exc:
                result.errors.append(f"could not read .sousbot/start-checks/{path.name}: {exc}")
    except (OSError, github.GitHubError) as exc:
        result.errors.append(f"could not read .sousbot/start-checks records: {exc}")
    return result


def gate(repo_root: Path, brief: str) -> str | None:
    """Local evidence only: an explicit invalid check always beats run state."""
    reason = f"brief {brief} has no passed start check; run sousbot start-check {brief}"
    if not BRIEF.fullmatch(brief):
        return reason
    path = repo_root / ".sousbot/start-checks" / f"{brief}.json"
    try:
        if path.exists():
            data = _read_record(path, github.repo_slug(repo_root))
            return reason if "dropped_at" in data else None
        state_path = RunStore.for_brief(repo_root, brief).state_path
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(state, dict) and isinstance(state.get("tasks"), dict):
                if any(isinstance(t, dict) and t.get("status") for t in state["tasks"].values()):
                    return None
    except (OSError, ValueError, UnicodeError, github.GitHubError, RecursionError):
        pass
    return reason


def check(repo_root: Path, brief: str, *, anyway: str | None = None,
          drop: str | None = None) -> tuple[int, list[str]]:
    """Check all independent reasons and save only a pass or an explicit drop."""
    if not BRIEF.fullmatch(brief):
        return 1, ["brief must be four digits"]
    if anyway is not None and drop is not None:
        return 1, ["--anyway and --drop cannot be used together"]
    for name, value in (("anyway", anyway), ("drop", drop)):
        if value is not None and not value.strip():
            return 1, [f"--{name} needs nonblank words"]
    folder = repo_root / ".sousbot/start-checks"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with RunStore.for_brief(repo_root, brief)._lock(lock_path=folder / "check.lock"):
            return _check_locked(repo_root, brief, anyway, drop)
    except (OSError, ValueError, github.GitHubError, TimeoutError) as exc:
        return 1, [f"could not read or save start check for {brief}: {exc}"]


def _check_locked(repo_root: Path, brief: str, anyway: str | None,
                  drop: str | None) -> tuple[int, list[str]]:
    slug = github.repo_slug(repo_root)
    path = repo_root / ".sousbot/start-checks" / f"{brief}.json"
    previous = None
    if path.exists():
        try:
            previous = _read_record(path, slug)
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            return 1, [f"could not read .sousbot/start-checks/{brief}.json: {exc}; move it before retrying"]
    if drop is not None:
        if previous is None or "dropped_at" in previous:
            return 1, [f"brief {brief} has no pass to drop"]
        previous.update(dropped_at=iso(now()), drop_reason=drop)
        atomic_write_json(path, previous)
        return 0, [f"brief {brief} pass dropped; if its document is on main, change its Status line there too"]
    if gate(repo_root, brief) is None:
        when = f" at {previous['passed_at']}" if previous else ""
        return 0, [f"brief {brief} was already started on this computer{when}"]

    reasons: list[str] = []
    notes: list[str] = []
    statuses: dict[str, BriefStatus] = {}
    listing_read = False
    try:
        entries = github.main_folder(slug, "docs/briefs") or []
        listing_read = True
        for entry in entries:
            match = DOCUMENT.fullmatch(entry.get("name", ""))
            if entry.get("type") != "file" or not match:
                continue
            number = match[1]
            if number in statuses:
                reasons.append(f"could not read unique brief {number}: multiple brief documents")
            status = read_status(slug, number, entry["path"])
            statuses[number] = status
            reasons.extend(status.errors)
    except (github.GitHubError, ValueError, TypeError, KeyError) as exc:
        reasons.append(f"could not read docs/briefs on main: {exc}")
    earlier = sorted(n for n in statuses if n < brief)
    last = earlier[-1] if earlier else None
    own = statuses.get(brief)
    if any(n > brief for n in statuses):
        highest = max(statuses)
        reasons.append(f"brief {highest} is already on main; use next free number {int(highest) + 1:04d}")
    if own and own.closed:
        reasons.append(f"brief {brief} is already closed on main")
    if last and not statuses[last].closed:
        reasons.append(f"close-out: brief {last} is not closed on main")
    try:
        sha = github.main_commit(slug)
        state, detail = github.ci_state(slug, sha)
        if state != "passed":
            if listing_read and not (statuses.keys() - {brief}) and detail == "no CI checks reported":
                notes.append("first brief: no CI checks reported on main")
            else:
                reasons.append(f"CI on main: {detail or state}")
    except (github.GitHubError, ValueError, TypeError) as exc:
        reasons.append(f"could not read main commit or CI: {exc}")
    records = read_records(repo_root, slug)
    reasons.extend(records.errors)
    active = {n for n, s in statuses.items() if n not in (brief, last) and not s.closed}
    for saved in records.records:
        n = saved["brief"]
        if n != brief and "dropped_at" not in saved and not (n in statuses and statuses[n].closed):
            active.add(n)
    for n in sorted(active):
        reasons.append(f"another brief: {n} is not closed on main")

    needed = []
    for n in earlier:
        line = statuses[n].line or ""
        deferred = re.search(r"checked by brief ([0-9]{4})'s run", line)
        if n == last or (deferred and deferred[1] < brief):
            if line.startswith(("Status: Stopped", "Status: Abandoned")):
                notes.append(f"brief {n}: {line.split('|')[0].strip()}; real use does not hold this start")
            elif "Real use: confirmed" in line:
                continue
            elif deferred and deferred[1] == brief:
                notes.append(f"brief {n}'s real-use check is brief {brief}'s run")
            else:
                needed.append(n)
    # Read all comments for status consumers and stray-box notes. A missing map
    # configuration matters to the check only when confirmation needs a box.
    boxes = read_real_use_boxes(repo_root, slug)
    if needed or any("map-issue line" not in error for error in boxes.errors):
        reasons.extend(boxes.errors)
    notes.extend(f"stray real-use box in comment {b['comment']} (no trusted brief)" for b in boxes.stray)
    latest = {b["brief"]: b for b in boxes.boxes}
    real_use = []
    for n in needed:
        if not latest.get(n, {}).get("ticked"):
            detail = "box is unticked" if n in latest else "no box was found"
            real_use.append(f"real use: brief {n} is not confirmed; {detail}")
    if anyway is None:
        reasons.extend(real_use)
    if reasons:
        return 1, reasons + notes
    data = {"format": 1, "project": slug, "brief": brief, "passed_at": iso(now()),
            "notes": notes, "drops": []}
    if previous:
        dropped = dict(previous)
        dropped.pop("drops")
        dropped["drops"] = []
        data["drops"] = previous["drops"] + [dropped]
    if anyway is not None:
        if real_use:
            data["anyway"] = {"words": anyway, "at": iso(now()),
                              "recorded_from": "an agent's session" if "CLAUDE_CODE_CHILD_SESSION" in os.environ
                              else "a terminal"}
            notes.extend(real_use)
        else:
            notes.append("--anyway was not needed and was not recorded")
    atomic_write_json(path, data)
    return 0, [f"brief {brief} passed start check", *notes,
               *([json.dumps(data["anyway"], ensure_ascii=False)] if "anyway" in data else [])]
