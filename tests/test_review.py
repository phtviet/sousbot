import getpass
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
                   "real external things", "edit nothing", "anything else under .sousbot/",
                   "Check each entry", "Advisor decisions", "by name"):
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


@pytest.mark.parametrize("time", ["Try again later.", "Try again at Dec 30th, 2027 4:15 AM."])
def test_review_names_limit_without_waiting(checkpoint, review_gh, fake_codex, capsys, time, monkeypatch):
    from sousbot.worker import CodexWorker
    def fast_init(self):
        self.executable = "codex"
        self.poll_seconds = 0
    monkeypatch.setattr(CodexWorker, "__init__", fast_init)
    message = "Quota exceeded " + time
    fake_codex.set({"reviewer": [{"exit_code": 1, "events": [
        {"type": "turn.failed", "error": {"message": message}}]}]})
    assert invoke(checkpoint) == 1
    output = capsys.readouterr().out
    assert "usage limit" in output and message in output
    assert "waiting" not in output
    assert len(fake_codex.calls()) == 1


@pytest.mark.parametrize("prepare_only", [False, True])
def test_checkpoint_copies_named_files_and_scrubbed_run(
    checkpoint, review_gh, fake_codex, monkeypatch, prepare_only,
):
    root = checkpoint.parents[4]
    briefs = root / "docs/briefs"
    briefs.mkdir(parents=True)
    (briefs / "example.md").write_text("# Example brief\n", encoding="utf-8")
    (briefs / "example-tasks.json").write_text('{"tasks": []}\n', encoding="utf-8")
    run = root / ".sousbot/runs/example"
    run.mkdir(parents=True)
    home = root / "example-home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    log = json.dumps({"path": str(home / "workers"), "type": "worker_run", "text": f"/{getpass.getuser()}/tmp"}) + "\n"
    (run / "run-log.jsonl").write_text(log, encoding="utf-8")
    task = {"level": "stop", "base_sha": "base-sha", "round_bases": {"1": "round-sha"},
            "fix_round": 1, "pr": {"number": 23}, "reviewed_commit": "reviewed-sha",
            "reviewed_tree": "reviewed-tree", "pushed_sha": "pushed-sha"}
    # An extra round key exercises home removal in the excerpt as well as the log.
    task["round_bases"][str(home / "round")] = "other-round-sha"
    (run / "state.json").write_text(
        json.dumps({"tasks": {"t01-example": task, "t02-pending": {"level": "go"}}}),
        encoding="utf-8",
    )
    checkpoint.write_text(
        "Brief: docs/briefs/example.md\nTasks: docs/briefs/example-tasks.json\n"
        "Run: .sousbot/runs/example\n\n## Planner verdict\nProceed.\n", encoding="utf-8",
    )
    fake_codex.set({"reviewer": [{"raw_output": json.dumps(report())}]})
    assert invoke(checkpoint, *(["--prepare-only"] if prepare_only else [])) == 0
    assert checkpoint.with_name("example.md").read_bytes() == (briefs / "example.md").read_bytes()
    assert checkpoint.with_name("example-tasks.json").read_bytes() == (briefs / "example-tasks.json").read_bytes()
    copied_log = checkpoint.with_name("run-log.jsonl").read_text(encoding="utf-8")
    assert json.loads(copied_log)["path"].startswith("~")
    assert json.loads(copied_log)["text"] == f"/{getpass.getuser()}/tmp"
    excerpt = checkpoint.with_name("state-excerpt.md").read_text(encoding="utf-8")
    for value in ("t01-example", "t02-pending", "stop", "go", "base-sha", "round-sha",
                  "fix_round", "23", "reviewed-sha", "reviewed-tree", "pushed-sha", "~"):
        assert value in excerpt
    for field, value in (("level", '"stop"'), ("base_sha", '"base-sha"'),
                         ("fix_round", "1"), ("pr", "23"),
                         ("reviewed_commit", '"reviewed-sha"'),
                         ("reviewed_tree", '"reviewed-tree"'), ("pushed_sha", '"pushed-sha"')):
        assert f"- {field}: {value}" in excerpt
    for content in (copied_log, excerpt):
        assert str(home) not in content
        assert str(home).replace("\\", "\\\\") not in content
    assert len(fake_codex.calls()) == (0 if prepare_only else 1)


@pytest.mark.parametrize("prepare_only", [False, True])
@pytest.mark.parametrize("label,named", [
    ("Brief", "docs/briefs/missing.md"),
    ("Tasks", "docs/briefs/missing.json"),
    ("Run", ".sousbot/runs/missing"),
    ("Brief", "/docs/briefs/absolute.md"),
    ("Tasks", "C:/docs/briefs/absolute.json"),
    ("Brief", "docs/briefs/../outside.md"),
    ("Run", ".sousbot/runs/../outside"),
    ("Brief", "docs/elsewhere.md"),
    ("Tasks", ".sousbot/runs/tasks.json"),
    ("Run", "docs/briefs/example"),
])
def test_named_path_refused_before_reviewer(
    checkpoint, review_gh, fake_codex, capsys, label, named, prepare_only,
):
    root = checkpoint.parents[4]
    if "absolute" in named:
        named = str(root / "docs/briefs/absolute.md")
    if "missing" not in named:
        source = root / named
        if label == "Run":
            source.mkdir(parents=True)
            (source / "state.json").write_text('{"tasks": {}}', encoding="utf-8")
            (source / "run-log.jsonl").write_text("", encoding="utf-8")
        else:
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("Existing evidence\n", encoding="utf-8")
    checkpoint.write_text(f"{label}: {named}\n## Planner verdict\nProceed.\n", encoding="utf-8")
    assert invoke(checkpoint, *(["--prepare-only"] if prepare_only else [])) != 0
    assert named in capsys.readouterr().out
    assert fake_codex.calls() == []
    assert not review_gh.exists()


@pytest.mark.parametrize("missing", ["state.json", "run-log.jsonl"])
def test_missing_run_evidence_refused(checkpoint, review_gh, fake_codex, capsys, missing):
    run = checkpoint.parents[4] / ".sousbot/runs/example"
    run.mkdir(parents=True)
    for filename, text in (("state.json", '{"tasks": {}}'), ("run-log.jsonl", "")):
        if filename != missing:
            (run / filename).write_text(text, encoding="utf-8")
    checkpoint.write_text("Run: .sousbot/runs/example\n## Planner verdict\nProceed.\n", encoding="utf-8")
    assert invoke(checkpoint) != 0
    output = capsys.readouterr().out
    assert ".sousbot/runs/example" in output and missing in output
    assert fake_codex.calls() == []


def test_brief_mentioned_only_in_prose_is_not_copied(checkpoint, review_gh, fake_codex):
    brief = checkpoint.parents[4] / "docs/briefs/example.md"
    brief.parent.mkdir(parents=True)
    brief.write_text("# Example\n", encoding="utf-8")
    checkpoint.write_text(
        "Read docs/briefs/example.md. Brief: docs/briefs/missing.md\n"
        "## Planner verdict\nProceed.\n", encoding="utf-8",
    )
    assert invoke(checkpoint, "--prepare-only") == 0
    assert not checkpoint.with_name("example.md").exists()


@pytest.mark.parametrize("prepare_only", [False, True])
@pytest.mark.parametrize("label,filename", [
    ("Brief", "checkpoint.md"), ("Brief", "Checkpoint.md"),
    ("Brief", "review-codex.md"), ("Brief", "REVIEW-other.log"),
    ("Brief", "issue-12.md"), ("Brief", "ISSUE-007.MD"),
    ("Brief", "triage"), ("Tasks", "Triage-notes.json"),
    ("Tasks", "run-log.jsonl"), ("Brief", "RUN-LOG.JSONL"),
    ("Tasks", "STATE-EXCERPT.MD"), ("Brief", ".REVIEW-CODEX.LOCK"),
])
def test_reserved_copy_names_refused_without_writes(
    checkpoint, review_gh, fake_codex, capsys, label, filename, prepare_only,
):
    root = checkpoint.parents[4]
    briefs = root / "docs/briefs"
    briefs.mkdir(parents=True)
    (briefs / "0012-safe.md").write_text("Safe evidence\n", encoding="utf-8")
    (briefs / filename).write_text("Reserved evidence\n", encoding="utf-8")
    named = f"docs/briefs/{filename}"
    checkpoint.write_text(
        f"Brief: docs/briefs/0012-safe.md\n{label}: {named}\n"
        "## Planner verdict\nProceed.\n", encoding="utf-8",
    )
    before = {p.name: p.read_bytes() for p in checkpoint.parent.iterdir()}
    assert invoke(checkpoint, *(["--prepare-only"] if prepare_only else [])) == 1
    assert capsys.readouterr().out == (
        f"review failed: refused checkpoint path: {named} (reserved name)\n"
    )
    assert {p.name: p.read_bytes() for p in checkpoint.parent.iterdir()} == before
    assert not review_gh.exists() and fake_codex.calls() == []


@pytest.mark.parametrize("filename", ["approval.md", "APPROVAL.MD"])
def test_checkpoint_own_name_reserved(checkpoint, review_gh, fake_codex, capsys, filename):
    checkpoint = checkpoint.rename(checkpoint.with_name("approval.md"))
    brief = checkpoint.parents[4] / "docs/briefs" / filename
    brief.parent.mkdir(parents=True)
    brief.write_text("Other content\n", encoding="utf-8")
    named = f"docs/briefs/{filename}"
    checkpoint.write_text(
        f"Brief: {named}\n## Planner verdict\nProceed.\n", encoding="utf-8",
    )
    before = checkpoint.read_bytes()
    assert invoke(checkpoint, "--prepare-only") == 1
    assert capsys.readouterr().out == (
        f"review failed: refused checkpoint path: {named} (reserved name)\n"
    )
    assert list(checkpoint.parent.iterdir()) == [checkpoint]
    assert checkpoint.read_bytes() == before
    assert not review_gh.exists() and fake_codex.calls() == []


@pytest.mark.parametrize("prepare_only", [False, True])
@pytest.mark.parametrize("kind,first,second", [
    ("Brief", "docs/briefs/one/shared.md", "docs/briefs/two/shared.md"),
    ("Tasks", "docs/briefs/one/shared.md", "docs/briefs/two/SHARED.MD"),
    ("Brief", "docs/briefs/one/shared.md", "docs/briefs/one/shared.md"),
    ("Run", ".sousbot/runs/one", ".sousbot/runs/two"),
    ("Run", ".sousbot/runs/one", ".sousbot/runs/one"),
])
def test_duplicate_copy_names_refused_without_writes(
    checkpoint, review_gh, fake_codex, capsys, kind, first, second, prepare_only,
):
    root = checkpoint.parents[4]
    for named in (first, second):
        source = root / named
        if kind == "Run":
            source.mkdir(parents=True, exist_ok=True)
            (source / "run-log.jsonl").write_text("", encoding="utf-8")
            (source / "state.json").write_text('{"tasks": {}}', encoding="utf-8")
        else:
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("Evidence\n", encoding="utf-8")
    first_kind = "Run" if kind == "Run" else "Brief"
    checkpoint.write_text(
        f"{first_kind}: {first}\n{kind}: {second}\n## Planner verdict\nProceed.\n",
        encoding="utf-8",
    )
    before = checkpoint.read_bytes()
    assert invoke(checkpoint, *(["--prepare-only"] if prepare_only else [])) == 1
    assert capsys.readouterr().out == (
        f"review failed: refused checkpoint path: {second} (same name as {first})\n"
    )
    assert list(checkpoint.parent.iterdir()) == [checkpoint]
    assert checkpoint.read_bytes() == before
    assert not review_gh.exists() and fake_codex.calls() == []


@pytest.mark.parametrize("fetch_fails", [False, True])
def test_conventional_copies_replaced_on_rerun(checkpoint, review_gh, monkeypatch, fetch_fails):
    briefs = checkpoint.parents[4] / "docs/briefs"
    briefs.mkdir(parents=True)
    names = ("0012-runner-upkeep.md", "0012-tasks.json", "issue-not-number.md")
    for name in names:
        (briefs / name).write_text("First version\n", encoding="utf-8")
    checkpoint.write_text(
        f"Brief: docs/briefs/{names[0]}\nTasks: docs/briefs/{names[1]}\n"
        f"Brief: docs/briefs/{names[2]}\n## Planner verdict\nProceed.\n",
        encoding="utf-8",
    )
    if fetch_fails:
        monkeypatch.setenv("REVIEW_GH_FAIL", "7")
    assert invoke(checkpoint, "--prepare-only") == (1 if fetch_fails else 0)
    for name in names:
        assert checkpoint.with_name(name).read_text(encoding="utf-8") == "First version\n"
        (briefs / name).write_text("Second version\n", encoding="utf-8")
    monkeypatch.delenv("REVIEW_GH_FAIL", raising=False)
    assert invoke(checkpoint, "--prepare-only") == 0
    for name in names:
        assert checkpoint.with_name(name).read_text(encoding="utf-8") == "Second version\n"
