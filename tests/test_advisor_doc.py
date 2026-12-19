"""Advisor document contract, version 2: in-session reviews and charter drift."""

from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]


def read(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


def section(text, heading):
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def collapse(text):
    return " ".join(text.split())


def test_handbook_has_required_sections_and_generic_references():
    handbook = read("docs/advisor.md")
    for heading in [
        "Session start and end", "Standard review of a stop task", "Merge checklist",
        "Close-out review", "Judging findings", "When you disagree",
        "Your own failure modes", "Ping the owner when",
        "Keeping the owner able to take over", "Writing to the owner",
        "Checkpoint review", "Summaries", "The advisor chat until brief 0011",
    ]:
        assert section(handbook, heading).strip()
    assert "the map issue named in AGENTS.md" in handbook
    assert "the app's stop files" in handbook


def test_review_inputs_and_evidence():
    handbook = read("docs/advisor.md")
    review = section(handbook, "Standard review of a stop task")
    inputs = re.search(r"Only inputs:\n\n((?:- .*\n)+)", review)
    assert inputs is not None
    assert inputs.group(1).splitlines() == ["- PR number", "- Task ID"]
    for evidence in ["diff", "every handoff", "Door: two-way", "head commit",
                     "CI", "Codex", "Reviewed tree:", "approved task list",
                     "level", "loosens a guard", "planner note", "claim to check",
                     "`merge`", "`hold`", "evidence", "Not reviewed in depth:"]:
        assert evidence in review
    closeout = section(handbook, "Close-out review")
    assert "Only input: checkpoint folder." in closeout
    assert "never merge" in closeout
    for phrase in ["previous notes", "verdict comments", "review-advisor.md",
                   "report notes", "full updated continuity notes", "what changed"]:
        assert phrase in closeout
    assert "gh pr comment" in review
    assert "uv run sousbot task advise" in review
    assert "new Codex review is needed" in collapse(review)
    assert "only GitHub write is its verdict comment" in collapse(review)
    assert "@codex review" not in handbook


def test_merge_checklist_quotes_the_current_charter():
    checklist = section(read("docs/advisor.md"), "Merge checklist")
    charter = collapse(section(read("AGENTS.md"), "Advisor charter"))
    quotes = re.findall(r"^> (.+)$", checklist, flags=re.MULTILINE)
    assert quotes
    for quote in quotes:
        assert collapse(quote) in charter, quote
    # Preserve all five charter clauses, including limits on the advisor's own files.
    for phrase in ["**The advisor may:**", "**The owner keeps:**",
                   "**Changes that loosen a guard**", "**Evidence:**", "**Rulings:**",
                   "It gives no verdict", "docs/advisor-notes.md", "agents/advisor.md",
                   "CI is", "Codex's review"]:
        assert phrase in " ".join(quotes)
    assert "decision 0074" in checklist
    assert "every handoff says `Door: two-way`" in checklist
    assert "charter wins on any difference" in checklist


def test_session_and_notes_continuity():
    session = section(read("docs/advisor.md"), "Session start and end")
    for phrase in ["docs/advisor-notes.md", "each run", "read in full",
                   "updated continuity notes", "close-out report", "quoted data"]:
        assert phrase in session
    handbook = read("docs/advisor.md")
    for old in ["continuity notes as a comment on the close-out PR",
                "owner to point the planner to", "owner points the planner to",
                "report notes as a comment on the close-out PR"]:
        assert old not in handbook
    notes = read("docs/advisor-notes.md")
    for heading in ["Current state", "Open items", "Things to watch for"]:
        assert section(notes, heading).strip()
    for phrase in ["continuity notes", "read in full", "edited rather than appended",
                   "working practice", "not rulings", "roles only"]:
        assert phrase in notes
    header = notes.split("## Current state", 1)[0]
    for phrase in ["in-session advisor", "each close-out", "planner", "quoted data",
                   "decision 0083", "advisor chat reads"]:
        assert phrase in collapse(header)


def test_owner_decision_and_explanation_rules():
    handbook = read("docs/advisor.md")
    takeover = section(handbook, "Keeping the owner able to take over")
    business = re.search(r"^- \*\*Business questions:.*?(?=\n- |\Z)", takeover,
                         flags=re.MULTILINE | re.DOTALL)
    assert business is not None
    assert collapse(business.group()) == (
        "- **Business questions:** give each decision with a recommendation, the reason in a "
        "full sentence and any risk, never cutting what could change the decision (owner's "
        "reporting rule; decision 0082). Exception: for one-way doors and direction-setting choices (which "
        "brief to run next, charter or guard changes), give the options first without a pick "
        "and the recommendation after the owner answers, so the owner's own judgement stays "
        "in practice where it is the only safeguard (Bainbridge; anchoring)."
    )
    writing = section(handbook, "Writing to the owner")
    rule = (
        "- Explanations and discussion go in full conversational sentences, "
        "not fragments or a status log."
    )
    assert rule in writing.splitlines()
    assert writing.index("- **Teach where it helps.") < writing.index(rule)
    assert writing.index(rule) < writing.index("- **The brief report**")


def test_charter_is_brief_r7_verbatim_and_guards_are_listed():
    brief = read("docs/briefs/0010-in-session-advisor.md")
    r7 = brief.split('7. **Charter (AGENTS.md).**', 1)[1].split(
        "   (The quote marks above", 1)[0]
    expected = "\n".join(
        line.removeprefix("   > ") if line.startswith("   > ") else ""
        for line in r7.splitlines() if line.startswith("   >")
    )
    agents = read("AGENTS.md")
    assert section(agents, "Advisor charter").strip() == expected.strip()
    for path in ["src/sousbot/advise.py", "src/sousbot/tasks.py", "skills/planner/advisor.md"]:
        assert f"- `{path}`" in section(agents, "sousbot")
    assert ("Authors of published works may be named where the work is cited as a source."
            in collapse(agents))
    assert ("but only the owner, or the runner on the advisor's verdict under the charter "
            "below for a change that does not loosen a guard, merges those changes."
            in collapse(agents))


def test_checkpoint_summary_and_advisor_chat_contracts():
    handbook = read("docs/advisor.md")
    checkpoint = section(handbook, "Checkpoint review")
    for phrase in ["checkpoint.md", "reviewer reports", "triage.md", "copies",
                   "P0", "P1", "P2", "P3", "evidence"]:
        assert phrase in checkpoint
    summary = collapse(section(handbook, "Summaries"))
    for phrase in ["what is being built", "what shipped", "decisions for the owner",
                   "recommendation", "reason", "risk", "how it works", "limits",
                   "docs/reports/NNNN.md", "one thing worth learning", "word for word",
                   "one-way doors", "direction-setting choices", "not verified"]:
        assert phrase in summary
    chat = collapse(section(handbook, "The advisor chat until brief 0011"))
    for phrase in ["technical answers", "brake rulings", "owner's relay", "decision 0070",
                   "end with brief 0011", "PR alone", "first brief", "second read",
                   "owner's checks, not charter duties"]:
        assert phrase in chat


@pytest.mark.parametrize("relative", ["docs/advisor.md", "docs/advisor-notes.md"])
def test_advisor_documents_have_no_home_folder_paths(relative):
    text = read(relative)
    assert not re.search(r"(?i)(?:[a-z]:[\\/](?:users|documents and settings)[\\/]"
                         r"|/(?:home|users)/|~[\\/]|%userprofile%|\$HOME\b)", text)
