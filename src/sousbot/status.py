"""Read-only terminal project view, format version 1."""
from __future__ import annotations

import json
import os
import re
import stat
from importlib.metadata import version
from pathlib import Path

from sousbot import github, gitops, taskcmd
from sousbot.questions import read_questions
from sousbot.startcheck import DOCUMENT, read_real_use_boxes, read_records, read_status
from sousbot.state import RunStore, now, parse_iso


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _run_tasks(path: Path) -> dict:
    state = _read(path)
    if not isinstance(state, dict) or not isinstance(state.get("tasks"), dict):
        raise ValueError("damaged run state: expected an object with task objects")
    for task in state["tasks"].values():
        if not isinstance(task, dict):
            raise ValueError("damaged run state: expected task objects")
        for key in ("status", "step", "reason", "brake", "error", "updated_at", "started_at"):
            if key in task and task[key] is not None and not isinstance(task[key], str):
                raise ValueError(f"damaged run state: task {key} must be text")
        if task.get("needs") is not None and not isinstance(task["needs"], dict):
            raise ValueError("damaged run state: task needs must be an object")
        worker = task.get("worker")
        if worker is not None:
            if not isinstance(worker, dict):
                raise ValueError("damaged run state: task worker must be an object")
            for key in ("events", "role", "name"):
                if key in worker and not isinstance(worker[key], str):
                    raise ValueError(f"damaged run state: worker {key} must be text")
    return state["tasks"]


def _age(at: str) -> str:
    try:
        return f"{max(0, (now() - parse_iso(at)).days)} days"
    except (ValueError, TypeError):
        return "unknown"


def _advisor(root: Path, brief: str, task: dict, local: dict, pr: dict,
             unread: list[str]) -> bool:
    if task.get("level") != "stop" or task.get("loosens_guard") is not False:
        return False
    head = pr.get("head", {}).get("sha")
    try:
        for key in ("advisor_verdicts", "advisor_voids"):
            records = local.get(key, [])
            if not isinstance(records, list) or any(not isinstance(v, dict) for v in records):
                raise ValueError(f"{key} must be a list of objects")
            for index, record in enumerate(records):
                if not isinstance(record.get("head"), str):
                    raise ValueError(f"{key}[{index}] head must be text")
                if key == "advisor_verdicts" and record.get("verdict") not in ("merge", "hold"):
                    raise ValueError(f"{key}[{index}] verdict must be merge or hold")
        handoffs = local.get("handoffs", [])
        if not isinstance(handoffs, list) or any(not isinstance(stem, str) for stem in handoffs):
            raise ValueError("handoffs must be a list of names")
        if any(v.get("head") == head and v.get("verdict") == "hold"
               for v in local.get("advisor_verdicts", [])):
            return False
        if any(v.get("head") == head for v in local.get("advisor_voids", [])):
            return False
        for stem in local.get("handoffs", []):
            path = RunStore.for_brief(root, brief).handoffs_dir / f"{stem}.json"
            handoff = _read(path)
            if not isinstance(handoff, dict) or handoff.get("door") not in ("one-way", "two-way"):
                raise ValueError("handoff has no valid door")
            if handoff["door"] == "one-way":
                return False
        return True
    except (OSError, ValueError, TypeError, KeyError) as exc:
        unread.append(f"could not read {brief}/{task['id']} handoffs or advisor records: {exc}")
        return False


def _actor(root: Path, brief: str, task: dict, local: dict, report: dict,
           pr: dict | None, unread: list[str]) -> str:
    status = report.get("status")
    if (local.get("needs") or {}).get("kind") == "owner":
        return "waits for the owner's answer"
    if status == "running":
        return "the runner is still working on it"
    if status == "needs_planner":
        return "the planner must settle this first"
    if status == "stopped":
        reason = report.get("reason") or ""
        if pr and "ready for your review" in reason:
            if "CI: passed" in reason and any(note in reason for note in (
                    "Codex: reviewed the latest commit", "Codex: findings settled")):
                if _advisor(root, brief, task, local, pr, unread):
                    return "waits for the advisor's verdict or your merge"
                return "waits for your merge"
            return "waits for your review"
        return "stopped"
    if status == "failed":
        return "failed"
    if pr and not local:
        if task.get("level") == "stop":
            return "waits for your merge; this computer has no record of its review"
        return "open; this computer has no record of its run here"
    return "open"


def collect(root: Path) -> dict:
    """Collect facts without creating a store, lock, notice or local record."""
    data = dict(format=1, project=None, version=version("sousbot"), brief=None,
                last_moved=None, waiting=[], put_off=[], withdrawn=[], tasks=[],
                real_use=[], start_checks=[], next=None, notes=[], unread=[])
    data["project_copy"] = Path(__file__).resolve().is_relative_to(root.resolve())
    unread, notes = data["unread"], data["notes"]
    try:
        data["project"] = github.repo_slug(root)
    except (github.GitHubError, gitops.GitError) as exc:
        unread.append(f"could not read project repository: {exc}")
    slug = data["project"]
    rounds, foreign, checkpoints, errors = read_questions(root, project=slug or "unknown")
    unread.extend(f"could not read {p.relative_to(root).as_posix()}: {reason}" for p, reason in errors)
    if errors:
        notes.append("Some saved questions could not be read; an open one may be missing here.")
    elif not any(d["state"] == "open" for r in rounds for d in r["decisions"]):
        notes.append("No saved questions are open on this computer.")
    if foreign:
        notes.append(f"{foreign} saved rounds of other projects are not listed.")
    records = read_records(root, slug or "unknown")
    unread.extend(records.errors)
    statuses, runs = {}, {}
    run_folder = root / ".sousbot/runs"
    try:
        with os.scandir(run_folder) as entries:
            paths = sorted(Path(entry.path) / "state.json" for entry in entries
                           if re.fullmatch(r"brief-[0-9]{4}", entry.name))
    except FileNotFoundError:
        paths = []
    except OSError as exc:
        paths = []
        unread.append(f"could not read .sousbot/runs: {exc}")
    for path in paths:
        brief = path.parent.name.removeprefix("brief-")
        if not re.fullmatch(r"[0-9]{4}", brief):
            continue
        try:
            runs[brief] = _run_tasks(path)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, UnicodeError) as exc:
            unread.append(f"could not read .sousbot/runs/brief-{brief}/state.json: {exc}")
    open_prs = []
    listing_read = False
    if slug:
        try:
            for entry in github.main_folder(slug, "docs/briefs") or []:
                match = DOCUMENT.fullmatch(entry["name"])
                if entry["type"] == "file" and match:
                    result = read_status(slug, match[1], entry["path"])
                    statuses[match[1]] = result
                    unread.extend(result.errors)
            listing_read = True
        except (github.GitHubError, ValueError, KeyError, TypeError) as exc:
            unread.append(f"could not read docs/briefs on main: {exc}")
        try:
            open_prs = github.open_main_prs(slug)
        except github.GitHubError as exc:
            unread.append(f"could not read open pull requests on GitHub: {exc}")
        boxes = read_real_use_boxes(root, slug)
        unread.extend(boxes.errors)
        latest = {b["brief"]: b for b in boxes.boxes}
        data["real_use"] = [b for b in [*latest.values(), *boxes.stray] if not b["ticked"]]
    else:
        unread.append("could not read GitHub briefs, pull requests or real-use boxes without project repository")
    candidates = {r["brief"] for r in records.records if "dropped_at" not in r}
    candidates.update(n for n, ts in runs.items() if any(t.get("status") for t in ts.values()))
    candidates.update(statuses)
    candidates = {n for n in candidates if not (n in statuses and statuses[n].closed)}
    current = max(candidates, default=None)
    last = max((n for n, s in statuses.items() if s.closed), default=None)
    selected = current or last
    data["brief"] = current
    if current and (not listing_read or (current in statuses and statuses[current].errors)):
        message = f"could not check whether brief {current} is closed on main"
        notes.append(message)
        unread.append(message)
    if not current:
        notes.append(f"Between briefs; last closed brief: {last or 'not found'}.")
        if last and slug:
            try:
                report = github.main_file(slug, f"docs/reports/{last}.md")
                if report is None:
                    notes.append(f"No report for brief {last} on main.")
                else:
                    match = re.search(r"^## What's next\s*\r?\n(.*?)(?=^## |\Z)", report, re.M | re.S)
                    if match:
                        data["next"] = match[1].strip()
                    else:
                        notes.append(f"Brief {last}'s report has no What's next section.")
            except github.GitHubError as exc:
                unread.append(f"could not read report for brief {last}: {exc}")
    task_defs = []
    if current:
        path = f"docs/briefs/{current}-tasks.json"
        text = None
        main_read = False
        if slug:
            try:
                text = github.main_file(slug, path)
                main_read = True
            except github.GitHubError as exc:
                unread.append(f"could not read {path} on main: {exc}")
        try:
            if not main_read:
                try:
                    (root / path).stat()
                    text = (root / path).read_text(encoding="utf-8")
                    notes.append("Tasks come from a draft on this computer.")
                except FileNotFoundError:
                    pass
            if text is not None:
                tasks = json.loads(text)
                if (not isinstance(tasks, dict) or not isinstance(tasks.get("tasks"), list)
                        or any(not isinstance(t, dict) or not isinstance(t.get("id"), str)
                               or t.get("level") not in ("go", "stop") for t in tasks["tasks"])):
                    raise ValueError("damaged task list")
                task_defs = tasks["tasks"]
        except (OSError, ValueError, UnicodeError) as exc:
            unread.append(f"could not read {path}: {exc}")
        notes.append(f"Brief {current}: {'building' if text is not None else 'being planned'}.")
        known = {t["id"] for t in task_defs}
        task_defs.extend({"id": key, "level": local.get("level", "unknown")}
                         for key, local in runs.get(current, {}).items() if key not in known)
    used_prs, merged_ids = set(), set()
    definitions = [(current, definition) for definition in task_defs]
    definitions.extend((brief, {"id": key, "level": local.get("level", "unknown")})
                       for brief, tasks in runs.items() if brief != current
                       and not (brief in statuses and statuses[brief].closed)
                       for key, local in tasks.items())
    unchecked_briefs = set()
    for brief, definition in definitions:
        task_id = definition["id"]
        older = brief != current
        branch = f"task/{brief}-{task_id}"
        local = runs.get(brief, {}).get(task_id, {})
        try:
            result = taskcmd.report(task_id, local) if local else {"status": "not started"}
        except (OSError, ValueError, TypeError) as exc:
            unread.append(f"could not read task {task_id} run activity: {exc}")
            result = dict(local)
        if older:
            if result.get("status") not in ("stopped", "failed", "needs_planner"):
                continue
            if not listing_read or (brief in statuses and statuses[brief].errors):
                unchecked_briefs.add(brief)
                continue
        matching = [p for p in open_prs if p.get("head", {}).get("ref") == branch
                    and (p.get("head", {}).get("repo") or {}).get("full_name") == slug]
        pr = matching[0] if matching else None
        merged = None
        history_read = False
        if slug:
            try:
                page = 1
                while True:
                    history = github.gh_api(f"repos/{slug}/pulls", fields={
                        "head": f"{slug.split('/')[0]}:{branch}", "state": "all", "base": "main",
                        "per_page": "100", "page": str(page)})
                    if not isinstance(history, list):
                        raise github.GitHubError("expected pull request list")
                    merged = next((p for p in history if p.get("merged_at")
                                   and p.get("base", {}).get("ref") == "main"
                                   and p.get("head", {}).get("ref") == branch
                                   and (p.get("head", {}).get("repo") or {}).get("full_name") == slug), merged)
                    if len(history) < 100:
                        break
                    page += 1
                history_read = True
            except github.GitHubError as exc:
                unread.append(f"could not read task {task_id} pull requests: {exc}")
        if merged and pr:
            used_prs.add(pr["number"])
        if older and (merged or pr):
            continue
        level = local.get("level")
        entry = dict(result, kind="task", task=task_id,
                     level=level if level in ("go", "stop") else definition["level"])
        if local.get("needs"):
            entry["needs"] = local["needs"]
        if merged:
            entry = dict(kind="task", task=task_id, level=entry["level"], status="merged", pr=merged)
            merged_ids.add(task_id)
        elif result.get("status") in ("done", "merged") and (pr or history_read):
            entry["local_status"] = result["status"]
            entry["status"] = "open" if pr else "no PR found"
        elif pr:
            entry["status"] = result.get("status") if local else "open"
        if pr and not merged:
            entry["pr"] = pr
            used_prs.add(pr["number"])
        if older:
            entry["brief"] = brief
        else:
            data["tasks"].append(entry)
        alive_wait = result.get("status") == "running" and result.get("usage_limit")
        if not merged and not alive_wait and (pr or entry["status"] in ("stopped", "failed", "needs_planner")):
            entry["next_actor"] = _actor(root, brief, definition, local, result, pr, unread)
            if older and not history_read:
                entry["next_actor"] += "; could not check on GitHub whether it is merged"
            data["waiting"].append(dict(entry))
    if unchecked_briefs:
        unread.append("could not check whether these briefs are closed; their unfinished tasks "
                      "are not listed: " + ", ".join(sorted(unchecked_briefs)))
    if current and task_defs and len(merged_ids) == len(task_defs):
        notes.append("All tasks merged; the close-out comes next.")
    for pr in open_prs:
        if pr["number"] not in used_prs:
            data["waiting"].append(dict(kind="pull_request", pr=pr, from_fork=(
                (pr.get("head", {}).get("repo") or {}).get("full_name") != slug)))
    if current and task_defs:
        try:
            (root / "STOP").stat()
            data["waiting"].append(dict(kind="stop_file", text=(root / "STOP").read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError) as exc:
            unread.append(f"could not read STOP: {exc}")
    for round_ in rounds:
        for decision in round_["decisions"]:
            if decision["state"] == "answered":
                continue
            item = dict(decision, kind="decision", brief=round_["brief"],
                        reference=f"{round_['id']}#{decision['number']}",
                        round=round_["id"], text=round_["text"], answer_in=round_["answer_in"],
                        age=_age(round_["saved_at"]), show=f"sousbot question show {round_['id']}")
            if decision["state"] == "withdrawn":
                data["withdrawn"].append(item)
            elif decision["state"] == "put_off" and (not selected or decision["to"] > selected):
                data["put_off"].append(item)
            else:
                if decision["state"] == "put_off":
                    item["due"] = f"put off to brief {decision['to']}, which has come"
                task_id = round_.get("task")
                joined = next((e for e in data["waiting"] if e.get("kind") == "task"
                               and e.get("task") == task_id
                               and round_["brief"] == e.get("brief", current)), None)
                if joined is not None:
                    joined.setdefault("decisions", []).append(item)
                else:
                    data["waiting"].append(item)
    older = sum(item["brief"] != selected for item in data["withdrawn"])
    if older:
        notes.append(f"{older} withdrawn decisions from older briefs (listed in --json).")
    for record in records.records:
        for part in [*record["drops"], record]:
            if "anyway" in part:
                data["start_checks"].append(dict(kind="anyway", brief=record["brief"], **part["anyway"]))
            if "dropped_at" in part and not (record["brief"] in statuses and statuses[record["brief"]].closed):
                data["start_checks"].append(dict(kind="drop", brief=record["brief"],
                    at=part["dropped_at"], reason=part["drop_reason"]))
    try:
        folders = []
        try:
            paths = list((root / ".sousbot/planner/checkpoints").iterdir())
        except FileNotFoundError:
            paths = []
        for path in paths:
            if not re.match(r"[0-9]+", path.name):
                continue
            try:
                if stat.S_ISDIR(path.stat().st_mode):
                    folders.append(path.name)
            except FileNotFoundError:
                pass
            except OSError as exc:
                unread.append(f"could not read planner checkpoint {path.name}: {exc}")
        newest = max(folders, key=lambda name: (int(re.match(r"[0-9]+", name)[0]), name), default=None)
        named = {*checkpoints, *(r.get("checkpoint") for r in rounds)}
        if newest and newest not in named and not errors:
            notes.append(f"Checkpoint {newest}: a round is being prepared or was not saved.")
    except OSError as exc:
        unread.append(f"could not read planner checkpoint folder names: {exc}")
    _last_moved(root, selected, rounds, records.records, runs, data)
    if data["last_moved"] is None:
        notes.append(f"When the run last moved: no record on this computer for brief {selected or 'unknown'}.")
    return data


def _last_moved(root, brief, rounds, records, runs, data):
    events = []

    def event(at, source, detail):
        if at is not None:
            try:
                if not isinstance(at, str):
                    raise ValueError("timestamp must be text")
                parsed = parse_iso(at)
                if parsed.utcoffset() is None:
                    raise ValueError("timestamp lacks timezone")
                events.append((parsed, dict(at=at, source=source, brief=brief, detail=detail)))
            except (ValueError, TypeError) as exc:
                data["unread"].append(f"could not read brief {brief} {source} time: {exc}")
    for task_id, local in runs.get(brief, {}).items():
        detail = "; ".join(str(local[k]) for k in ("status", "step", "brake", "reason", "error") if local.get(k))
        event(local.get("updated_at"), "task update", f"{task_id}: {detail}")
    for round_ in rounds:
        if round_["brief"] == brief:
            event(round_["saved_at"], "saved decision", round_["id"])
            for decision in round_["decisions"]:
                event(decision.get("closed_at"), "closed decision", f"{round_['id']}#{decision['number']}: {decision['state']}")
    for record in records:
        if record["brief"] == brief:
            for part in [*record["drops"], record]:
                event(part["passed_at"], "start check", "passed")
                event(part.get("dropped_at"), "start check drop", part.get("drop_reason"))
                if "anyway" in part:
                    event(part["anyway"]["at"], "start check anyway", part["anyway"]["words"])
    if brief:
        path = RunStore.for_brief(root, brief).log_path
        try:
            path.stat()
            for line_number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    if not isinstance(item, dict):
                        raise ValueError("expected a log object")
                    event(item.get("at") if item.get("at") is not None else item.get("end"), "run log", item)
                except ValueError as exc:
                    data["unread"].append(f"could not read run-log.jsonl line {line_number}: {exc}")
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError) as exc:
            data["unread"].append(f"could not read brief {brief} run-log.jsonl: {exc}")
    if events:
        data["last_moved"] = max(reversed(events), key=lambda event: event[0])[1]


def _entry(item: dict) -> str:
    kind = item.get("kind")
    if kind == "decision":
        fields = [f"{item['reference']}: {item['title']}", f"age {item['age']}",
                  f"answer in {item['answer_in']}", item["show"]]
        fields.extend(str(item[k]) for k in ("due", "note", "reason", "replaced_by") if k in item)
        if "to" in item:
            fields.append(f"put off to brief {item['to']}")
        return "; ".join(fields)
    if kind == "stop_file":
        return "STOP file: " + item["text"]
    if kind == "pull_request":
        pr = item["pr"]
        return f"PR #{pr['number']}: {pr.get('title', '')} {pr.get('html_url', '')}" + (" from a fork" if item["from_fork"] else "")
    if kind == "task":
        text = f"{item['task']} [{item['level']}]: {item['status']}"
        if item.get("usage_limit"):
            text += "; " + taskcmd.usage_limit_text(item["usage_limit"])
        if item.get("brief"):
            text = f"brief {item['brief']}; " + text
        for key in ("step", "local_status", "brake", "reason", "error", "next_actor"):
            if item.get(key):
                text += f"; {key}: {item[key]}"
        if item.get("pr"):
            pr = item["pr"]
            if isinstance(pr, dict):
                text += f"; PR #{pr.get('number')}: {pr.get('title', '')} {pr.get('html_url', '')}"
            else:
                text += f"; PR #{pr}"
        if item.get("needs"):
            needs = item["needs"]
            text += "\n" + str(needs.get("detail", ""))
            for key, value in needs.items():
                if key != "detail":
                    text += f"\n{key}: " + (value if isinstance(value, str)
                                            else json.dumps(value, ensure_ascii=False))
        for decision in item.get("decisions", []):
            text += "\n  " + _entry(decision)
        return text
    return json.dumps(item, ensure_ascii=False)


def render(data: dict) -> str:
    copy = " (this project's own copy, not the one installed for you)" if data.get("project_copy") else ""
    lines = [f"Project: {data['project'] or 'unknown'}", f"sousbot {data['version']}{copy}",
             f"Brief: {data['brief'] or 'between briefs'}", *data["notes"]]
    if data["last_moved"]:
        moved = data["last_moved"]
        detail = moved["detail"]
        if moved["source"] == "run log":
            detail = "; ".join(str(detail[key]) for key in ("type", "role", "task", "reason")
                               if detail.get(key) is not None)
        lines.append(f"When the run last moved: {moved['at']}; brief {moved['brief']}; {moved['source']}: {detail}")
    lines.append("Waiting for you")
    lines.extend(_entry(item) for item in data["waiting"])
    if not data["waiting"]:
        text = ("Found nothing in the saved questions, tasks and pull requests it could read. "
                "A question asked only in a chat does not show here.")
        if data["real_use"]:
            text += " Open real-use boxes are listed below."
        lines.append(text)
    lines.append("Tasks")
    waiting_ids = {item.get("task") for item in data["waiting"] if item.get("kind") == "task"
                   and "brief" not in item}
    lines.extend(_entry(item) for item in data["tasks"] if item["task"] not in waiting_ids)
    lines.extend("Put off: " + _entry(item) for item in data["put_off"])
    # The selected brief is current, or the last closed brief between briefs.
    selected = data["brief"] or (data["last_moved"] or {}).get("brief")
    if not selected:
        match = next((re.search(r"last closed brief: ([0-9]{4})", n) for n in data["notes"]
                      if "last closed brief:" in n), None)
        selected = match[1] if match else None
    lines.extend("Withdrawn: " + _entry(item) for item in data["withdrawn"] if item["brief"] == selected)
    lines.extend(f"Open real-use box: brief {item['brief'] or 'not named'}; {item['comment']}" for item in data["real_use"])
    lines.extend("Start check: " + _entry(item) for item in data["start_checks"])
    if data["next"] is not None:
        lines.extend(["What's next", data["next"]])
    lines.extend("Unread: " + item for item in data["unread"])
    return "\n".join(lines)
