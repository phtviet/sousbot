"""Advisor verdict and void contract tests, version 1."""

import pytest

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
    store.update_task("a", status="stopped",
                      pr={"number": pr, "url": f"https://github.com/acme/app/pull/{pr}"},
                      reason="ready for review")
    return store, head, tree, pr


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
