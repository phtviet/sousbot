import json
from pathlib import Path

import pytest

from conftest import make_shim
from sousbot.cli import main, build_parser


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".git").mkdir()
    (root / "AGENTS.md").write_text("map-issue: 99\n## sousbot\nmap-issue: 7\n")
    folder = root / ".sousbot/planner/checkpoints/01-plan"
    folder.mkdir(parents=True)
    path = folder / "checkpoint.md"
    path.write_text("Approve #8 and #9, also #8.\n\n## Planner verdict\nProceed.\n")
    monkeypatch.chdir(root)
    return path


@pytest.fixture
def review_gh(tmp_path, fake_bin, monkeypatch):
    script = tmp_path / "review_gh.py"
    script.write_text('''import json, os, sys
from pathlib import Path
args = sys.argv[1:]
path = args[args.index("GET") + 1]
with open(os.environ["REVIEW_GH_LOG"], "a") as f: f.write(path + "\\n")
number = int(path.split("/")[4])
if str(number) == os.environ.get("REVIEW_GH_FAIL"):
    sys.stderr.write("HTTP 404")
    sys.exit(1)
if path.endswith("comments") or path.endswith("reviews"):
    page = next((v for v in args if v.startswith("page=")), "page=1")
    indexes = range(100) if page == "page=1" else [100]
    print(json.dumps([{"body": path + " comment " + str(i), "user": {"login": "reviewer"}, "created_at": "2026-12-01"} for i in indexes] if page in ("page=1", "page=2") else []))
else:
    item = {"title": "Plan", "body": "Body " + str(number), "user": {"login": "planner"}, "created_at": "2026-12-01"}
    if number == 9: item["pull_request"] = {}
    print(json.dumps(item))
''')
    make_shim(fake_bin, "gh", script)
    log = tmp_path / "review-gh.log"
    monkeypatch.setenv("REVIEW_GH_LOG", str(log))
    monkeypatch.setenv("SOUSBOT_REPO", "example/app")
    return log


def invoke(path, *args):
    with pytest.raises(SystemExit) as exc:
        main(["review", str(path), *args])
    return exc.value.code


def report(priorities=()):
    return {"findings": [{"priority": p, "title": "Check scope", "body": "Evidence: quoted checkpoint text.",
                          "file": "checkpoint.md", "line": 1} for p in priorities]}


@pytest.mark.parametrize("text", [None, "No verdict", "## Planner verdict\n\n## Next\nProceed", "## Planner verdict\n   \n",
                                  "```md\n## Planner verdict\nProceed\n```", "## Planner verdict\n<!-- pending -->",
                                  "## Planner verdict\n<!--\n## Example\n-->",
                                  "<!--\n## Planner verdict\n-->\nProceed."])
def test_refuses_before_external_calls(checkpoint, review_gh, fake_codex, text, capsys):
    if text is None:
        checkpoint.unlink()
    else:
        checkpoint.write_text(text)
    assert invoke(checkpoint) == 2
    assert not review_gh.exists() and fake_codex.calls() == []
    output = capsys.readouterr().out
    assert "missing checkpoint file" in output if text is None else "Planner verdict" in output


@pytest.mark.parametrize("text", [
    "<!--\n## Planner verdict\n-->\nProceed.\n",
    "```markdown\n## Planner verdict\nProceed\n````\n",
    "```markdown\n## Planner verdict\nProceed\n",
    "~~~markdown\n## Planner verdict\nProceed\n~~~\n",
    "Example checkpoint:\n\n```markdown\n## Planner verdict\n```\n",
    "## Planner verdict\n```markdown\nProceed\n````\n",
    "## Planner verdict\n~~~\nProceed\n",
], ids=["commented-heading", "longer-closing-fence", "unclosed-fence",
        "tilde-fence", "quoted-heading-only", "fenced-content", "unclosed-content"])
def test_refuses_hidden_verdict(checkpoint, review_gh, fake_codex, text):
    checkpoint.write_text(text)
    assert invoke(checkpoint) == 2
    assert not review_gh.exists()
    assert fake_codex.calls() == []


@pytest.mark.parametrize("text,expected", [
    ("## Planner verdict\nProceed.\n", True),
    ("```\n## Planner verdict\nExample\n````\n## Planner verdict\nProceed.", True),
    ("~~~~\n~~~\n## Planner verdict\nExample\n~~~~\n", False),
    ("```\n~~~\n## Planner verdict\nExample\n```\n", False),
    ("## Planner verdict\n```\n## Example\n```\nProceed.", True),
    ("## Planner verdict\n<!--\npending\n-->\nProceed.", True),
    ("## Planner verdict\n## Next\nProceed.", False),
    ("## Planner verdict\n# Next\nProceed.", False),
])
def test_verdict_section_boundaries(text, expected):
    from sousbot.review import has_verdict

    assert has_verdict(text) is expected


def test_prepare_copies_map_citations_and_all_comments(checkpoint, review_gh, fake_codex, capsys):
    assert invoke(checkpoint, "--prepare-only") == 0
    output = capsys.readouterr().out
    for n in (7, 8, 9):
        copy = checkpoint.with_name(f"issue-{n}.md")
        text = copy.read_text()
        assert f"Body {n}" in text and "reviewer" in text and "planner" in text
        assert "2026-12-01" in text and f"issues/{n}/comments comment 100" in text
        assert str(copy) in output
    assert "pulls/9/comments comment 100" in checkpoint.with_name("issue-9.md").read_text()
    assert "pulls/9/reviews comment 100" in checkpoint.with_name("issue-9.md").read_text()
    assert fake_codex.calls() == []


def test_fetch_failure_names_issue_and_stops(checkpoint, review_gh, fake_codex, monkeypatch, capsys):
    monkeypatch.setenv("REVIEW_GH_FAIL", "8")
    assert invoke(checkpoint) != 0
    assert "#8" in capsys.readouterr().out
    assert fake_codex.calls() == []


@pytest.mark.parametrize("filename", ["review-codex.json", "review-codex.md"])
def test_existing_report_is_unchanged(checkpoint, review_gh, fake_codex, filename):
    saved = checkpoint.with_name(filename)
    saved.write_text("Original")
    assert invoke(checkpoint) == 2
    assert saved.read_text() == "Original"
    assert not review_gh.exists() and fake_codex.calls() == []


@pytest.mark.parametrize("priorities", [[], ["P0", "P1", "P1", "P2", "P3"]])
def test_valid_review_uses_read_only_worker(checkpoint, review_gh, fake_codex, capsys, priorities, monkeypatch):
    from sousbot.worker import CodexWorker

    run = CodexWorker.run

    def capture_timeout(self, request):
        assert request.timeout_s == 540
        return run(self, request)

    monkeypatch.setattr(CodexWorker, "run", capture_timeout)
    data = report(priorities)
    fake_codex.set({"reviewer": [{"raw_output": json.dumps(data)}]})
    assert invoke(checkpoint) == 0
    (call,) = fake_codex.calls()
    argv = call["argv"]
    assert argv[argv.index("--sandbox") + 1] == "read-only"
    assert "workspace-write" not in argv
    assert "sandbox_workspace_write.network_access=false" in argv
    assert "model_reasoning_effort=high" in argv
    assert Path(argv[argv.index("--cd") + 1]) == checkpoint.parents[4]
    assert Path(argv[argv.index("--output-schema") + 1]).name == "plan-review.v1.json"
    for phrase in ("AGENTS.md", "VISION.md", "docs/decisions/", "docs/brief-review.md",
                   "real external things", "edit nothing", "anything else under .sousbot/"):
        assert phrase in call["prompt"]
    assert json.loads(checkpoint.with_name("review-codex.json").read_text()) == data
    markdown = checkpoint.with_name("review-codex.md")
    assert markdown.is_file()
    if priorities:
        assert "P1: Check scope" in markdown.read_text() and "checkpoint.md:1" in markdown.read_text()
    assert not (checkpoint.parents[3] / "runs").exists()
    expected = f"Codex review: {len(priorities)} findings (" + ", ".join(f"{p} {priorities.count(p)}" for p in ("P0", "P1", "P2", "P3")) + f"): {markdown}\n"
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize("response,options", [
    ({"exit_code": 3, "raw_output": json.dumps(report())}, []),
    ({"sleep": 30}, ["--timeout", "0.2"]),
    ({"raw_output": "not json"}, []),
    ({"raw_output": json.dumps({"findings": [{"priority": "P9"}]})}, []),
    ({"raw_output": json.dumps(report(["P1"]) | {"extra": True})}, []),
])
def test_failed_review_keeps_logs_without_reports(checkpoint, review_gh, fake_codex, capsys, response, options):
    fake_codex.set({"reviewer": [response]})
    assert invoke(checkpoint, *options) != 0
    assert not checkpoint.with_name("review-codex.json").exists()
    assert not checkpoint.with_name("review-codex.md").exists()
    assert checkpoint.with_name("review-codex.events.jsonl").exists()
    assert checkpoint.with_name("review-codex.stderr.log").exists()
    output = capsys.readouterr().out
    assert "no findings" not in output.lower() and "Codex review:" not in output


def test_default_timeout():
    assert build_parser().parse_args(["review", "checkpoint.md"]).timeout == 540
