"""Advisor verdicts, saved reviews and charter-checked merges, version 3."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sousbot import github, gitops
from sousbot.state import RunStore, atomic_write_json, iso, now


class AdviseError(Exception):
    """The advisor command cannot be applied."""


CHARTER_COMMENT = "Advisor under the charter: merged; loosens a guard: no"
ADVISOR_FILES = {"docs/advisor.md", "docs/advisor-notes.md", "agents/advisor.md"}
MERGE_MESSAGE = "Merged by the runner on the advisor's verdict"
REVIEW_HEADER = (
    "Advisor review for the owner (no verdict), posted by the planner as a verbatim copy"
)


def eligibility_checks(store: RunStore, task_id: str, state: dict, slug: str,
                       number: int | None) -> list[str]:
    """Fetch the approved list and check the three shared charter restrictions."""
    try:
        gitops.git(store.repo_root, "fetch", "origin", "main")
    except (gitops.GitError, OSError) as exc:
        raise AdviseError(f"git fetch origin main failed: {exc}") from exc
    errors = []
    try:
        path = Path(state.get("tasks_file") or "")
        if not state.get("tasks_file"):
            raise ValueError("tasks_file is missing")
        path = (store.repo_root / path).resolve().relative_to(store.repo_root.resolve())
        approved = json.loads(gitops.git(store.repo_root, "show", f"origin/main:{path.as_posix()}").stdout)
        task = next((t for t in approved["tasks"] if t.get("id") == task_id), {})
        if task.get("level") != "stop" or task.get("loosens_guard") is not False:
            errors.append("approved task must have level stop and loosens_guard false in origin/main")
    except (gitops.GitError, OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"approved task level stop and loosens_guard false cannot be checked: {exc}")
    try:
        handoffs = [json.loads((store.handoffs_dir / f"{stem}.json").read_text(encoding="utf-8"))
                    for stem in state.get("handoffs", [])]
        if any(h["door"] == "one-way" for h in handoffs):
            errors.append("a handoff in this task has a one-way door")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"handoffs cannot be checked: {exc}")
    if number:
        files = github.api_list(f"repos/{slug}/pulls/{number}/files")
        own_files = ADVISOR_FILES.intersection(
            path for f in files for path in (f["filename"], f.get("previous_filename")))
        if own_files:
            errors.append("PR changes advisor files: " + ", ".join(sorted(own_files)))
    return errors


def _saved_file(path: Path, folder: Path) -> bytes:
    """Read once so the recorded digest describes exactly the submitted bytes."""
    try:
        path.resolve().relative_to(folder.resolve())
    except ValueError as exc:
        raise AdviseError("file must be under the required folder") from exc
    raw = path.read_bytes()
    if not raw:
        raise AdviseError("file must not be empty")
    return raw


def post_review(store: RunStore, task_id: str, path: Path) -> dict:
    """Post a saved owner review without recording a verdict."""
    task = store.task_state(task_id) or {}
    pr = task.get("pr")
    if not pr:
        raise AdviseError("task has no PR")
    raw = _saved_file(path, store.path / "advisor")
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise AdviseError("review file must be UTF-8") from exc
    number = int(pr["number"])
    github.comment(github.repo_slug(store.repo_root), number, REVIEW_HEADER + "\n\n" + text)
    record = {"type": "advisor_review_posted", "task": task_id, "pr": number,
              "file": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "at": iso(now())}
    store.append_log(record)
    return record


def planner_view(store: RunStore, task_id: str, path: Path) -> dict:
    """Record the planner's saved view without posting it."""
    raw = _saved_file(path, store.repo_root / ".sousbot/planner/planner-views")
    record = {"type": "planner_view", "task": task_id, "file": path.name,
              "sha256": hashlib.sha256(raw).hexdigest(), "at": iso(now())}
    store.append_log(record)
    return record


def merge_task(store: RunStore, task_id: str) -> None:
    """Build the merge context from saved progress, never a working-tree task list."""
    from sousbot.engine import Engine
    from sousbot.stoplist import SousbotConfig
    from sousbot.tasks import Task, TaskList

    state = store.task_state(task_id) or {}
    task = Task(task_id, "", "", [], [], "stop", "")
    tasks = TaskList(Path(state.get("tasks_file") or "0000-tasks.json"), "", 0, [task])
    engine = Engine(store.repo_root, tasks, task, store, SousbotConfig(),
                    store.repo_root / (state.get("worktree") or f".sousbot/worktrees/{task_id}"), None)
    advisor_merge(engine)


def advisor_merge(engine) -> None:
    """Check all charter conditions before any writes, then merge or recover, version 1."""
    from sousbot import merge
    from sousbot.brakes import stop_file_reason
    from sousbot.state import parse_iso

    state = engine.state()
    errors = []
    slug = github.repo_slug(engine.repo_root)
    number = (state.get("pr") or {}).get("number")
    pr = github.get_pr(slug, int(number)) if number else None
    records = engine.store.read_log()
    verdict = next((v for v in state.get("advisor_verdicts", [])
                    if pr and v.get("head") == pr.head_sha), None)

    def finish() -> None:
        # Read GitHub's merge commit, including when the PUT answer was lost.
        merged = github.gh_api(f"repos/{slug}/pulls/{number}")
        if (not isinstance(merged, dict) or not github.PullRequest.from_api(merged).merged
                or (merged.get("head") or {}).get("sha") != pr.head_sha
                or not merged.get("merge_commit_sha")):
            raise AdviseError("GitHub did not confirm the merged head and merge commit")
        commit = github.gh_api(f"repos/{slug}/commits/{merged['merge_commit_sha']}")
        if MERGE_MESSAGE not in commit.get("commit", {}).get("message", ""):
            print("PR was merged outside the advisor path")
            return
        if not any(r.get("type") == "advisor_merge" and r.get("task") == engine.task_id
                   and r.get("pr") == number and r.get("head") == pr.head_sha
                   and r.get("merge_commit") == merged["merge_commit_sha"] for r in records):
            if not verdict or not verdict.get("tree"):
                raise AdviseError("cannot recover merge without the verdict's tree")
            engine.store.append_log({"type": "advisor_merge", "task": engine.task_id,
                                     "pr": number, "head": pr.head_sha, "tree": verdict["tree"],
                                     "merge_commit": merged["merge_commit_sha"], "at": iso(now())})
        merge._cleanup(engine, slug, github.PullRequest.from_api(merged))

    if pr and pr.merged:
        if not any(r.get("type") == "advisor_merge_attempt" and r.get("task") == engine.task_id
                   and r.get("pr") == number and r.get("head") == pr.head_sha for r in records):
            raise AdviseError("merged PR has no matching advisor_merge_attempt record")
        finish()
        return

    if state.get("status") != "stopped" or not pr or pr.state != "open":
        errors.append("task must be stopped with an open PR")
    errors.extend(eligibility_checks(engine.store, engine.task_id, state, slug, number))
    if not verdict or verdict.get("verdict") != "merge":
        errors.append("current PR head has no merge verdict")
    if pr and any(v.get("head") == pr.head_sha for v in state.get("advisor_voids", [])):
        errors.append("current head's advisor verdict is voided")
    if pr:
        try:
            tree = gitops.tree_sha(engine.repo_root, pr.head_sha) if pr.head_sha else None
        except (gitops.GitError, OSError):
            tree = None
        if not tree or not verdict or tree != verdict.get("tree") or tree != state.get("reviewed_tree"):
            errors.append("PR head tree must equal verdict tree and reviewed_tree")
    comments = []
    if pr:
        try:
            errors.extend(merge.merge_checks(engine, state, pr))
        except (OSError, ValueError, KeyError) as exc:
            errors.append(f"merge checks cannot be read: {exc}")
        ci, reason = github.ci_state(slug, pr.head_sha)
        if ci != "passed":
            errors.append(f"CI on the head has not passed: {reason}")
        try:
            age = (now() - parse_iso(state["pushed_at"])).total_seconds() if state.get("pushed_at") else 0
            review, comments, _, _ = merge.codex_evidence(engine, state, slug, pr, age)
            if review.status != "clean":
                errors.append(f"Codex review is not clean or settled: {review.status}; {review.reason}")
        except (ValueError, TypeError) as exc:
            errors.append(f"Codex review cannot be checked: {exc}")
    if reason := stop_file_reason(engine.repo_root):
        errors.append(reason)
    if state.get("brake"):
        errors.append(f"task has an unresolved brake: {state['brake']}")
    report = engine.store.path / "advisor" / f"{engine.task_id}-{pr.head_sha if pr else ''}.md"
    try:
        with report.open(encoding="utf-8") as saved:
            if saved.readline().startswith("⚠ This agent switched to"):
                errors.append("advisor report says the agent switched to another model")
    except (OSError, UnicodeError):
        errors.append("saved advisor report is missing or unreadable")
    if errors:
        raise AdviseError("\n".join(errors))

    attempt = next((r for r in records if r.get("type") == "advisor_merge_attempt"
                    and r.get("task") == engine.task_id and r.get("pr") == number
                    and r.get("head") == pr.head_sha and r.get("at")), None)
    if attempt is None:
        attempt = {"type": "advisor_merge_attempt", "task": engine.task_id,
                   "pr": number, "head": pr.head_sha, "at": iso(now())}
        engine.store.append_log(attempt)
    # Reuse exact comments since the verdict, including equal seconds on retries.
    if not any(c.get("body") == CHARTER_COMMENT and c.get("created_at")
               and parse_iso(c["created_at"]) >= parse_iso(verdict["at"]) for c in comments):
        github.comment(slug, int(number), CHARTER_COMMENT)
    result = github.gh_api(f"repos/{slug}/pulls/{number}/merge", method="PUT", payload={
        "merge_method": "squash", "sha": pr.head_sha,
        "commit_message": MERGE_MESSAGE})
    if not isinstance(result, dict) or not result.get("merged"):
        raise github.GitHubError(f"merge refused: {result}")
    finish()


def record_verdict(
    store: RunStore, task_id: str, verdict: str, *, head: str, reason: str,
) -> dict:
    """Save one verdict per head; all refusals precede persistent writes."""
    if not reason.strip():
        raise AdviseError("reason must not be empty")
    if verdict not in ("merge", "hold"):
        raise AdviseError("verdict must be merge or hold")
    # Serialize the duplicate check and write, including competing CLI processes.
    with store._lock():
        state = store.read_state()
        task = state["tasks"].get(task_id)
        if not task or task.get("status") != "stopped":
            raise AdviseError("task must be stopped")
        pr = task.get("pr")
        if not pr:
            raise AdviseError("task has no PR")
        pr_number = int(pr["number"])
        verdicts = task.get("advisor_verdicts", [])
        if any(record["head"] == head for record in verdicts):
            raise AdviseError("one verdict per head; a verdict is already recorded for this head")
        slug = github.repo_slug(store.repo_root)
        if github.get_pr(slug, pr_number).head_sha != head:
            raise AdviseError("PR head differs from --head")
        errors = eligibility_checks(store, task_id, task, slug, pr_number)
        if errors:
            raise AdviseError("\n".join(errors))
        try:
            tree = gitops.git(
                store.repo_root, "rev-parse", "--verify", f"{head}^{{tree}}",
            ).stdout.strip()
        except gitops.GitError as exc:
            raise AdviseError("head's git tree cannot be read") from exc
        if not tree:
            raise AdviseError("head's git tree cannot be read")
        record = {"head": head, "tree": tree, "verdict": verdict, "reason": reason, "at": iso(now())}
        task["advisor_verdicts"] = [*verdicts, record]
        task["updated_at"] = record["at"]
        atomic_write_json(store.state_path, state)
        store._append_log({"type": "advisor_verdict", "task": task_id, "pr": pr_number, **record})
    return record


def void_verdict(store: RunStore, task_id: str, *, head: str, reason: str) -> dict:
    """Mark a recorded head unusable, then post the void's explanation once."""
    if not reason.strip():
        raise AdviseError("reason must not be empty")
    with store._lock():
        state = store.read_state()
        task = state["tasks"].get(task_id)
        if not task or not any(r["head"] == head for r in task.get("advisor_verdicts", [])):
            raise AdviseError("head has no recorded verdict")
        pr = task.get("pr")
        if not pr:
            raise AdviseError("task has no PR")
        pr_number = int(pr["number"])
        slug = github.repo_slug(store.repo_root)
        record = {"head": head, "reason": reason, "at": iso(now())}
        task["advisor_voids"] = [*task.get("advisor_voids", []), record]
        task["updated_at"] = record["at"]
        atomic_write_json(store.state_path, state)
        store._append_log({"type": "advisor_void", "task": task_id, "pr": pr_number, **record})
    github.comment(slug, pr_number, f"Advisor verdict on {head} voided: {reason}")
    return record
