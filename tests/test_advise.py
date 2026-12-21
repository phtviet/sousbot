"""Advisor verdict and void contract tests, version 1."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from sousbot import gitops, github
from sousbot.cli import main
from sousbot.gitops import git
from sousbot.state import RunStore, parse_iso


@pytest.fixture
def stopped(repo, fake_gh, monkeypatch):
    monkeypatch.chdir(repo)
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    tree = git(repo, "rev-parse", "HEAD^{tree}").stdout.strip()
    pr = fake_gh.add_pr("task/0001-a", sha=head)
    store = RunStore.for_brief(repo, "0001")
    store.update_task("a", status="stopped", tasks_file="0001-tasks.json",
                      pr={"number": pr, "url": f"https://github.com/acme/app/pull/{pr}"},
                      reason="ready for review")
    return store, head, tree, pr


@pytest.fixture(autouse=True)
def charter_evidence(monkeypatch):
    approved = {"tasks": [{"id": "a", "level": "stop", "loosens_guard": False}]}
    files = []
    calls = []
    original_git = gitops.git
    original_list = github.api_list

    def git(root, *args, **kwargs):
        calls.append(args)
        if args == ("fetch", "origin", "main"):
            return SimpleNamespace(stdout="")
        if args == ("show", "origin/main:0001-tasks.json"):
            return SimpleNamespace(stdout=json.dumps(approved))
        return original_git(root, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", git)
    monkeypatch.setattr(github, "api_list", lambda path, **kw: (
        files if path.endswith("/files") else original_list(path, **kw)))
    return approved, files, calls


def invoke(command, head, reason="Reviewed.", task="a", verdict="merge"):
    args = ["task", command, task]
    if command == "advise":
        args.append(verdict)
    with pytest.raises(SystemExit) as exc:
        main([*args, "--head", head, "--reason", reason])
    return exc.value.code


def snapshot(store):
    return {p.relative_to(store.path): p.read_bytes()
            for p in store.path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("verdict", ["merge", "hold"])
def test_records_verdict_without_posting(stopped, fake_gh, capsys, verdict):
    store, head, tree, pr = stopped
    before = store.task_state("a")
    assert invoke("advise", head, verdict=verdict) == 0
    state = store.task_state("a")
    record, = state["advisor_verdicts"]
    assert record == {"head": head, "tree": tree, "verdict": verdict,
                      "reason": "Reviewed.", "at": record["at"]}
    parse_iso(record["at"])
    assert store.read_log() == [{"type": "advisor_verdict", "task": "a", "pr": pr, **record}]
    assert {k: v for k, v in state.items() if k not in ("advisor_verdicts", "updated_at")} == {
        k: v for k, v in before.items() if k != "updated_at"
    }
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert all(call["method"] == "GET" for call in fake_gh.calls())
    assert any(call["path"] == f"repos/acme/app/pulls/{pr}" for call in fake_gh.calls())


@pytest.mark.parametrize("case, message", [
    ("missing", "no run has a task missing"),
    ("running", "stopped"),
    ("no_pr", "PR"),
    ("empty", "reason"),
    ("different_head", "head"),
    ("unreadable_tree", "tree"),
    ("duplicate", "one verdict per head"),
])
def test_refusals_write_nothing(stopped, fake_gh, capsys, case, message):
    store, head, _, _ = stopped
    task, reason = "a", "Reviewed."
    if case == "missing":
        task = "missing"
    elif case == "running":
        store.update_task("a", status="running")
    elif case == "no_pr":
        store.update_task("a", pr=None)
    elif case == "empty":
        reason = " \n\t"
    elif case == "different_head":
        head = "b" * 40
    elif case == "unreadable_tree":
        data = fake_gh.state()
        head = "c" * 40
        data["pulls"][0]["head"]["sha"] = head
        fake_gh.set(data)
    elif case == "duplicate":
        assert invoke("advise", head, verdict="hold") == 0
    before = snapshot(store)
    capsys.readouterr()
    assert invoke("advise", head, reason=reason, task=task) == 1
    assert message in capsys.readouterr().out
    assert snapshot(store) == before
    assert all(call["method"] == "GET" for call in fake_gh.calls())


def test_void_records_and_posts_one_comment(stopped, fake_gh):
    store, head, _, pr = stopped
    assert invoke("advise", head) == 0
    verdicts = store.task_state("a")["advisor_verdicts"]
    assert invoke("advisor-void", head, reason="Model warning.") == 0
    state = store.task_state("a")
    void, = state["advisor_voids"]
    assert void == {"head": head, "reason": "Model warning.", "at": void["at"]}
    parse_iso(void["at"])
    assert state["advisor_verdicts"] == verdicts
    assert state["status"] == "stopped"
    assert store.read_log() == [
        {"type": "advisor_verdict", "task": "a", "pr": pr, **verdicts[0]},
        {"type": "advisor_void", "task": "a", "pr": pr, **void},
    ]
    writes = [call for call in fake_gh.calls() if call["method"] != "GET"]
    assert len(writes) == 1
    assert writes[0]["method"] == "POST"
    assert writes[0]["path"] == f"repos/acme/app/issues/{pr}/comments"
    assert fake_gh.state()["comments"][str(pr)][0]["body"] == (
        f"Advisor verdict on {head} voided: Model warning."
    )
    before = snapshot(store)
    assert invoke("advise", head) == 1
    assert snapshot(store) == before
    assert len([c for c in fake_gh.calls() if c["method"] != "GET"]) == 1


@pytest.mark.parametrize("case", ["empty", "no_verdict"])
def test_void_refuses_without_writes(stopped, fake_gh, capsys, case):
    store, head, _, _ = stopped
    if case == "empty":
        assert invoke("advise", head) == 0
    before = snapshot(store)
    capsys.readouterr()
    assert invoke("advisor-void", head, reason="  " if case == "empty" else "Warning.") == 1
    assert ("reason" if case == "empty" else "verdict") in capsys.readouterr().out
    assert snapshot(store) == before
    assert all(call["method"] == "GET" for call in fake_gh.calls())


@pytest.mark.parametrize("case, message", [
    ("go", "level stop"), ("guard", "loosens_guard"),
    ("one_way", "one-way"),
    ("docs/advisor.md", "docs/advisor.md"),
    ("docs/advisor-notes.md", "docs/advisor-notes.md"),
    ("agents/advisor.md", "agents/advisor.md"),
])
def test_charter_refusals(stopped, charter_evidence, fake_gh, capsys, case, message):
    store, head, _, _ = stopped
    approved, files, _ = charter_evidence
    if case == "go":
        approved["tasks"][0]["level"] = "go"
    elif case == "guard":
        approved["tasks"][0]["loosens_guard"] = True
    elif case == "one_way":
        (store.handoffs_dir / "earlier.json").write_text(
            json.dumps({"door": "one-way"}), encoding="utf-8")
        (store.handoffs_dir / "latest.json").write_text(
            json.dumps({"door": "two-way"}), encoding="utf-8")
        store.update_task("a", handoffs=["earlier", "latest"])
    else:
        files.append({"filename": case})
    before = snapshot(store)
    assert invoke("advise", head) == 1
    assert message in capsys.readouterr().out
    assert snapshot(store) == before
    assert all(c["method"] == "GET" for c in fake_gh.calls())


def test_advise_names_all_failed_charter_checks(stopped, charter_evidence, fake_gh, capsys):
    store, head, _, _ = stopped
    approved, files, _ = charter_evidence
    approved["tasks"][0]["loosens_guard"] = True
    files.append({"filename": "docs/advisor.md"})
    (store.handoffs_dir / "earlier.json").write_text(
        json.dumps({"door": "one-way"}), encoding="utf-8")
    store.update_task("a", handoffs=["earlier"])
    before = snapshot(store)
    assert invoke("advise", head) == 1
    output = capsys.readouterr().out
    for check in ("loosens_guard", "one-way", "docs/advisor.md"):
        assert check in output
    assert snapshot(store) == before
    assert all(c["method"] == "GET" for c in fake_gh.calls())


@pytest.mark.parametrize("fails", [False, True])
def test_advise_fetches_before_reading_approved_task(stopped, monkeypatch, fake_gh, capsys, fails):
    store, head, _, _ = stopped
    original = gitops.git
    fetched = False

    def git(root, *args, **kwargs):
        nonlocal fetched
        if args == ("fetch", "origin", "main"):
            if fails:
                raise gitops.GitError("fetch failed")
            fetched = True
            return SimpleNamespace(stdout="")
        if args[0] == "show":
            return SimpleNamespace(stdout=json.dumps({"tasks": [
                {"id": "a", "level": "stop", "loosens_guard": fetched}]}))
        return original(root, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", git)
    before = snapshot(store)
    assert invoke("advise", head) == 1
    assert ("fetch" if fails else "loosens_guard") in capsys.readouterr().out
    assert snapshot(store) == before
    assert all(c["method"] == "GET" for c in fake_gh.calls())


def file_command(command, path):
    with pytest.raises(SystemExit) as exc:
        main(["task", command, "a", str(path)])
    return exc.value.code


@pytest.mark.parametrize("command, record_type", [
    ("post-review", "advisor_review_posted"), ("planner-view", "planner_view"),
])
def test_file_commands(stopped, fake_gh, command, record_type):
    store, _, _, pr = stopped
    if command == "planner-view":
        store.update_task("a", pr=None)
    folder = (store.path / "advisor" if command == "post-review" else
              store.repo_root / ".sousbot/planner/planner-views")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "a-review.md"
    content = f"Review version 1\r\n\r\nRead {Path.home()}/example.  \r\nRésumé.\r\n"
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    before_state = store.state_path.read_bytes()
    assert file_command(command, path) == 0
    record, = store.read_log()
    assert record == {"type": record_type, "task": "a", "file": path.name,
                      "sha256": hashlib.sha256(raw).hexdigest(), "at": record["at"],
                      **({"pr": pr} if command == "post-review" else {})}
    parse_iso(record["at"])
    assert store.state_path.read_bytes() == before_state
    if command == "post-review":
        assert [c["body"] for c in fake_gh.state()["comments"][str(pr)]] == [
            "Advisor review for the owner (no verdict), posted by the planner as a verbatim copy"
            + "\n\n" + content.replace(str(Path.home()), "~")]
        assert len([c for c in fake_gh.calls() if c["method"] == "POST"]) == 1
    else:
        assert fake_gh.calls() == []


@pytest.mark.parametrize("command", ["post-review", "planner-view"])
@pytest.mark.parametrize("case", ["missing", "empty", "outside", "traversal"])
def test_file_command_refusals(stopped, fake_gh, capsys, command, case):
    store, _, _, _ = stopped
    folder = (store.path / "advisor" if command == "post-review" else
              store.repo_root / ".sousbot/planner/planner-views")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "a-review.md"
    if case == "outside":
        path = folder.parent / "outside.md"
    elif case == "traversal":
        path = folder / ".." / "outside.md"
    if case != "missing":
        path.write_text("" if case == "empty" else "Review version 1", encoding="utf-8")
    before = snapshot(store)
    assert file_command(command, path) == 1
    assert ("empty" if case == "empty" else "file") in capsys.readouterr().out.lower()
    assert snapshot(store) == before
    assert fake_gh.calls() == []


def test_post_review_without_pr(stopped, fake_gh, capsys):
    store, _, _, _ = stopped
    store.update_task("a", pr=None)
    path = store.path / "advisor/a-review.md"
    path.parent.mkdir()
    path.write_text("Review version 1", encoding="utf-8")
    before = snapshot(store)
    assert file_command("post-review", path) == 1
    assert "PR" in capsys.readouterr().out
    assert snapshot(store) == before
    assert fake_gh.calls() == []
