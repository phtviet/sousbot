"""Review event model, version 1.

Known limits: all inline comments of one review arrive in one batch (T-n).
A second review of a commit starts only after a visible or recorded request.
No claim is made about a second review requested through another channel.
"""

from datetime import datetime, timedelta, timezone
from itertools import product
from types import SimpleNamespace

import pytest

from sousbot import github, merge
from sousbot.state import iso
from test_codex_review import BOT, marker


EVENTS = ("push", "old_clean", "old_open", "new_clean", "new_open", "thumbs",
          "batch_open", "batch_settled", "batch_p2", "settle", "request", "record_request")
WAYS = {
    "older_thumbs": ("old_clean", "thumbs", "push"),
    "moved_inline": ("old_clean", "batch_settled", "push"),
    "earlier_same_commit": ("old_clean", "batch_settled", "record_request", "old_open"),
    "all_events": EVENTS,
}


@pytest.mark.parametrize("way", WAYS)
def test_review_orders(monkeypatch, way):
    """Enumerate every event string through length four, checking every prefix."""
    answers = {}
    monkeypatch.setattr(github, "api_list", lambda path: answers[path])
    monkeypatch.setattr(github, "review_threads", lambda *args: [])
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    engine = SimpleNamespace(task_id="a", store=SimpleNamespace(read_log=lambda: []))
    clean_seen = False
    for length in range(1, 5):
        for order in product(WAYS[way], repeat=length):
            comments, reactions, inline = [], [], []
            answers.update({"repos/a/b/issues/1/comments": comments,
                            "repos/a/b/issues/1/reactions": reactions,
                            "repos/a/b/pulls/1/comments": inline})
            sha = "old"
            state = {}
            reviews = {"old": {"status": None, "batch": None},
                       "new": {"status": None, "batch": None}}
            requested = False
            for index, event in enumerate(order):
                at = iso(start + timedelta(seconds=index + 1))
                review = reviews[sha]
                if event == "push":
                    if sha == "new":
                        break
                    sha = "new"
                    requested = False
                    state.pop("codex_request", None)
                    comments.append({"id": 100 + index, "created_at": at,
                                     "body": "<!-- sousbot-handoff:run/reviewer -->"})
                    for item in inline:
                        item["commit_id"] = sha
                elif event in ("request", "record_request"):
                    # This focused route needs an earlier comment on the same commit.
                    if way == "earlier_same_commit" and review["batch"] is None:
                        break
                    requested = True
                    reviews[sha] = {"status": None, "batch": None}
                    if event == "request":
                        comments.append({"id": 100 + index, "created_at": at,
                                         "body": "@codex review", "user": {"login": "owner"}})
                    else:
                        state["codex_request"] = {"pr": 1, "head": sha, "at": at}
                elif event in ("old_clean", "old_open", "new_clean", "new_open"):
                    target, kind = event.split("_")
                    record = reviews[target]
                    if record["status"] is not None or (target == "new" and sha != "new"):
                        break
                    if kind == "clean" and record["batch"] == "open":
                        break
                    record["status"] = kind
                    comments.append(dict(marker(target, unresolved=kind == "open"), updated_at=at))
                elif event.startswith("batch_"):
                    if way != "all_events" and review["status"] is None:
                        break
                    if review["batch"] is not None:
                        break
                    kind = event.removeprefix("batch_")
                    if kind == "open" and review["status"] == "clean":
                        break
                    review["batch"] = kind
                    inline.append({"id": len(inline) + 1, "commit_id": sha,
                                   "original_commit_id": sha, "user": {"login": BOT},
                                   "body": "[P2] Finding" if kind == "p2" else "[P1] Finding"})
                    if kind == "settled":
                        state.setdefault("codex_accepted", []).append({"comment_id": inline[-1]["id"]})
                elif event == "settle":
                    if not inline:
                        break
                    state["codex_accepted"] = [{"comment_id": item["id"]} for item in inline]
                    if review["batch"] == "open":
                        review["batch"] = "settled"
                else:
                    if way == "older_thumbs" and review["status"] is None:
                        break
                    reactions.append({"content": "+1", "user": {"login": BOT}, "created_at": at})
                monkeypatch.setattr(merge, "now", lambda: start + timedelta(seconds=60))
                result, _, _, _ = merge.codex_evidence(
                    engine, state, "a/b", SimpleNamespace(number=1, head_sha=sha), 60)
                actual = reviews[sha]
                # Oracle state comes from events, not the implementation's closed ids.
                closed = {item["comment_id"] for item in state.get("codex_accepted", [])}
                open_serious = any(item["commit_id"] == sha and "[P1]" in item["body"]
                                   and item["id"] not in closed for item in inline)
                finished = actual["status"] is not None
                hidden = actual["status"] == "open" and actual["batch"] is None
                safe = finished and not hidden and not open_serious
                eligible = safe and (actual["status"] == "clean" or not requested)
                prefix = " -> ".join(order[:index + 1])
                assert result.status != "clean" or eligible, f"unsafe clean: {prefix}"
                if eligible:
                    assert result.status == "clean", f"missing clean: {prefix}"
                    clean_seen = True
    if way in ("moved_inline", "earlier_same_commit", "all_events"):
        assert clean_seen, "the model must exercise a finished clean review"
