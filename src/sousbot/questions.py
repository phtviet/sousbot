"""Local saved questions and their decision states, format version 1.

``read_questions(root)`` returns (rounds, foreign_round_count, checkpoint_names,
unreadable_files). Unreadable entries are (Path, reason) pairs. The reader never
writes, and callers may supply a warning callback for foreign or damaged files.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

from sousbot import github, state

FORMAT = 1
ROUND = r"[0-9]{4}-[0-9]{2,}"
REFERENCE = rf"{ROUND}#-?[0-9]+"


class QuestionError(ValueError):
    """A question command was refused without changing its records."""


def _keys(data: object, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(data, dict):
        raise QuestionError("expected a JSON object")
    missing = required - data.keys()
    extra = data.keys() - required - optional
    if missing or extra:
        raise QuestionError(f"missing keys: {', '.join(sorted(missing))}; "
                            f"extra keys: {', '.join(sorted(extra))}")


def _string(data: dict, key: str) -> str:
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise QuestionError(f"{key} must be a non-empty string")
    return value


def _form(value: str, pattern: str, name: str) -> None:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise QuestionError(f"invalid {name}: {value!r}")


def _checkpoint(value: str) -> None:
    # Checkpoints have a leading number, as used by the planner's folders.
    _form(value, r"[0-9]+(?:-[^/\\\x00-\x1f:]+)?", "checkpoint")


def _input(data: object, *, saved: bool = False) -> None:
    required = {"brief", "title", "decisions", "answer_in", "still_open"}
    required |= {"format", "id", "project", "text", "saved_at"} if saved else {"text_file"}
    _keys(data, required, {"checkpoint", "task"})
    for key in required - {"decisions", "still_open", "format"}:
        _string(data, key)
    _form(data["brief"], r"[0-9]{4}", "brief")
    for key in ("checkpoint", "task"):
        if key in data:
            _string(data, key)
    if "checkpoint" in data:
        _checkpoint(data["checkpoint"])
    if not isinstance(data["still_open"], list):
        raise QuestionError("still_open must be a list")
    for reference in data["still_open"]:
        _form(reference, REFERENCE, "still_open reference")
    decisions = data["decisions"]
    if not isinstance(decisions, list) or not decisions:
        raise QuestionError("decisions must be a non-empty list")
    numbers = set()
    for decision in decisions:
        _keys(decision, {"number", "title", "options_first"} | ({"state"} if saved else set()),
              {"closed_at", "closed_by", "to", "reason", "replaced_by", "note"} if saved else set())
        if type(decision["number"]) is not int or decision["number"] in numbers:
            raise QuestionError("decision number must be an int and unique")
        numbers.add(decision["number"])
        _string(decision, "title")
        if type(decision["options_first"]) is not bool:
            raise QuestionError("options_first must be a bool")
        if saved:
            status = decision["state"]
            if status not in ("open", "answered", "put_off", "withdrawn"):
                raise QuestionError("invalid decision state")
            fields = set(decision) - {"number", "title", "options_first", "state"}
            needed = set() if status == "open" else {"closed_at", "closed_by"}
            needed |= {"to"} if status == "put_off" else set()
            needed |= {"reason", "replaced_by"} if status == "withdrawn" else set()
            if not needed <= fields or fields - needed - ({"note"} if needed else set()):
                raise QuestionError("invalid decision closure fields")
            for key in fields:
                _string(decision, key)
            if needed and decision["closed_by"] != "planner":
                raise QuestionError("closed_by must be planner")
            if "to" in fields:
                _form(decision["to"], r"[0-9]{4}", "to brief")
            if "replaced_by" in fields and decision["replaced_by"] != "none":
                _form(decision["replaced_by"], REFERENCE, "replaced_by reference")
    if saved:
        if type(data["format"]) is not int or data["format"] != FORMAT:
            raise QuestionError("invalid format")
        _form(data["id"], ROUND, "round id")
        if not data["id"].startswith(data["brief"] + "-"):
            raise QuestionError("id differs from brief")
        _text(data["text"], decisions)


def _text(text: str, decisions: list[dict]) -> None:
    if not text:
        raise QuestionError("empty text")
    if any(line.startswith("## Planner verdict") for line in text.splitlines()):
        raise QuestionError("text contains a ## Planner verdict line")
    for decision in decisions:
        if decision["title"] not in text:
            raise QuestionError(f"decision title is absent from text: {decision['title']}")


def _json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise QuestionError(f"{path}: invalid UTF-8") from exc
    except (OSError, ValueError) as exc:
        raise QuestionError(f"{path}: {exc}") from exc


def _none(data: object) -> None:
    _keys(data, {"format", "project", "checkpoints"})
    if type(data["format"]) is not int or data["format"] != FORMAT:
        raise QuestionError("invalid format")
    _string(data, "project")
    if not isinstance(data["checkpoints"], list):
        raise QuestionError("checkpoints must be a list")
    for item in data["checkpoints"]:
        _keys(item, {"checkpoint", "reason", "at"})
        for key in item:
            _string(item, key)
        _checkpoint(item["checkpoint"])


def _round_paths(folder: Path) -> list[Path]:
    try:
        with os.scandir(folder) as entries:
            return sorted(Path(entry.path) for entry in entries
                          if Path(entry.name).match("*.json"))
    except FileNotFoundError:
        return []


def read_questions(root: Path, *, project: str | None = None,
                   warn: Callable[[str], None] | None = None
                   ) -> tuple[list[dict], int, list[str], list[tuple[Path, str]]]:
    """Read project rounds, foreign count, no-question names and damaged files."""
    project = project if project is not None else github.repo_slug(root)
    rounds, checkpoints, errors = [], [], []
    others = 0
    folder = root / ".sousbot/questions"
    try:
        paths = _round_paths(folder)
    except OSError as exc:
        errors.append((folder, str(exc)))
        if warn:
            warn(f"{folder}: {exc}; ignored")
        return rounds, others, checkpoints, errors
    for path in paths:
        try:
            data = _json(path)
            if not isinstance(data, dict):
                raise QuestionError("expected a JSON object")
            _string(data, "project")
            if data["project"] != project:
                if path.name != "no-question.json":
                    others += 1
                if warn:
                    warn(f"{path}: another project ({data['project']}); ignored")
                continue
            if path.name == "no-question.json":
                _none(data)
                checkpoints.extend(item["checkpoint"] for item in data["checkpoints"])
            else:
                _input(data, saved=True)
                if path.stem != data["id"]:
                    raise QuestionError("filename differs from id")
                rounds.append(data)
        except (QuestionError, KeyError, TypeError, ValueError) as exc:
            errors.append((path, str(exc)))
            if warn:
                warn(f"{path}: {exc}; ignored")
    return rounds, others, checkpoints, errors


class QuestionStore:
    def __init__(self, root: Path, warn: Callable[[str], None]) -> None:
        self.root = root
        self.path = root / ".sousbot/questions"
        self.warn = warn

    def _lock(self):
        self.path.mkdir(parents=True, exist_ok=True)
        return state.RunStore(self.root, "questions")._lock(lock_path=self.path / "questions.lock")

    def _read(self, *, require_listing: bool = False):
        project = github.repo_slug(self.root)
        rounds, _, _, errors = read_questions(self.root, project=project, warn=self.warn)
        if require_listing:
            for path, reason in errors:
                if path == self.path:
                    raise QuestionError(f"{path}: {reason}; cannot check earlier open decisions")
        return project, rounds

    def save(self, path: Path) -> tuple[str, str]:
        # Refuse before even creating a lock when listing is already denied.
        try:
            _round_paths(self.path)
        except OSError as exc:
            raise QuestionError(f"{self.path}: {exc}; cannot check earlier open decisions") from exc
        with self._lock():
            project, rounds = self._read(require_listing=True)
            data = _json(path)
            _input(data)
            try:
                # Universal newline decoding would also change lone CR characters.
                with open(data["text_file"], encoding="utf-8", newline="") as handle:
                    text = handle.read().replace("\r\n", "\n")
            except UnicodeDecodeError as exc:
                raise QuestionError("text_file: invalid UTF-8") from exc
            _text(text, data["decisions"])
            opened = {f"{r['id']}#{d['number']}": d["title"]
                      for r in rounds for d in r["decisions"] if d["state"] == "open"}
            invalid = set(data["still_open"]) - opened.keys()
            if invalid:
                raise QuestionError("still_open reference does not exist or is not open: "
                                    + ", ".join(sorted(invalid)))
            missing = opened.keys() - set(data["still_open"])
            if missing:
                raise QuestionError("open decisions missing from still_open:\n" + "\n".join(
                    f"{ref}: {opened[ref]}" for ref in sorted(missing)))
            number = 1
            while (self.path / f"{data['brief']}-{number:02}.json").exists():
                number += 1
            round_id = f"{data['brief']}-{number:02}"
            target = self.path / f"{round_id}.json"
            saved = {k: v for k, v in data.items() if k != "text_file"}
            saved.update(format=FORMAT, id=round_id, project=project, text=text,
                         saved_at=state.iso(state.now()))
            saved["decisions"] = [dict(d, state="open") for d in data["decisions"]]
            try:
                state.atomic_write_json(target, saved)
                read_back = _json(target)
                if read_back != saved:
                    raise QuestionError("saved round differs on read-back")
            except Exception:
                target.unlink(missing_ok=True)
                raise
            return round_id, read_back["text"]

    def show(self, round_id: str) -> str:
        _, rounds = self._read()
        _form(round_id, ROUND, "round id")
        for item in rounds:
            if item["id"] == round_id:
                return item["text"]
        raise QuestionError(f"unknown round id: {round_id}")

    def close(self, reference: str, status: str, *, to: str | None = None,
              reason: str | None = None, replaced_by: str | None = None,
              note: str | None = None) -> None:
        with self._lock():
            _, rounds = self._read()
            _form(reference, REFERENCE, "reference")
            supplied = {k: v for k, v in dict(to=to, reason=reason, replaced_by=replaced_by).items()
                        if v is not None}
            required = {"answered": set(), "put-off": {"to"},
                        "withdrawn": {"reason", "replaced_by"}}[status]
            if supplied.keys() != required:
                raise QuestionError(f"{status} requires only options: {', '.join(sorted(required)) or 'none'}")
            for key in supplied:
                _string(supplied, key)
            if to is not None:
                _form(to, r"[0-9]{4}", "to brief")
            if replaced_by is not None and replaced_by != "none":
                _form(replaced_by, REFERENCE, "replaced_by reference")
            if note is not None and not note.strip():
                raise QuestionError("note must be non-empty")
            round_id, number = reference.split("#")
            for item in rounds:
                if item["id"] != round_id:
                    continue
                for decision in item["decisions"]:
                    if decision["number"] != int(number):
                        continue
                    if decision["state"] not in ("open", "put_off"):
                        raise QuestionError(f"decision is final: {reference}")
                    updated = {k: decision[k] for k in ("number", "title", "options_first")}
                    updated.update(supplied, state=status.replace("-", "_"), closed_by="planner",
                                   closed_at=state.iso(state.now()))
                    if note is not None:
                        updated["note"] = note
                    decision.clear()
                    decision.update(updated)
                    state.atomic_write_json(self.path / f"{round_id}.json", item)
                    return
            raise QuestionError(f"unknown decision reference: {reference}")

    def none(self, checkpoint: str, reason: str) -> None:
        with self._lock():
            project, _ = self._read()
            _checkpoint(checkpoint)
            if not reason.strip():
                raise QuestionError("reason must be non-empty")
            path = self.path / "no-question.json"
            data = _json(path) if path.exists() else dict(format=FORMAT, project=project, checkpoints=[])
            _none(data)
            if data["project"] != project:
                raise QuestionError(f"{path}: another project; refused")
            data["checkpoints"] = [item for item in data["checkpoints"]
                                   if item["checkpoint"] != checkpoint]
            data["checkpoints"].append(dict(checkpoint=checkpoint, reason=reason, at=state.iso(state.now())))
            state.atomic_write_json(path, data)
