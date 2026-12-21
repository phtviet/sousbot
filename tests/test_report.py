"""Brief report contract, version 1: measured fields and explicit human inputs."""

from pathlib import Path

import pytest

from sousbot.tasks import TaskList


def test_advisor_sources_are_closeout_section_and_report():
    from sousbot.report import REPORT_TEMPLATE

    text = REPORT_TEMPLATE.template
    assert "Advisor merges" in text and "sousbot closeout" in text
    assert "advisor's close-out report" in text
    assert "comments identified by" not in text
    assert "Use advisor charter comments" not in text


def test_draft_report_uses_run_evidence_and_preserves_the_template():
    from sousbot.report import draft_report

    tasks = TaskList(Path("0042-tasks.json"), "docs/briefs/0042-export.md", 16)
    records = [
        {"type": "worker_run"}, {"type": "worker_run"}, {"type": "worker_run"},
        {"type": "decision", "needs": "owner_fix"},
        {"type": "decision", "needs": "owner_fix"},
        {"type": "decision", "needs": "technical"},
        {"type": "stop"}, {"type": "codex_comment", "comment_id": 10},
        {"type": "summary", "fix_rounds": 1, "stops": 2},
        {"type": "summary", "fix_rounds": 4, "stops": 5},
    ]
    comments = [(7, {"comment_id": 10, "priority": "P2", "title": "Check totals",
                     "url": "https://example.com/pull/7#discussion_r10"}),
                (8, {"comment_id": 11, "priority": "P3", "title": "Check export",
                     "url": "https://example.com/pull/8#discussion_r11"})]
    draft = draft_report(tasks, records, comments)
    for heading in ["Summary", "What shipped", "What went wrong", "Where we got lucky",
                    "What went well", "Who decided what", "Follow-ups", "Waiting on the owner",
                    "Terms worth knowing", "What's next", "Codex findings", "Advisor's notes"]:
        assert f"\n## {heading}\n" in draft
    frontmatter = draft.split("---", 2)[1]
    for field in ['brief: "0042"', "budget: 16", "worker_runs: 3", "fix_rounds: 4",
                  "owner_fix_rounds: 2", "stops: 5", "findings: {codex: 2,"]:
        assert field in frontmatter
    for field in ["title", "status", "version", "closed", "hand_commits"]:
        assert f'{field}: "[planner: ' in frontmatter
    for field in ["plan_reviewer", "advisor", "active", "relay"]:
        assert f'{field}: "[planner: ' in frontmatter
    assert "[planner: Describe this repository in one line" in draft
    assert "[advisor: " in draft
    assert "reviewed-tree" in draft and "Reviewed tree:" in draft
    assert "one-way" in draft and "owner" in draft
    for number, comment in comments:
        logged = "yes" if number == 7 else "no"
        assert (f"| #{number} | {comment['priority']} | {comment['title']} | "
                f"{comment['url']} | {logged} |") in draft
    assert "| PR | Priority | Title | Link | In run log |" in draft


@pytest.mark.parametrize("records", [[], [{"type": "summary", "fix_rounds": 0, "stops": 0}]])
def test_empty_evidence_does_not_invent_measurements(records):
    from sousbot.report import draft_report

    draft = draft_report(TaskList(Path("0002-tasks.json"), "brief.md", 8), records, [])
    assert "worker_runs: 0" in draft
    assert "owner_fix_rounds: 0" in draft
    assert "findings: {codex: 0," in draft
    assert "No Codex inline comments." in draft
    for field in ["fix_rounds", "stops"]:
        expected = "0" if records else '"[planner: '
        assert f"{field}: {expected}" in draft


def test_codex_table_keeps_titles_with_table_markup_on_one_row():
    from sousbot.report import draft_report

    draft = draft_report(TaskList(Path("0002-tasks.json"), "brief.md", 8), [], [
        (3, {"comment_id": 1, "priority": "none", "title": "Check | totals\nagain",
             "url": "https://example.com/comment/1"}),
    ])
    assert "| #3 | none | Check &#124; totals again | https://example.com/comment/1 | no |" in draft


def test_report_lists_advisor_decisions_from_log():
    from sousbot.report import draft_report
    records = [dict(type="decision", task="a", decision="retry", decided_by="advisor",
                    ruling="Use marker", advisor_reason="Reason marker",
                    advisor_rejected="Rejected marker", advisor_report="private/report.md")]
    draft = draft_report(TaskList(Path("0002-tasks.json"), "brief.md", 8), records, [])
    assert "## Advisor decisions" in draft
    assert all(text in draft for text in ["Use marker", "Reason marker", "Rejected marker"])
    assert "private/report.md" not in draft
    assert "Owner's outside-chat minutes" in draft
    assert "Owner's relay minutes" not in draft
