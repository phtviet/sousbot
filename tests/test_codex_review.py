import json

import pytest

from sousbot.codex_review import BOT, review_state


def marker(sha="head", status="completed", unresolved=False, reason=""):
    return {"user": {"login": BOT}, "body": '<!-- codex-review-state:v1 ' + json.dumps(
        {"commit_sha": sha, "status": status, "has_unresolved_findings": unresolved, "reason": reason}) + ' -->'}


@pytest.mark.parametrize("sha,status,expected", [
    ("head", "completed", "clean"), ("old", "completed", "waiting"),
    ("head", "running", "waiting"), ("head", "failed", "failed"),
])
def test_marker_requires_current_completed_review(sha, status, expected):
    result = review_state([marker(sha, status)], [], [], "head", 601)
    assert result.status == expected


def test_failed_reason_and_unresolved_findings():
    assert review_state([marker(status="failed", reason="quota used up")], [], [], "head", 999).reason == "quota used up"
    assert review_state([marker(unresolved=True)], [], [], "head", 1).status == "findings"


@pytest.mark.parametrize("age,reactions,expected", [
    (599, [], "waiting"), (600, [], "absent"),
    (1799, [{"content": "eyes", "user": {"login": BOT}}], "waiting"),
    (1800, [{"content": "eyes", "user": {"login": BOT}}], "timeout"),
    (601, [{"content": "eyes", "user": {"login": "someone"}}], "absent"),
    (1, [{"content": "+1", "user": {"login": BOT}}], "clean"),
])
def test_fallback_deadlines(age, reactions, expected):
    assert review_state([], reactions, [], "head", age).status == expected


def test_marker_wins_over_thumbs_up_and_other_authors():
    thumbs = [{"content": "+1", "user": {"login": BOT}}]
    assert review_state([marker(status="running")], thumbs, [], "head", 601).status == "waiting"
    forged = marker()
    forged["user"]["login"] = "someone"
    assert review_state([forged], [], [], "head", 600).status == "absent"
