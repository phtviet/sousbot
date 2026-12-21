"""Check the planning memory's format, provenance and glossary coverage."""

from datetime import date
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
# Records 0001 to SEED_LAST were seeded from briefs 0001 to 0003 (brief 0003, R8).
SEED_LAST = 60
BRIEF_ADVISOR_DECISIONS = r"\.\./briefs/(\d{4})-[a-z0-9-]+\.md#advisor-decisions"
BRIEF_OWNER_DECISIONS = r"\.\./briefs/(\d{4})-[a-z0-9-]+\.md#owner-decisions"
PLANNING_PR = r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+"
TERMS = (
    "brief", "task", "go/stop level", "stop file", "real-use check",
    "planner", "runner", "worker", "handoff", "brake", "map issue",
    "proposed issue",
)


def records():
    paths = sorted((ROOT / "docs/decisions").glob("*.md"))
    assert paths, "No decision records found"
    return paths


def links(text, parent):
    targets = re.findall(r"\]\(([^)]+)\)", text)
    assert targets, "A document source link is required"
    for target in targets:
        if re.fullmatch(PLANNING_PR, target):
            continue  # a planning PR on GitHub; nothing local to check
        filename, _, anchor = target.partition("#")
        path = (parent / filename).resolve()
        assert path.is_relative_to(ROOT), target
        assert path.is_file(), target
        if anchor:
            headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
            assert anchor in [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                              for h in headings], target
    return targets


def test_decision_records_have_fields_and_sources():
    for path in records():
        assert re.fullmatch(r"\d{4}-[a-z0-9-]+\.md", path.name), path
        text = path.read_text(encoding="utf-8")
        fields = {}
        for name in ("Decision", "Reason", "Date", "Decided by", "Source"):
            values = re.findall(rf"^{name}: (.+)$", text, re.M)
            assert len(values) == 1, (path, name)
            fields[name] = values[0]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["Date"]), path
        date.fromisoformat(fields["Date"])
        assert fields["Decided by"] in {"owner", "agent default", "advisor"}, path
        sources = links(fields["Source"], path.parent)
        if fields["Decided by"] == "owner":
            if int(path.name[:4]) <= SEED_LAST:
                # Seeded records: only briefs 0001 to 0003's Owner decisions count.
                assert any((m := re.fullmatch(BRIEF_OWNER_DECISIONS, s))
                           and 1 <= int(m[1]) <= 3 for s in sources), path
            else:
                # Later records: any brief's Owner decisions, or the planning PR
                # where the owner answered (skills/interview/SKILL.md).
                assert any(re.fullmatch(BRIEF_OWNER_DECISIONS, s) or re.fullmatch(PLANNING_PR, s)
                           for s in sources), path
        if fields["Decided by"] == "advisor":
            assert any(re.fullmatch(BRIEF_ADVISOR_DECISIONS, s) or re.fullmatch(PLANNING_PR, s)
                       for s in sources), path
        for name, reverse in (("Supersedes", "Superseded by"),
                              ("Superseded by", "Supersedes")):
            for value in re.findall(rf"^{name}: (.+)$", text, re.M):
                for target in links(value, path.parent):
                    other = (path.parent / target).read_text(encoding="utf-8")
                    assert re.search(rf"^{reverse}: .*\]\({re.escape(path.name)}\)",
                                     other, re.M), path


def test_seed_covers_required_decisions():
    names = " ".join(path.stem for path in records())
    for topic in ("versioning", "real-use-check", "brief-size", "business-questions",
                  "go-stop-levels", "powershell-rule-format"):
        assert topic in names, topic


def test_context_defines_terms_with_document_sources():
    text = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    sections = dict(re.findall(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", text, re.M | re.S))
    for term in TERMS:
        assert term in sections, term
        definition = sections[term]
        assert "Definition: " in definition, term
        assert "Synonyms: " in definition, term
        source = re.search(r"^Source: (.+)$", definition, re.M)
        assert source, term
        links(source[1], ROOT)
        links(definition, ROOT)


def test_later_owner_records_may_cite_any_brief_or_a_planning_pr():
    later = (r"[0004-x.md: Owner decisions](../briefs/0004-x.md#owner-decisions)",
             r"[planning PR](https://github.com/acme/app/pull/90)")
    for source in later:
        targets = re.findall(r"\]\(([^)]+)\)", source)
        assert any(re.fullmatch(BRIEF_OWNER_DECISIONS, t) or re.fullmatch(PLANNING_PR, t)
                   for t in targets), source
    seeded_only = re.fullmatch(BRIEF_OWNER_DECISIONS, "../briefs/0004-x.md#owner-decisions")
    assert seeded_only and int(seeded_only[1]) > 3  # allowed later, refused for seeded records


@pytest.mark.parametrize("decider,source,allowed", [
    ("advisor", "../briefs/0099-example.md#advisor-decisions", True),
    ("advisor", "https://github.com/example/app/pull/90", True),
    ("advisor", "https://github.com/example/app/pull/91", True),
    ("advisor", "../briefs/0099-example.md#owner-decisions", False),
    ("advisor", "../briefs/0099-example.md", False),
    ("advisor", "../briefs/0099-example.md#chosen-design", False),
    ("planner", "https://github.com/example/app/pull/90", False),
    ("agent", "https://github.com/example/app/pull/90", False),
    ("unknown", "https://github.com/example/app/pull/90", False),
])
def test_advisor_record_provenance(tmp_path, monkeypatch, decider, source, allowed):
    monkeypatch.setattr(f"{__name__}.ROOT", tmp_path)
    folder = tmp_path / "docs/decisions"
    folder.mkdir(parents=True)
    briefs = tmp_path / "docs/briefs"
    briefs.mkdir()
    (briefs / "0099-example.md").write_text(
        "### Owner decisions\n\n### Advisor decisions\n\n### Chosen design\n", encoding="utf-8",
    )
    (folder / "0099-example.md").write_text(
        "Decision: Use local evidence\nReason: Reversible\nDate: 2026-12-21\n"
        f"Decided by: {decider}\nSource: [decision source]({source})\n", encoding="utf-8",
    )
    if allowed:
        test_decision_records_have_fields_and_sources()
    else:
        with pytest.raises(AssertionError):
            test_decision_records_have_fields_and_sources()
