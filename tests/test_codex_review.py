import json

import pytest

from sousbot.codex_review import BOT, review_state


def inline_comment(comment_id=4958468224, sha="head", priority="P2"):
    """REST inline comment shaped like the Codex finding on PR #148."""
    return {
        "id": comment_id, "commit_id": sha, "original_commit_id": "original",
        "user": {"login": BOT}, "path": "src/sousbot/prompts.py",
        "line": 42, "original_line": 42,
        "html_url": f"https://github.com/example/app/pull/1#discussion_r{comment_id}",
        "created_at": "2026-12-17T07:05:10Z",
        "body": (f"**<sub><sub>![{priority} Badge](https://img.shields.io/badge/{priority}-yellow?style=flat)"
                 "</sub></sub>  Detect Ruff configuration in the task worktree**\n\nDetails."),
    }


@pytest.mark.parametrize("priority", ["P0", "P1", "P2", "P3"])
def test_codex_comment_record_rest_payload(priority):
    from sousbot.codex_review import codex_comment_record

    item = inline_comment(priority=priority)
    assert codex_comment_record(item) == {
        "comment_id": 4958468224, "commit_id": "head", "original_commit_id": "original",
        "priority": priority, "title": "Detect Ruff configuration in the task worktree",
        "file": "src/sousbot/prompts.py", "line": 42,
        "url": item["html_url"], "created_at": "2026-12-17T07:05:10Z",
    }


@pytest.mark.parametrize("body,priority,title", [
    ("No priority\nP4 XP0 P1suffix _P2 P30", "none", "No priority"),
    ("**Plain title**\nP3 before P0 and P1", "P3", "Plain title"),
    ("[P2] First, then P1", "P2", "[P2] First, then P1"),
    ("", "none", ""),
])
def test_codex_comment_record_priority_words_and_first_line(body, priority, title):
    from sousbot.codex_review import codex_comment_record

    record = codex_comment_record(dict(inline_comment(), body=body))
    assert record["priority"] == priority
    assert record["title"] == title


@pytest.mark.parametrize("locations,expected", [
    ({"line": 7, "original_line": 8}, 7),
    ({"line": None, "original_line": 8}, 8),
    ({"original_line": 8}, 8),
    ({"line": None, "original_line": None}, 0),
    ({}, 0),
])
def test_codex_comment_record_line_fallback(locations, expected):
    from sousbot.codex_review import codex_comment_record

    item = inline_comment()
    del item["line"], item["original_line"]
    assert codex_comment_record(dict(item, **locations))["line"] == expected


def marker(sha="head", status="completed", unresolved=False, reason="", nested=True):
    """Codex's marker. Codex nests the code review under "code_review" (seen on PRs #17 to #26)."""
    review = {"commit_sha": sha, "status": status, "has_unresolved_findings": unresolved, "reason": reason}
    if nested:
        review = {"code_review": review, "security_review": {
            "commit_sha": None, "has_any_findings": None, "has_unresolved_findings": None, "status": None}}
    return {"user": {"login": BOT}, "body": '<!-- codex-review-state:v1 ' + json.dumps(review) + ' -->'}


# The summary comment Codex left on PR #26, cut to its marker.
PR26 = ('<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 {"code_review":'
        '{"commit_sha":"9deb975dd8ee7f926e9835ae2fadc22c3dc814fa","has_any_findings":false,'
        '"has_unresolved_findings":false,"status":"completed"},"security_review":{"commit_sha":null,'
        '"has_any_findings":null,"has_unresolved_findings":null,"status":null}} -->\n\n<details>')


def test_real_marker_from_pr_26_is_clean():
    comment = {"user": {"login": BOT}, "body": PR26}
    result = review_state([comment], [], [], "9deb975dd8ee7f926e9835ae2fadc22c3dc814fa", 2400)
    assert result.status == "clean"
    assert review_state([comment], [], [], "another", 2400).status != "clean"


@pytest.mark.parametrize("sha,status,expected", [
    ("head", "completed", "clean"), ("old", "completed", "absent"),
    ("head", "running", "waiting"), ("head", "failed", "failed"),
])
def test_legacy_flat_marker_still_reads(sha, status, expected):
    assert review_state([marker(sha, status, nested=False)], [], [], "head", 601).status == expected


@pytest.mark.parametrize("sha,status,expected", [
    ("head", "completed", "clean"), ("old", "completed", "absent"),
    ("head", "running", "waiting"), ("head", "failed", "failed"),
])
def test_marker_requires_current_completed_review(sha, status, expected):
    result = review_state([marker(sha, status)], [], [], "head", 601)
    assert result.status == expected


def finding(comment_id=42, sha="head", priority="P1"):
    # R14: these findings originated on this commit, rather than moving there.
    return {"id": comment_id, "commit_id": sha, "original_commit_id": sha, "body": f"[{priority}] Fix this", "user": {"login": BOT},
            "path": "x.py", "line": 2}


def test_failed_reason():
    assert review_state([marker(status="failed", reason="quota used up")], [], [], "head", 999).reason == "quota used up"


def test_marker_flag_alone_never_blocks():
    # Codex keeps has_unresolved_findings true after the threads are resolved (PR #17).
    assert review_state([marker(unresolved=True)], [], [finding()], "head", 1,
                        closed_ids={42}).status == "clean"


@pytest.mark.parametrize("age,expected", [(1, "waiting"), (1799, "waiting"), (1800, "timeout")])
def test_flagged_findings_not_yet_visible_are_never_clean(age, expected):
    # The marker can arrive before Codex's inline comments; that must not merge.
    result = review_state([marker(unresolved=True)], [], [], "head", age)
    assert result.status == expected


def test_flagged_findings_on_an_older_commit_do_not_count_as_visible():
    result = review_state([marker(unresolved=True)], [], [finding(sha="old")], "head", 1)
    assert result.status == "waiting"


@pytest.mark.parametrize("unresolved", [True, False])
def test_open_finding_blocks_whatever_the_marker_flag(unresolved):
    result = review_state([marker(unresolved=unresolved)], [], [finding(7), finding(42)], "head", 1,
                          closed_ids={42})
    assert result.status == "findings"
    assert [f["comment_id"] for f in result.findings] == [7]


def test_closed_findings_do_not_block_without_a_marker():
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    thumbs = [{"content": "+1", "user": {"login": BOT}}]
    assert review_state([], thumbs, [finding()], "head", 601, closed_ids={42}).status == "absent"
    assert review_state([], thumbs, [finding()], "head", 601).status == "findings"


@pytest.mark.parametrize("age,reactions,expected", [
    (599, [], "waiting"), (600, [], "absent"),
    (1799, [{"content": "eyes", "user": {"login": BOT}}], "waiting"),
    (1800, [{"content": "eyes", "user": {"login": BOT}}], "timeout"),
    (601, [{"content": "eyes", "user": {"login": "someone"}}], "absent"),
    (1, [{"content": "+1", "user": {"login": BOT}}], "waiting"),
])
def test_fallback_deadlines(age, reactions, expected):
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    assert review_state([], reactions, [], "head", age).status == expected


def test_marker_wins_over_thumbs_up_and_other_authors():
    thumbs = [{"content": "+1", "user": {"login": BOT}}]
    assert review_state([marker(status="running")], thumbs, [], "head", 601).status == "waiting"
    forged = marker()
    forged["user"]["login"] = "someone"
    assert review_state([forged], [], [], "head", 600).status == "absent"


def test_stale_marker_does_not_disable_current_emoji_fallback():
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    thumbs = [{"content": "+1", "user": {"login": BOT}, "created_at": "2026-12-02T00:00:01Z"}]
    assert review_state([marker("old")], thumbs, [], "head", 601,
                        pushed_at="2026-12-02T00:00:00Z").status == "absent"


@pytest.mark.parametrize("status", ["completed", "running", "failed"])
@pytest.mark.parametrize("age,expected", [(599, "waiting"), (600, "absent"), (601, "absent"), (1800, "absent")])
def test_stale_marker_is_ignored_without_eyes(status, age, expected):
    result = review_state([marker("old", status)], [], [], "head", age)
    assert result.status == expected
    assert not result.started


@pytest.mark.parametrize("age,expected", [(601, "waiting"), (1799, "waiting"), (1800, "timeout")])
def test_stale_marker_with_current_eyes_waits_for_review(age, expected):
    eyes = [{"content": "eyes", "user": {"login": BOT}, "created_at": "2026-12-02T00:00:01Z"}]
    result = review_state([marker("old")], eyes, [], "head", age,
                          pushed_at="2026-12-02T00:00:00Z")
    assert result.status == expected
    assert result.started


def test_current_marker_beats_stale_marker_and_old_findings():
    comments = [marker(), marker("old", unresolved=True)]
    findings = [{"commit_id": "old", "body": "[P1] Old issue", "user": {"login": BOT}}]
    assert review_state(comments, [], findings, "head", 601).status == "clean"


def test_malformed_marker_is_not_approval():
    broken = {"user": {"login": BOT}, "body": "<!-- codex-review-state:v1 {broken} -->"}
    assert review_state([broken], [], [], "head", 601).status == "waiting"


def test_review_comments_block_emoji_approval():
    comments = [{"id": 1, "commit_id": "head", "body": "[P1] Fix this", "user": {"login": BOT}}]
    thumbs = [{"content": "+1", "user": {"login": BOT}}]
    result = review_state([], thumbs, comments, "head", 601)
    assert result.status == "findings"
    assert result.findings[0]["priority"] == "P1"


def test_old_reaction_is_not_a_review_of_latest_push():
    reaction = {"content": "+1", "user": {"login": BOT}, "created_at": "2026-12-01T00:00:00Z"}
    assert review_state([], [reaction], [], "head", 601,
                        pushed_at="2026-12-02T00:00:00Z").status == "absent"


def test_old_failed_review_cannot_fail_current_completed_review():
    assert review_state([marker(status="failed", sha="old"), marker()], [], [], "head", 601).status == "clean"


def test_settled_legacy_findings_complete_the_review():
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    # No marker and no thumbs up: Codex delivered its findings and all are settled.
    result = review_state([], [], [finding()], "head", 1, eyes_seen=True, closed_ids={42})
    assert result.status == "waiting"
    # An unsettled one still blocks.
    assert review_state([], [], [finding()], "head", 1, eyes_seen=True).status == "findings"


def test_nested_marker_with_findings_blocks():
    result = review_state([marker(unresolved=True)], [], [finding()], "head", 99)
    assert result.status == "findings" and result.findings[0]["comment_id"] == 42


REQUEST = "2026-12-21T01:00:00Z"
BEFORE = "2026-12-21T00:59:59Z"
AFTER = "2026-12-21T01:00:01Z"


def test_requested_review_counts_an_edited_marker():
    edited = dict(marker(), created_at=BEFORE, updated_at=AFTER)
    assert review_state([edited], [], [], "head", 1, requested_at=REQUEST).status == "clean"
    edited = dict(marker("old"), created_at=BEFORE, updated_at=AFTER)
    assert review_state([edited], [], [], "head", 1, requested_at=REQUEST).status == "waiting"


@pytest.mark.parametrize("age,expected", [(0, "waiting"), (600, "waiting"),
                                        (1799, "waiting"), (1800, "timeout")])
def test_request_ignores_old_failure_and_uses_full_deadline(age, expected):
    old = dict(marker(status="failed"), created_at=BEFORE, updated_at=BEFORE)
    result = review_state([old], [], [], "head", age, requested_at=REQUEST)
    assert result.status == expected
    if expected == "timeout":
        assert "no Codex review after a request" in result.reason


def test_new_failure_after_request_has_specific_reason():
    failed = dict(marker(status="failed", reason="quota used up"), updated_at=AFTER)
    result = review_state([failed], [], [], "head", 1, requested_at=REQUEST)
    assert result.status == "failed"
    assert "Codex review failed after a request" in result.reason
    assert "quota used up" in result.reason


@pytest.mark.parametrize("evidence", ["comment", "thumbs", "eyes"])
@pytest.mark.parametrize("timestamp", [BEFORE, REQUEST, AFTER, None])
def test_requested_review_filters_start_and_completion_evidence(evidence, timestamp):
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    item = {"user": {"login": BOT}, "created_at": timestamp}
    inline = [dict(item, **finding(priority="P2"))] if evidence == "comment" else []
    reactions = [dict(item, content="+1" if evidence == "thumbs" else "eyes")] if not inline else []
    result = review_state([], reactions, inline, "head", 601, requested_at=REQUEST)
    assert result.status == "waiting"
    assert result.started == (evidence == "eyes")


def test_request_preserves_earlier_unresolved_findings_until_settled():
    old_finding = dict(finding(), created_at=BEFORE)
    clean = dict(marker(), updated_at=AFTER)
    for comments in ([], [dict(marker(status="failed"), updated_at=BEFORE), clean]):
        result = review_state(comments, [], [old_finding], "head", 1, requested_at=REQUEST)
        assert result.status == "findings"
        assert result.findings[0]["comment_id"] == 42
    assert review_state([clean], [], [old_finding], "head", 1,
                        requested_at=REQUEST, closed_ids={42}).status == "clean"


def test_new_completed_marker_can_report_earlier_settled_findings():
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    completed = dict(marker(unresolved=True), updated_at=AFTER)
    old_finding = dict(finding(), created_at=BEFORE)
    assert review_state([completed], [], [old_finding], "head", 1,
                        requested_at=REQUEST, closed_ids={42}).status == "waiting"
    # Without a new completion signal, the old settled comment is not a review.
    assert review_state([], [], [old_finding], "head", 1,
                        requested_at=REQUEST, closed_ids={42}).status == "waiting"


# Brief 0012 GitHub clock comparison tests, version 1.
@pytest.mark.parametrize("offset", [-600, 600])
@pytest.mark.parametrize("evidence", ["marker", "inline", "reaction"])
def test_request_evidence_uses_github_times_with_machine_clock_offset(offset, evidence):
    # R12/R15 deliberately replace the old inline/emoji completion rule.
    from datetime import timedelta
    from sousbot.state import parse_iso

    requested = parse_iso(REQUEST)
    machine = requested + timedelta(seconds=offset)
    after = dict(marker(), created_at=AFTER, updated_at=AFTER)
    old = dict(marker(), created_at=BEFORE, updated_at=BEFORE)
    inline_after = dict(finding(priority="P2"), created_at=AFTER)
    inline_before = dict(finding(priority="P2"), created_at=BEFORE)
    reaction_after = {"user": {"login": BOT}, "content": "+1", "created_at": AFTER}
    reaction_before = dict(reaction_after, created_at=BEFORE)
    def check(later, age):
        return review_state(
            [after if later else old] if evidence == "marker" else [],
            [reaction_after if later else reaction_before] if evidence == "reaction" else [],
            [inline_after if later else inline_before] if evidence == "inline" else [],
            "head", age, requested_at=REQUEST,
            pushed_at="2026-12-21T00:30:00Z")
    assert check(True, (machine - requested).total_seconds()).status == (
        "clean" if evidence == "marker" else "waiting")
    assert check(False, (machine - requested).total_seconds()).status == "waiting"
    assert check(False, 1799).status == "waiting"
    assert check(False, 1800).status == "timeout"
    elapsed = 1800 - offset
    assert 1200 <= elapsed <= 2400
    old_p1 = dict(finding(), created_at=BEFORE)
    result = review_state([after], [], [old_p1], "head", offset, requested_at=REQUEST)
    assert result.status == "findings"


@pytest.mark.parametrize("way", ["older_thumbs", "moved_inline", "earlier_same_commit"])
def test_three_stale_review_routes_are_not_clean(unsafe_review_payload, way):
    payload = unsafe_review_payload(way, REQUEST)
    result = review_state(payload["comments"], payload["reactions"], payload["inline"],
                          "head", 1, requested_at=REQUEST if way == "earlier_same_commit" else None)
    assert result.status != "clean"


def test_moved_comment_is_not_final_commit_visibility():
    moved = dict(finding(priority="P2"), original_commit_id="old")
    result = review_state([marker(unresolved=True)], [], [moved], "head", 1)
    assert result.status == "waiting"
    # Visibility uses original_commit_id, but an open serious thread uses commit_id.
    moved["body"] = "[P1] Still open"
    assert review_state([marker()], [], [moved], "head", 1).status == "findings"


@pytest.mark.parametrize("offset", [-600, 600])
def test_local_push_time_never_filters_eyes_or_completion(offset):
    from datetime import timedelta
    from sousbot.state import iso, parse_iso
    pushed = iso(parse_iso(REQUEST) + timedelta(seconds=offset))
    eyes = [{"user": {"login": BOT}, "content": "eyes", "created_at": BEFORE}]
    assert review_state([], eyes, [], "head", 601, pushed_at=pushed).status == "waiting"
    assert review_state([], eyes, [], "head", 1800, pushed_at=pushed).status == "timeout"
    assert review_state([marker()], eyes, [], "head", offset, pushed_at=pushed).status == "clean"
