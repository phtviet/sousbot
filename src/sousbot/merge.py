"""Wait for CI and Codex, then squash-merge only eligible go tasks (R16)."""

from __future__ import annotations

from time import sleep

from sousbot import github, gitops, worktree
from sousbot.codex_review import review_state
from sousbot.state import now, parse_iso

POLL_SECONDS = 15
CI_TIMEOUT_SECONDS = 30 * 60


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
    engine.update(status="done", reason=reason, merged_head_sha=pr.head_sha, cleanup_left=left)


def step_merge(engine, state: dict) -> None:
    if state.get("level", engine.task.level) == "stop":
        engine.stop(f"PR open, ready for your review: {state['pr']['url']}")
        return
    slug = github.repo_slug(engine.repo_root)
    number = int(state["pr"]["number"])
    pr = github.get_pr(slug, number)
    if pr.merged:
        _cleanup(engine, slug, pr)
        return
    if pr.state != "open":
        engine.stop("PR was closed without merging")
        return
    if not pr.head_sha or pr.head_sha != state.get("pushed_sha"):
        engine.stop("PR head differs from the runner's latest push; ready for your review")
        return
    if not state.get("pushed_at"):
        engine.stop("latest push time is unknown; ready for your review")
        return
    if (state.get("last_recheck") or {}).get("verified") != "yes":
        engine.stop("last recheck is not verified yes; ready for your review")
        return
    age = (now() - parse_iso(state["pushed_at"])).total_seconds()
    comments = github.api_list(f"repos/{slug}/issues/{number}/comments")
    reactions = github.api_list(f"repos/{slug}/issues/{number}/reactions")
    inline = github.api_list(f"repos/{slug}/pulls/{number}/comments")
    review = review_state(comments, reactions, inline, pr.head_sha,
                          age,
                          pushed_at=state["pushed_at"],
                          eyes_seen=state.get("codex_started_sha") == pr.head_sha)
    if review.started:
        engine.update(codex_started_sha=pr.head_sha)
    if review.status in ("failed", "timeout"):
        engine.stop(review.reason)
        return
    ci, reason = github.ci_state(slug, pr.head_sha)
    if ci == "failed":
        engine.stop(f"{reason}; ready for your review")
        return
    if ci == "pending" and age >= CI_TIMEOUT_SECONDS:
        engine.stop("CI still pending 30 minutes after the latest push; ready for your review")
        return
    if review.status == "findings":
        engine.needs_planner("triage", "Codex has unresolved P0 or P1 findings", review.findings)
        return
    if review.status not in ("clean", "absent") or ci == "pending":
        sleep(POLL_SECONDS)
        return
    note = "no Codex review" if review.status == "absent" else "Codex reviewed the latest commit"
    if review.status == "absent":
        if not any(item.get("body") == "no Codex review" for item in comments):
            github.comment(slug, number, "no Codex review")
    # GitHub atomically checks this SHA, rejecting a concurrent push.
    result = github.gh_api(f"repos/{slug}/pulls/{number}/merge", method="PUT", payload={
        "merge_method": "squash", "sha": pr.head_sha, "commit_message": note})
    if not isinstance(result, dict) or not result.get("merged"):
        raise github.GitHubError(f"merge refused: {result}")
    merged = github.get_pr(slug, number)
    if not merged.merged:
        raise github.GitHubError("GitHub did not confirm the merged PR")
    _cleanup(engine, slug, merged)
