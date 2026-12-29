"""Advisor document contract, version 5: continuity notes are checked for structure."""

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
        "Checkpoint review", "Summaries", "Owner reviews", "Build questions", "Brakes",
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
    clauses = re.findall(r"(?:^| )- (\*\*.*?)(?= - \*\*|$)", charter)
    assert [collapse(quote) for quote in quotes] == clauses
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


# Any file the advisor rewrites at each close-out is tested for structure only.
def assert_notes_structure(notes):
    assert re.search(r"<!--\s*Version:\s*\d+\b.*?-->", notes, flags=re.DOTALL)
    for heading in ["Current state", "Open items", "Things to watch for"]:
        assert f"## {heading}" in notes.splitlines()
        assert section(notes, heading).strip()


REWRITTEN_NOTES = """# Fresh working notes

<!-- Version: 42 -->

A different introduction.

## Current state

A different account of progress.

## Open items

A different pending question.

## Things to watch for

A different caution for the next run.
"""


def test_current_notes_have_required_structure():
    assert (ROOT / "docs/advisor-notes.md").is_file()
    assert_notes_structure(read("docs/advisor-notes.md"))


def test_notes_allow_every_sentence_to_be_replaced():
    assert_notes_structure(REWRITTEN_NOTES)


@pytest.mark.parametrize("heading", ["Current state", "Open items", "Things to watch for"])
def test_notes_require_each_heading(heading):
    notes = REWRITTEN_NOTES.replace(f"## {heading}\n", "")
    with pytest.raises(AssertionError):
        assert_notes_structure(notes)


@pytest.mark.parametrize("heading", ["Current state", "Open items", "Things to watch for"])
def test_notes_require_text_under_each_heading(heading):
    body = section(REWRITTEN_NOTES, heading)
    notes = REWRITTEN_NOTES.replace(body, "\n")
    with pytest.raises(AssertionError):
        assert_notes_structure(notes)


def test_notes_require_a_version_marker():
    notes = REWRITTEN_NOTES.replace("<!-- Version: 42 -->", "")
    assert "Version:" not in notes
    with pytest.raises(AssertionError):
        assert_notes_structure(notes)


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


def test_charter_has_brief_0011_powers_and_guards_are_listed():
    agents = read("AGENTS.md")
    charter = collapse(section(agents, "Advisor charter"))
    for phrase in ["decide TECHNICAL interview questions in its checkpoint review",
                   "decide reversible TECHNICAL build questions",
                   "under the limits in the owner decisions",
                   "recommend on brakes other than a secret brake",
                   "review stop tasks the owner merges", "carve-out",
                   "what the advisor may do, read or write", "its inputs",
                   "a merge rule it acts under", "a check on the advisor's decisions",
                   "no merge recommendation", "no advisor review",
                   "It keeps `docs/advisor-notes.md`.",
                   "durable decisions become decision records only through a planning or "
                   "change-course docs PR, as `Decided by: advisor`"]:
        assert phrase in charter, phrase
    for path in ["AGENTS.md", "docs/advisor.md"]:
        text = collapse(read(path))
        for old in ["answers reach the planner only through the owner",
                    "records a relayed ruling", "the advisor chat reads them",
                    "keeps answering TECHNICAL questions and ruling on brakes until brief 0011",
                    "Decided by: agent default", "The advisor chat until brief 0011"]:
            assert old not in text
    for path in ["src/sousbot/advise.py", "src/sousbot/tasks.py", "skills/planner/advisor.md"]:
        assert f"- `{path}`" in section(agents, "sousbot")
    assert ("Authors of published works may be named where the work is cited as a source."
            in collapse(agents))
    assert ("but only the owner, or the runner on the advisor's verdict under the charter "
            "below for a change that does not loosen a guard, merges those changes."
            in collapse(agents))


def test_checkpoint_summary_and_decision_contracts():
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
    checkpoint = collapse(checkpoint)
    for phrase in ["each TECHNICAL interview question", "decision with its reason and rejected option",
                   "one recommendation on each BUSINESS question that takes one",
                   "BUSINESS when unsure", "guard, charter and one-way questions to the owner"]:
        assert phrase in checkpoint, phrase
    assert ("approval summary lists what still needs the owner, then each advisor decision "
            "with its reason and rejected option" in summary)


def test_new_review_modes_and_model_switch_routes():
    handbook = read("docs/advisor.md")
    owner = collapse(section(handbook, "Owner reviews"))
    for phrase in ["findings, what the owner should read, then a merge recommendation",
                   "carve-out", "no merge recommendation", "posts nothing",
                   "never runs `sousbot task advise`", "no advisor review"]:
        assert phrase in owner, phrase
    build = collapse(section(handbook, "Build questions"))
    for phrase in [".sousbot/planner/build-questions/<task>-q<n>/", "state.json",
                   "Read, Grep and Glob only", "running no command there",
                   "never reads `.sousbot/planner/planner-views/` or any other planner file",
                   "reason and rejected option", "accept or defer", "BUSINESS when unsure"]:
        assert phrase in build, phrase
    brakes = collapse(section(handbook, "Brakes"))
    for phrase in ["one recommendation", "runner allows", "owner decides",
                   "decides nothing", "`secret`", "Refuse"]:
        assert phrase in brakes, phrase


@pytest.mark.parametrize("relative", ["docs/advisor.md", "docs/advisor-notes.md"])
def test_advisor_documents_have_no_home_folder_paths(relative):
    text = read(relative)
    assert not re.search(r"(?i)(?:[a-z]:[\\/](?:users|documents and settings)[\\/]"
                         r"|/(?:home|users)/|~[\\/]|%userprofile%|\$HOME\b)", text)
