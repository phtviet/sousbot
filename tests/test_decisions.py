"""Check the planning memory's format, provenance and glossary coverage."""

from datetime import date
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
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
        assert fields["Decided by"] in {"owner", "agent default"}, path
        sources = links(fields["Source"], path.parent)
        if fields["Decided by"] == "owner":
            assert "Owner decisions" in fields["Source"], path
            assert any(re.fullmatch(r"../briefs/000[123]-[a-z-]+\.md#owner-decisions", s)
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
