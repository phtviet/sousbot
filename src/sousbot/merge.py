"""Wait for CI and Codex, then squash-merge only eligible go tasks (R16)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from time import sleep

from sousbot import github, gitops, worktree
from sousbot.codex_review import BOT, ReviewState, codex_comment_record, review_state
from sousbot.state import iso, now, parse_iso

POLL_SECONDS = 15
CI_TIMEOUT_SECONDS = 30 * 60
DECISION_TAG = "<!-- sousbot-codex-decision:{id} -->"
DECISION_WORDS = {"accept": "Accepted", "defer": "Deferred"}


def settle_codex_findings(slug: str, number: int, settled: list[dict],
                          threads: list[github.ReviewThread]) -> set[int]:
    """Reply on each accepted or deferred finding's thread and resolve it.

    `settled` is the task's `codex_accepted` list from the planner's decisions.
    A reply already on the thread (found by its hidden tag) is not posted again,
    so a resumed run does not repeat it. Returns the ids of review comments
    that no longer count as open: those in resolved threads, and those accepted
    or deferred.
    """
    by_comment = {cid: thread for thread in threads for cid in thread.comment_ids}
    closed = {int(item["comment_id"]) for item in settled}
    for item in settled:
        thread = by_comment.get(int(item["comment_id"]))
        if thread is None:
            continue  # the comment is gone; it stays settled
        tag = DECISION_TAG.format(id=item["comment_id"])
        if not any(tag in body for body in thread.bodies):
            word = DECISION_WORDS.get(item.get("decision"), "Settled")
            github.reply_to_review_comment(
                slug, number, thread.comment_ids[0],
                f"{word} by the sousbot planner: {item.get('reason', '')}\n\n{tag}\n")
            thread.bodies.append(tag)
        if not thread.resolved:
            github.resolve_review_thread(thread.id)
            thread.resolved = True
    for thread in threads:
        if thread.resolved:
            closed.update(thread.comment_ids)
    return closed


def remove_worktree(engine) -> list[str]:
    """Remove the task worktree, including files Codex's sandbox user created.

    Returns what could not be removed, one "path: reason" each.
    """
    if engine.worktree.exists() or engine.worktree.is_symlink():
        return worktree.remove_worktree(engine.repo_root, engine.worktree)
    return []


def _cleanup(engine, slug, pr) -> None:
    # Restrict remote deletion to this task's own branch.
    branch = engine.state().get("branch") or engine.tasks.branch(engine.task_id)
    if pr.head != branch or not branch.startswith("task/"):
        raise github.GitHubError("refusing to delete a branch other than the task branch")
    github.delete_branch(slug, branch)
    left = remove_worktree(engine)
    reason = "merged" if not left else "merged; worktree not fully removed: " + "; ".join(left)
    engine.update(status="done", step="merged", reason=reason,
                  merged_head_sha=pr.head_sha, cleanup_left=left)


def merge_checks(engine, state: dict, pr) -> Iterator[str]:
    """Read shared tree, review, push and recheck gates without posting, version 1."""
    try:
        head_tree = (gitops.tree_sha(engine.worktree, pr.head_sha)
                     if state.get("reviewed_tree") and pr.head_sha else None)
    except (gitops.GitError, OSError):
        head_tree = None
    if not state.get("reviewed_tree") or head_tree != state["reviewed_tree"]:
        yield "PR files differ from the reviewed tree; do not merge as is; an owner fix round re-reviews it"
    if not engine.review_settled(state):
        yield "latest review is not settled; do not merge as is; an owner fix round re-reviews it"
    if not pr.head_sha or pr.head_sha != state.get("pushed_sha"):
        yield "PR head differs from the runner's latest push; ready for your review"
    if not state.get("pushed_at"):
        yield "latest push time is unknown; ready for your review"
    if (state.get("last_recheck") or {}).get("verified") != "yes":
        yield "last recheck is not verified yes; ready for your review"


def codex_request(engine, state: dict, pr) -> dict | None:
    """Find a request for this head, including a log write interrupted before state."""
    request = state.get("codex_request")
    if request and request.get("head") == pr.head_sha and request.get("pr") == pr.number:
        return request
    return next((record for record in engine.store.read_log()
                 if record.get("type") == "codex_request" and record.get("task") == engine.task_id
                 and record.get("pr") == pr.number and record.get("head") == pr.head_sha), None)


def find_request_comment(comments: list[dict]) -> dict | None:
    """Find the latest non-Codex request after the last handoff, version 2."""
    from sousbot.engine import HANDOFF_MARKER_RE

    def order(item):
        return parse_iso(item["created_at"]), int(item["id"])

    handoffs = [item for item in comments if HANDOFF_MARKER_RE.search(item.get("body") or "")]
    handoff = max(handoffs, key=order) if handoffs else None
    requests = [item for item in comments
                if (item.get("user") or {}).get("login") != BOT
                and re.match(r"\s*@codex review(?![\w])", item.get("body") or "", re.IGNORECASE)
                and (handoff is None or order(item) > order(handoff))]
    return max(requests, key=order) if requests else None


def latest_codex_request(engine, state: dict, pr, comments: list[dict]) -> dict | None:
    """Combine recorded and visible requests without writing, version 1."""
    request = codex_request(engine, state, pr)
    found = find_request_comment(comments)
    if found and (not request or (parse_iso(found["created_at"]), int(found["id"])) >
                  (parse_iso(request["at"]), int(request.get("comment_id", 0)))):
        return {"type": "codex_request", "task": engine.task_id, "pr": pr.number,
                "head": pr.head_sha, "comment_id": int(found["id"]), "source": "found",
                "at": found["created_at"]}
    return request


def record_codex_request(engine, pr, comment: dict, source: str) -> dict:
    """Keep the request's GitHub identity and time in the log and state, version 1."""
    request = {"type": "codex_request", "task": engine.task_id, "pr": pr.number,
               "head": pr.head_sha, "comment_id": int(comment["id"]), "source": source,
               "at": comment["created_at"]}
    engine.store.append_log(request)
    engine.update(codex_request=request, codex_started_sha=None)
    return request


def codex_evidence(engine, state: dict, slug: str, pr, age: float, *, mutate=False):
    """Read current Codex status; only the existing loop settles remote threads."""
    number = pr.number
    comments = github.api_list(f"repos/{slug}/issues/{number}/comments")
    reactions = github.api_list(f"repos/{slug}/issues/{number}/reactions")
    inline = github.api_list(f"repos/{slug}/pulls/{number}/comments")
    logged = {record.get("comment_id") for record in engine.store.read_log()
              if record.get("type") == "codex_comment" and record.get("task") == engine.task_id}
    for item in inline if mutate else []:
        if (item.get("user") or {}).get("login") != BOT or item.get("id") in logged:
            continue
        engine.store.append_log({"type": "codex_comment", "task": engine.task_id, "pr": number,
                                 **codex_comment_record(item), "at": iso(now())})
        logged.add(item.get("id"))
    threads = github.review_threads(slug, number)
    closed = (settle_codex_findings(slug, number, state.get("codex_accepted") or [], threads)
              if mutate else {int(i["comment_id"]) for i in state.get("codex_accepted") or []}
              | {cid for thread in threads if thread.resolved for cid in thread.comment_ids})
    request = latest_codex_request(engine, state, pr, comments)
    if request:
        age = (now() - parse_iso(request["at"])).total_seconds()
    review = review_state(comments, reactions, inline, pr.head_sha,
                          age,
                          pushed_at=state.get("pushed_at"),
                          eyes_seen=state.get("codex_started_sha") == pr.head_sha,
                          closed_ids=closed,
                          requested_at=request["at"] if request else None)
    return review, comments, inline, closed


def step_merge(engine, state: dict) -> None:
    source = next((h for stem in state.get("handoffs", [])
                   if (h := engine.load_handoff(stem))["door"] == "one-way"), None)
    stop_level = state.get("level", engine.task.level) == "stop" or source is not None
    ci_note = codex_note = "not checked"

    def stop(reason: str, *, review_stop: bool = False) -> None:
        if stop_level or review_stop:
            if source is not None:
                label = source["role"]
                if "fix_round" in source:
                    label += f", fix round {source['fix_round']}"
                reason = f"one-way door (set by the {label}); the owner merges; {reason}"
            if "ready for your review" not in reason:
                reason += "; ready for your review"
            reason += f"; {state['pr']['url']}; CI: {ci_note}; Codex: {codex_note}"
        engine.stop(reason)

    slug = github.repo_slug(engine.repo_root)
    number = int(state["pr"]["number"])
    pr = github.get_pr(slug, number)
    if pr.merged:
        _cleanup(engine, slug, pr)
        return
    if pr.state != "open":
        engine.stop("PR was closed without merging")
        return
    reason = next(merge_checks(engine, state, pr), None)
    if reason:
        if reason.startswith(("PR files differ", "latest review is not settled")):
            engine.stop(reason)
        else:
            stop(reason)
        return
    age = (now() - parse_iso(state["pushed_at"])).total_seconds()
    review, comments, inline, closed = codex_evidence(engine, state, slug, pr, age, mutate=True)
    request = latest_codex_request(engine, state, pr, comments)
    if request and state.get("codex_request") != request:
        if request.get("source") == "found" and request not in engine.store.read_log():
            engine.store.append_log(request)
        engine.update(codex_request=request, codex_started_sha=None)
        state = engine.state()
    if not request and review.status in ("absent", "failed", "timeout"):
        comment = github.post_comment(slug, number, "@codex review")
        request = record_codex_request(engine, pr, comment, "posted")
        review = ReviewState("waiting")
    if review.started:
        engine.update(codex_started_sha=pr.head_sha)
    if review.status == "clean":
        settled = any(item.get("original_commit_id") == pr.head_sha and item.get("id") in closed
                      and (item.get("user") or {}).get("login") == BOT for item in inline)
        codex_note = "findings settled" if settled else "reviewed the latest commit"
    elif review.status == "absent":
        codex_note = "no Codex review started"
    elif review.status in ("failed", "timeout"):
        codex_note = review.reason
    elif review.status == "findings":
        codex_note = "open P0 or P1 findings"
    else:
        codex_note = "review in progress" if review.started else "no Codex review started"
    if review.status in ("failed", "timeout"):
        # Keep the review's stop reason, but include CI's current result.
        try:
            ci, reason = github.ci_state(slug, pr.head_sha)
            ci_note = reason.removeprefix("CI ") if ci == "failed" else ci
        except (github.GitHubError, OSError) as exc:
            ci_note = f"not checked ({exc})"
        stop(review.reason, review_stop=True)
        return
    ci, reason = github.ci_state(slug, pr.head_sha)
    if ci == "passed":
        ci_note = "passed"
    if ci == "failed":
        ci_note = reason.removeprefix("CI ")
        stop(f"{reason}; ready for your review")
        return
    if ci == "pending" and age >= CI_TIMEOUT_SECONDS:
        ci_note = "pending 30 minutes after the push"
        stop("CI still pending 30 minutes after the latest push; ready for your review")
        return
    if review.status == "findings":
        engine.needs_planner("triage", "Codex has open P0 or P1 findings (unresolved, not accepted)",
                             review.findings)
        return
    if ci == "pending":
        sleep(POLL_SECONDS)
        return
    if review.status == "clean":
        if stop_level:
            stop("ready for your review")
            return
        # GitHub atomically checks this SHA, rejecting a concurrent push.
        result = github.gh_api(f"repos/{slug}/pulls/{number}/merge", method="PUT", payload={
            "merge_method": "squash", "sha": pr.head_sha,
            "commit_message": "Codex reviewed the latest commit"})
        if not isinstance(result, dict) or not result.get("merged"):
            raise github.GitHubError(f"merge refused: {result}")
        merged = github.get_pr(slug, number)
        if not merged.merged:
            raise github.GitHubError("GitHub did not confirm the merged PR")
        _cleanup(engine, slug, merged)
        return
    sleep(POLL_SECONDS)
