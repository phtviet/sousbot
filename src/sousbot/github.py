"""A thin wrapper over `gh api` (REST, plus GraphQL for review threads, which REST lacks).

Whether a task is done, and the state of its PR, are always read from GitHub
(R18). Free text (titles, bodies, comments) is sent as a JSON file with
`--input`, never on the command line, so quoting cannot break it on Windows.
Reads retry rate limits and failures other than HTTP 4xx answers. Writes are
not resent blindly: GitHub may have done one whose answer was lost, so a
failed PR creation is checked against GitHub instead.
"""

from __future__ import annotations

import json
import getpass
import base64
import binascii
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from time import sleep
from urllib.parse import quote
from dataclasses import dataclass
from pathlib import Path

from sousbot import gitops

RETRIES = 3
RETRY_SLEEP_S = 3.0


def _main_contents(slug: str, path: str) -> object:
    """Read contents on main, version 1. Only HTTP 404 means absent."""
    try:
        data = gh_api(f"repos/{slug}/contents/{quote(path, safe='/')}", fields={"ref": "main"})
        if data is None:
            raise GitHubError(f"could not read main contents {path}: empty answer")
        return data
    except GitHubError as exc:
        if exc.status == 404 or re.search(r"\bHTTP 404\b", str(exc)):
            return None
        raise


def main_file(slug: str, path: str) -> str | None:
    """Return a UTF-8 file on main, or None for HTTP 404, version 1."""
    data = _main_contents(slug, path)
    if data is None:
        return None
    try:
        if (not isinstance(data, dict) or data.get("encoding") != "base64"
                or not isinstance(data.get("content"), str)):
            raise ValueError("expected a Base64 file")
        return base64.b64decode("".join(data["content"].split()), validate=True).decode("utf-8")
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise GitHubError(f"could not read main file {path}: {exc}") from exc


def main_folder(slug: str, path: str) -> list[dict] | None:
    """Return folder entries on main, or None for HTTP 404, version 1."""
    data = _main_contents(slug, path)
    if data is not None and (not isinstance(data, list) or any(
            not isinstance(e, dict) or not all(isinstance(e.get(k), str) for k in ("name", "path", "type"))
            for e in data)):
        raise GitHubError(f"could not read main folder {path}: expected entries")
    return data


def main_commit(slug: str) -> str:
    """Return main's latest commit SHA, version 1."""
    data = gh_api(f"repos/{slug}/commits/heads/main")
    if not isinstance(data, dict) or not isinstance(data.get("sha"), str) or not data["sha"]:
        raise GitHubError("could not read main's latest commit SHA")
    return data["sha"]


class GitHubError(Exception):
    """A `gh` call failed."""

    def __init__(self, message: str, *, status: int | str = "unknown") -> None:
        super().__init__(message)
        self.status = status


@dataclass
class PullRequest:
    number: int
    state: str  # "open" or "closed"
    merged: bool
    url: str
    head: str
    base: str
    title: str = ""
    head_sha: str = ""

    @classmethod
    def from_api(cls, data: dict) -> "PullRequest":
        return cls(
            number=int(data["number"]),
            state=str(data.get("state", "")),
            merged=bool(data.get("merged_at")) or bool(data.get("merged")),
            url=str(data.get("html_url", "")),
            head=str((data.get("head") or {}).get("ref", "")),
            base=str((data.get("base") or {}).get("ref", "")),
            title=str(data.get("title", "")),
            head_sha=str((data.get("head") or {}).get("sha", "")),
        )


def _gh() -> str:
    found = shutil.which("gh")
    if not found:
        raise GitHubError("gh not found on PATH")
    return found


def _is_client_error(message: str) -> bool:
    """Whether an HTTP client error should end retries, excluding rate limits."""
    match = re.search(r"\bHTTP (4\d\d)\b", message)
    if not match:
        return False
    status = int(match.group(1))
    return status != 429 and not (status == 403 and "rate limit" in message.lower())


def _without_home(payload: object) -> object:
    """Replace the home folder in JSON strings, leaving sibling names alone."""
    parts = re.split(r"[\\/]+", str(Path.home()))
    folder = r"(?:/|\\{1,2})".join(re.escape(part) for part in parts)
    pattern = re.compile(folder + r"(?=[\\/\"'\s]|$)", re.IGNORECASE)

    def replace(value: object) -> object:
        if isinstance(value, str):
            return pattern.sub("~", value)
        if isinstance(value, dict):
            return {replace(key): replace(item) for key, item in value.items()}
        if isinstance(value, list):
            return [replace(item) for item in value]
        return value

    return replace(payload)


def _without_username(payload: object, path: str) -> object:
    """Scrub joined user names in outgoing text, version 3."""
    names = {re.split(r"[\\/]+", str(Path.home()).rstrip("/\\"))[-1]}
    try:
        names.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    names.discard("")
    if not names:
        return payload
    candidate = re.compile(
        r"(?<![^\W_])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        + r")(?![^\W_])", re.IGNORECASE,
    )
    repo = re.match(r"repos/([^/]+/[^/]+)", path)
    # Bare links and slugs must stand alone; a scheme identifies a link anywhere.
    standalone_start = r"(?<![^\s(<\[{\"'`=])"
    protected = (r"<!--\s*sousbot-.*?-->|"
                 r"(?:https?://|" + standalone_start + r")github\.com/[\w-]+/|"
                 r"\b[0-9a-f]{7,40}\b")
    if repo:
        slug_start = r"(?:" + standalone_start + r"|(?<=:)(?<!\b[a-z]:))"
        slug_end = r"(?=$|[\s)>\]}\"'`#@]|[.,:;!?](?![^\W_]))"
        protected += r"|" + slug_start + re.escape(repo[1]) + slug_end
    protect = re.compile(protected, re.IGNORECASE | re.DOTALL)

    def text(value: str) -> str:
        spans = [m.span() for m in protect.finditer(value)]

        def substitute(match: re.Match) -> str:
            start, end = match.span()
            if any(a <= start < b for a, b in spans):
                return match[0]
            before, after = value[:start], value[end:]
            joined = (before.endswith(("/", "\\", "~")) or after.startswith(("/", "\\", "~"))
                      or (len(before) >= 2 and before[-1] in "-_." and before[-2].isalnum())
                      or (len(after) >= 2 and after[0] in "-_." and after[1].isalnum()))
            return "USER" if joined else match[0]

        return candidate.sub(substitute, value)

    def replace(value: object) -> object:
        if isinstance(value, str):
            return text(value)
        if isinstance(value, dict):
            return {key: item if key in {"head", "base", "sha", "query", "variables"}
                    else replace(item) for key, item in value.items()}
        if isinstance(value, list):
            return [replace(item) for item in value]
        return value

    return replace(payload)


def gh_api(
    path: str,
    *,
    method: str = "GET",
    fields: dict[str, str] | None = None,
    payload: dict | None = None,
    idempotent: bool | None = None,
    deadline: float | None = None,
    include: bool = False,
) -> object:
    """Call `gh api` and return the parsed JSON answer.

    Failed calls are retried only when `idempotent` (by default: a GET).
    With a `deadline` (a `time.monotonic()` value), the call and its retries
    end by then: `gh` is stopped and GitHubError is raised.
    """
    if idempotent is None:
        idempotent = method == "GET"
    command = [_gh(), "api", "-X", method, path]
    if include:
        command.append("--include")
    for key, value in (fields or {}).items():
        command += ["-f", f"{key}={value}"]
    input_path = None
    if payload is not None:
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            json.dump(_without_username(_without_home(payload), path), handle)
        input_path = handle.name
        command += ["--input", input_path]
    try:
        last_error = ""
        status: int | str = "unknown"
        for attempt in range(RETRIES):
            timeout = None if deadline is None else deadline - time.monotonic()
            if timeout is not None and timeout <= 0:
                last_error = last_error or "no time left"
                break
            try:
                result = subprocess.run(
                    command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                last_error = f"timed out after {timeout:.0f}s"
                break
            if include:
                first_line = result.stdout.split("\n", 1)[0].rstrip("\r")
                match = re.fullmatch(r"HTTP/\d+(?:\.\d+)?\s+(\d{3})(?:\s+.*)?", first_line)
                status = int(match.group(1)) if match else "unknown"
            if result.returncode == 0:
                text = result.stdout
                if include:
                    _, separator, text = text.replace("\r\n", "\n").partition("\n\n")
                    parse_error = ""
                    if not separator:
                        parse_error = "could not parse PR response headers: no empty line before body"
                    else:
                        try:
                            return json.loads(text)
                        except json.JSONDecodeError as exc:
                            parse_error = f"could not parse PR response JSON body: {exc}"
                    detail = result.stderr.strip()
                    raise GitHubError(
                        f"gh api {method} {path} failed: {parse_error}"
                        + (f"; {detail}" if detail else ""), status=status,
                    )
                text = text.strip()
                return json.loads(text) if text else None
            last_error = (result.stderr or result.stdout).strip()
            if _is_client_error(last_error) or not idempotent:
                break
            if attempt < RETRIES - 1:
                pause = RETRY_SLEEP_S * (attempt + 1)
                if deadline is not None and time.monotonic() + pause >= deadline:
                    break
                time.sleep(pause)
        raise GitHubError(f"gh api {method} {path} failed: {last_error}", status=status)
    finally:
        if input_path:
            os.unlink(input_path)


def parse_slug(url: str) -> str | None:
    match = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return f"{match.group(1)}/{match.group(2)}" if match else None


def repo_slug(repo_root: Path) -> str:
    """`owner/name` from SOUSBOT_REPO or the `origin` remote."""
    override = os.environ.get("SOUSBOT_REPO")
    if override:
        return override
    url = gitops.git(repo_root, "remote", "get-url", "origin").stdout
    slug = parse_slug(url)
    if not slug:
        raise GitHubError(f"origin is not a GitHub repository: {url.strip()}")
    return slug


def prs_for_branch(slug: str, branch: str) -> list[PullRequest]:
    owner = slug.split("/")[0]
    data = gh_api(
        f"repos/{slug}/pulls",
        fields={"head": f"{owner}:{branch}", "state": "all", "per_page": "100"},
    )
    return [PullRequest.from_api(item) for item in data or [] if item.get("head", {}).get("ref") == branch]


def task_pr_state(slug: str, branch: str) -> tuple[str, PullRequest | None]:
    """Report merged into main, an open PR, or no PR for a task branch."""
    prs = prs_for_branch(slug, branch)
    for pr in prs:
        if pr.merged and pr.base == "main":
            return "merged", pr
    for pr in prs:
        if pr.state == "open":
            return "open", pr
    return "none", None


def get_pr(slug: str, number: int) -> PullRequest:
    return PullRequest.from_api(gh_api(f"repos/{slug}/pulls/{number}"))


def create_pr(
    slug: str, *, head: str, base: str, title: str, body: str,
    on_failure: Callable[[int, int | str, str], None] | None = None,
) -> PullRequest:
    """Open a PR, recovering lost answers before one retry (version 2).

    Report each failed POST before looking for a PR or waiting to retry.
    A failed lookup propagates immediately rather than risk another POST.
    """
    errors = []
    for attempt in (1, 2):
        try:
            data = gh_api(
                f"repos/{slug}/pulls",
                method="POST",
                payload={"title": title, "head": head, "base": base, "body": body},
                include=True,
            )
        except GitHubError as exc:
            errors.append(str(exc))
            if on_failure is not None:
                on_failure(attempt, exc.status, str(exc))
            for pr in prs_for_branch(slug, head):
                if pr.state == "open" and pr.base == base:
                    return pr
            if attempt == 2:
                raise GitHubError("; ".join(errors), status=exc.status) from exc
            sleep(60)
        else:
            return PullRequest.from_api(data)


def update_pr_body(slug: str, number: int, body: str) -> None:
    """Replace a PR's description. Repeating the same PATCH is safe."""
    gh_api(f"repos/{slug}/pulls/{number}", method="PATCH", payload={"body": body},
           idempotent=True)


def comment(slug: str, number: int, body: str, *, deadline: float | None = None) -> int:
    return int(post_comment(slug, number, body, deadline=deadline)["id"])


def post_comment(slug: str, number: int, body: str, *, deadline: float | None = None) -> dict:
    """Post once and return GitHub's comment, including its timestamp, version 1."""
    return gh_api(f"repos/{slug}/issues/{number}/comments", method="POST", payload={"body": body},
                  deadline=deadline)


def comment_bodies(slug: str, number: int, *, deadline: float | None = None) -> list[str]:
    """The bodies of a PR's comments (first 100 pages of 100)."""
    bodies: list[str] = []
    for page in range(1, 101):
        data = gh_api(
            f"repos/{slug}/issues/{number}/comments",
            fields={"per_page": "100", "page": str(page)},
            deadline=deadline,
        )
        if not data:
            break
        bodies.extend(str(item.get("body", "")) for item in data)
        if len(data) < 100:
            break
    return bodies


def api_list(path: str, *, key: str | None = None) -> list[dict]:
    """Read every page; fail closed rather than discard an overflowing result."""
    items = []
    for page in range(1, 101):
        data = gh_api(path, fields={"per_page": "100", "page": str(page)})
        batch = data.get(key, []) if key else data
        if not isinstance(batch, list):
            raise GitHubError(f"expected a list from {path}")
        items.extend(batch)
        if len(batch) < 100:
            return items
    raise GitHubError(f"pagination limit reached for {path}")


def ci_state(slug: str, sha: str) -> tuple[str, str]:
    """Return passed, pending or failed, with a reason naming a failing check."""
    combined = gh_api(f"repos/{slug}/commits/{sha}/status")
    statuses = api_list(f"repos/{slug}/commits/{sha}/statuses")
    # Status contexts can have multiple entries; GitHub returns newest first.
    latest = {}
    for item in statuses:
        latest.setdefault(item.get("context", ""), item)
    checks = api_list(f"repos/{slug}/commits/{sha}/check-runs", key="check_runs")
    for context, item in latest.items():
        if item.get("state") in ("failure", "error"):
            return "failed", f"CI failed: {context or 'unnamed status'} ({item['state']})"
    for item in checks:
        if (item.get("status") == "completed"
                and item.get("conclusion") not in ("success", "neutral", "skipped", None)):
            return "failed", f"CI failed: {item.get('name') or 'unnamed check'} ({item['conclusion']})"
    if combined.get("state") in ("failure", "error"):
        return "failed", "CI failed: combined commit status"
    if not latest and not checks:
        return "pending", "no CI checks reported"
    if latest and (combined.get("state") != "success"
                   or any(item.get("state") != "success" for item in latest.values())):
        return "pending", "CI statuses are pending"
    if any(item.get("status") != "completed"
           or item.get("conclusion") not in ("success", "neutral", "skipped") for item in checks):
        return "pending", "CI checks are pending"
    return "passed", ""


def ci_passed(slug: str, sha: str) -> bool:
    return ci_state(slug, sha)[0] == "passed"


THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved comments(first: 100) { nodes { databaseId body } } }
      }
    }
  }
}
"""

RESOLVE_MUTATION = """
mutation($thread: ID!) {
  resolveReviewThread(input: {threadId: $thread}) { thread { id isResolved } }
}
"""


@dataclass
class ReviewThread:
    id: str
    resolved: bool
    comment_ids: list[int]  # the first one started the thread
    bodies: list[str]


def graphql(query: str, variables: dict, *, read_only: bool = False) -> dict:
    """Run a GraphQL query; GraphQL errors fail like any other `gh` failure."""
    data = gh_api("graphql", method="POST", payload={"query": query, "variables": variables},
                  idempotent=read_only)
    if not isinstance(data, dict) or data.get("errors") or "data" not in data:
        raise GitHubError(f"gh api graphql failed: {data}")
    return data["data"]


def review_threads(slug: str, number: int) -> list[ReviewThread]:
    """Every review thread of a PR, with whether it is resolved."""
    owner, name = slug.split("/", 1)
    threads: list[ReviewThread] = []
    cursor = None
    for _ in range(100):
        data = graphql(THREADS_QUERY, {"owner": owner, "name": name, "number": number, "cursor": cursor},
                       read_only=True)
        page = ((data.get("repository") or {}).get("pullRequest") or {}).get("reviewThreads")
        if not isinstance(page, dict):
            raise GitHubError(f"no review threads for {slug}#{number}: {data}")
        for node in page.get("nodes") or []:
            comments = (node.get("comments") or {}).get("nodes") or []
            threads.append(ReviewThread(
                id=str(node["id"]),
                resolved=bool(node.get("isResolved")),
                comment_ids=[int(c["databaseId"]) for c in comments if c.get("databaseId") is not None],
                bodies=[str(c.get("body") or "") for c in comments],
            ))
        info = page.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            return threads
        cursor = info.get("endCursor")
    raise GitHubError(f"pagination limit reached for the review threads of {slug}#{number}")


def reply_to_review_comment(slug: str, number: int, comment_id: int, body: str) -> int:
    data = gh_api(f"repos/{slug}/pulls/{number}/comments/{comment_id}/replies",
                  method="POST", payload={"body": body})
    return int(data["id"])


def resolve_review_thread(thread_id: str) -> None:
    data = graphql(RESOLVE_MUTATION, {"thread": thread_id})
    thread = (data.get("resolveReviewThread") or {}).get("thread") or {}
    if not thread.get("isResolved"):
        raise GitHubError(f"GitHub did not resolve review thread {thread_id}: {data}")


def delete_branch(slug: str, branch: str) -> None:
    try:
        gh_api(f"repos/{slug}/git/refs/heads/{quote(branch, safe='/')}", method="DELETE")
    except GitHubError as exc:
        # The branch is already gone: GitHub deleted it on merge (the owner's
        # "Delete branch" button or auto-delete), or cleanup resumed after a crash.
        # GitHub answers 404, or 422 "Reference does not exist".
        message = str(exc)
        if "HTTP 404" in message or ("HTTP 422" in message and "reference does not exist" in message.lower()):
            return
        raise


def open_main_prs(slug: str) -> list[dict]:
    """Read every open PR into main, retaining head repository, version 1."""
    result = []
    page = 1
    while True:
        items = gh_api(f"repos/{slug}/pulls", fields={"state": "open", "base": "main",
                       "per_page": "100", "page": str(page)})
        if not isinstance(items, list) or any(not isinstance(p, dict) for p in items):
            raise GitHubError("could not read open pull requests: expected a list")
        result.extend(p for p in items if p.get("state") == "open"
                      and p.get("base", {}).get("ref") == "main")
        if len(items) < 100:
            return result
        page += 1
