"""Guard against honest drift between text and code, not deliberate evasion.

A later miss is rated P2 or lower and recorded, not fixed in this task.
All commands are parsed only; decision validation uses fake run state.
"""

import json
import re
import shlex
from pathlib import Path

import pytest

from sousbot.cli import build_parser
from sousbot.engine import DecisionError, _decision_changes
from sousbot.review import PROMPT


ROOT = Path(__file__).resolve().parents[1]


def test_plan_review_prompt_uses_decision_0082():
    assert "BUSINESS questions following decision 0082" in " ".join(PROMPT.split())


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def markdown_code(text):
    """Yield single-backtick spans and individual fenced code lines."""
    fence = None
    prose = []
    for line in text.splitlines(keepends=True):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker[1]
            if fence is None:
                yield from re.findall(r"(?<!`)`([^`]+)`(?!`)", "".join(prose))
                prose = []
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence:
            yield line.strip()
        else:
            prose.append(line)
    yield from re.findall(r"(?<!`)`([^`]+)`(?!`)", "".join(prose))


def uvx_sousbot(code):
    return re.match(r'''^uvx --from (?:"[^"]*"|'[^']*'|\S+) sousbot(?: |$)''', code)


def named_commands(text, *, uvx=False):
    # Prohibitions and the first-merge confirmation name commands, not invocations.
    # Keep actual run examples subject to the parser, including incomplete ones.
    text = re.sub(r"(never runs|Before the first) `([^`]+)`", r"\1 \2", text)
    for code in markdown_code(text):
        if code.startswith(("sousbot ", "uv run sousbot ")):
            yield code
        elif uvx and uvx_sousbot(code):
            yield code


def assert_commands_parse(path, commands):
    parser = build_parser()
    for command in commands:
        sample = re.sub(r"<[^>]+>|\$\{[^}]+\}", "sample", command)
        try:
            args = shlex.split(sample)
            if args[:3] == ["uv", "run", "sousbot"]:
                args = args[2:]
            elif args[:2] == ["uvx", "--from"]:
                args = args[3:]
            assert args[0] == "sousbot"
            try:
                parser.parse_args(args[1:])
            except SystemExit as exc:
                assert exc.code == 0, f"parser exited {exc.code}"
        except (AssertionError, ValueError) as exc:
            raise AssertionError(f"{path}: {command}: {exc}") from exc


@pytest.mark.parametrize("broken", [
    "`sousbot unknown-contract-command`",
    "```sh\nuv run sousbot task wait <id> --unknown-contract-flag\n```",
    '`uvx --from "${PLUGIN_ROOT}" sousbot setup --unknown-contract-flag`',
])
def test_named_commands_parse(broken):
    with pytest.raises(AssertionError, match=r"sample\.md: .*sousbot"):
        assert_commands_parse("sample.md", named_commands(broken, uvx=True))
    assert_command_extraction_samples()
    paths = sorted((ROOT / "skills").rglob("*.md")) + sorted((ROOT / "commands").glob("*.md"))
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        commands = list(named_commands(read(relative), uvx=relative.startswith("commands/")))
        assert_commands_parse(relative, commands)
    hooks = json.loads(read("hooks/hooks.json"))

    def hook_commands(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "command" and isinstance(item, str) and uvx_sousbot(item):
                    yield item
                else:
                    yield from hook_commands(item)
        elif isinstance(value, list):
            for item in value:
                yield from hook_commands(item)

    commands = list(hook_commands(hooks))
    assert commands, "hooks/hooks.json: no uvx commands found"
    assert_commands_parse("hooks/hooks.json", commands)


def assert_command_extraction_samples():
    text = '''Prose sousbot unknown is not a named command.
`sousbot --version` and `uv run sousbot --version`
`sousbot task decide <id>
<decision-file>`
```sh
sousbot review <checkpoint.md> --prepare-only
uv run sousbot task wait <id> --timeout 540 --json
```
~~~shell
uvx --from "${PLUGIN_ROOT}" sousbot setup --plugin-root "${PLUGIN_ROOT}"
~~~
`uvx --from <plugin-path> sousbot hook secrets`
`uvx --from <plugin-path> other-tool ignored`
'''
    commands = list(named_commands(text, uvx=True))
    assert commands == [
        "sousbot --version", "uv run sousbot --version",
        "sousbot task decide <id>\n<decision-file>",
        "sousbot review <checkpoint.md> --prepare-only",
        "uv run sousbot task wait <id> --timeout 540 --json",
        'uvx --from "${PLUGIN_ROOT}" sousbot setup --plugin-root "${PLUGIN_ROOT}"',
        "uvx --from <plugin-path> sousbot hook secrets",
    ]
    assert list(named_commands(text)) == commands[:5]
    # These paths do not exist. Calling a handler instead of just parsing would fail.
    assert_commands_parse("sample.md", commands)


# Each row pairs the skill's instructions with the JSON shape they describe.
DECISIONS = [
    ("accept", ["For triage use accept"], {"decision": "accept"}, "triage", "push"),
    ("finding fix", ["fix with finding indexes"],
     {"decision": "fix", "findings": [0]}, "triage", "fix"),
    ("retry", ["for a stall/ruling use retry", "with a non-empty ruling"],
     {"decision": "retry", "ruling": "Try the local check again."}, "ruling", "review"),
    ("stop", ["or stop, with a reason"],
     {"decision": "stop", "reason": "Scope needs a decision."}, "ruling", None),
    ("owner without pick", ["owner decision with question", "at least two options",
                              "Apply decision 0082 to BUSINESS questions"],
     {"decision": "owner", "question": "Which scope?", "options": ["Small", "Large"]},
     "ruling", None),
    ("owner with pick", ["owner decision with question", "at least two options",
                           "Recommend for TECHNICAL questions"],
     {"decision": "owner", "question": "Which approach?", "options": ["Local", "Remote"],
      "recommended": "Local"}, "ruling", None),
    ("owner fix", ['`"decision": "fix"`', "non-empty `changes` list",
                   "non-empty `title` and `body`", "`ruling`"],
     {"decision": "fix", "changes": [{"title": "Adjust output", "body": "Explain the result."}],
      "ruling": "Owner requested an in-scope change."}, "owner_fix", "fix"),
    ("owner fix location", ['`"decision": "fix"`', "`changes` list"],
     {"decision": "fix", "changes": [{"title": "Adjust output", "body": "Explain the result.",
                                         "file": "src/example.py", "line": 7}],
      "ruling": "Owner requested an in-scope change."}, "owner_fix", "fix"),
]


def assert_shape_named(text, name, phrases):
    body = " ".join(text.split())
    for phrase in phrases:
        assert phrase in body, f"skills/planner/SKILL.md: {name}: missing {phrase!r}"


@pytest.mark.parametrize("name,phrases,decision,need,step", DECISIONS, ids=[r[0] for r in DECISIONS])
def test_planner_decision_shapes(name, phrases, decision, need, step):
    state = {
        "status": "stopped" if need == "owner_fix" else "needs_planner",
        "step": "pr_open" if need == "owner_fix" else "review",
        "brake": None, "fix_round": 0, "last_recheck": {"verified": "yes"},
        "needs": {"kind": need, "step": "review", "findings": [{"title": "Adjust output"}]},
    }
    # This deliberately refused owner shape proves the real validator is consulted.
    bad = {"decision": "owner", "question": "Which scope?", "options": ["Only one"]}
    with pytest.raises(DecisionError):
        _decision_changes(state, "t1", bad)
    text = read("skills/planner/SKILL.md")
    with pytest.raises(AssertionError, match="missing"):
        assert_shape_named(text.replace(phrases[0], "removed"), name, phrases)
    assert_shape_named(text, name, phrases)
    result = _decision_changes(state, "t1", decision)
    if step:
        assert result["step"] == step
    assert result["status"] == ("stopped" if name == "stop" else
                                "needs_planner" if decision["decision"] == "owner" else "running")


BUSINESS_RULES = [
    ("decision 0082", "decision 0082", "recommendation"),
    ("reason in a full sentence", "reason in a full sentence", "any risk"),
    ("never cutting what could change the decision", "never cutting what could change the decision",
     "recommendation"),
    ("one-way doors and direction-setting choices", "one-way doors and direction-setting choices",
     "options first without a pick"),
    ("recommendation after the owner answers", "recommendation after the owner answers",
     "which brief to run next, charter or guard changes"),
    ("Suggestion mode", "Suggestion mode", "options first without a pick"),
    ("the size check keeps its pick", "the size check keeps its pick", "which option"),
    ("when asked", 'When the owner asks "what would you pick?", answer at once.', "answer at once"),
]


def assert_allowed_pick(checklist, interview, checklist_phrase, skill_phrase, permission):
    item = re.search(r"(?ms)^7\. (.*?)(?=^8\. )", checklist)
    assert item and checklist_phrase in " ".join(item[1].split()), checklist_phrase
    questions = interview.split("## Questions", 1)[1].split("## Memory", 1)[0]
    body = " ".join(questions.split())
    assert skill_phrase in body and permission in body, f"interview allowed pick: {skill_phrase}"


@pytest.mark.parametrize("checklist_phrase,skill_phrase,permission", BUSINESS_RULES)
def test_checklist_and_interview_follow_decision_0082(checklist_phrase, skill_phrase, permission):
    checklist = read("docs/brief-review.md")
    interview = read("skills/interview/SKILL.md")
    assert_allowed_pick(checklist, interview, checklist_phrase, skill_phrase, permission)

    def remove_phrase(text, phrase):
        return re.sub(re.escape(phrase).replace(r"\ ", r"\s+"), "removed", text)

    with pytest.raises(AssertionError, match="interview allowed pick"):
        assert_allowed_pick(checklist, remove_phrase(interview, skill_phrase),
                            checklist_phrase, skill_phrase, permission)
    with pytest.raises(AssertionError, match="interview allowed pick"):
        assert_allowed_pick(checklist, remove_phrase(interview, permission),
                            checklist_phrase, skill_phrase, permission)
    with pytest.raises(AssertionError, match=re.escape(checklist_phrase)):
        assert_allowed_pick(remove_phrase(checklist, checklist_phrase), interview,
                            checklist_phrase, skill_phrase, permission)


def test_advisor_flow_commands_match_cli():
    commands = list(named_commands(read("skills/planner/advisor.md")))
    assert "sousbot task advisor-merge <id>" in commands
    assert "sousbot task advisor-void <id> --head <sha> --reason <the warning>" in commands
    assert_commands_parse("skills/planner/advisor.md", commands)


def test_advisor_command_references_are_not_invocations():
    references = ("The planner never runs `sousbot task advise`. "
                  "Before the first `sousbot task advisor-merge` of each brief, wait.")
    assert list(named_commands(references)) == []
    for command in ("sousbot task advisor-merge", "sousbot task advisor-void",
                    "sousbot task advise"):
        with pytest.raises(AssertionError, match="parser exited 2"):
            assert_commands_parse("sample.md", named_commands(f"Run `{command}`."))


def test_build_question_commands_and_advisor_routing():
    path = "skills/planner/build-questions.md"
    body = read(path)
    commands = list(named_commands(body))
    assert "sousbot task planner-view <task> <view-file>" in commands
    assert "sousbot task decide <id> <decision-file>" in commands
    assert_commands_parse(path, commands)
    normalized = " ".join(body.split())
    for phrase in ("Decided by: advisor", "planning or change-course docs PR",
                   "Source:", "Advisor decisions", "advisor's recommendation",
                   "recommendation only", "owner decides", "never start the advisor"):
        assert phrase in normalized, phrase
