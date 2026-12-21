"""R6 decision field contract, version 1."""

from types import SimpleNamespace

import pytest

from sousbot.engine import DecisionError, Engine, apply_decision
from sousbot.prbody import pr_body
from sousbot.state import RunStore
from sousbot.tasks import Task, TaskList


FINDINGS = [dict(title="Fix marker", body="Finding detail", file="app.py", line=7,
                 priority="P1", comment_id=41),
            dict(title="Deferred marker", body="Later detail", priority="P2", comment_id=42)]


@pytest.fixture
def setup_decision(tmp_path, monkeypatch):
    monkeypatch.setattr("sousbot.engine.notify.sync", lambda *a, **kw: None)
    monkeypatch.setattr("sousbot.taskcmd.prepare_owner_fix", lambda *a: "base")

    def setup(kind="fix", codex=False):
        store = RunStore(tmp_path, "test")
        state = dict(status="needs_planner", step="review", base_sha="base",
                     last_recheck={"verified": "yes"},
                     needs=dict(kind="triage", step="pr_open" if codex else "review",
                                findings=FINDINGS))
        if kind == "retry":
            state.update(step="build", needs=dict(kind="ruling", step="build"))
        if kind == "owner_fix":
            state.update(status="stopped", step="pr_open", needs=None)
        store.replace_task("a", state)
        return store
    return setup


def snapshot(store):
    return {p.relative_to(store.repo_root): p.read_bytes()
            for p in store.repo_root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("kind", ["fix", "accept", "retry", "stop", "owner", "owner_fix"])
def test_unused_field_refused_without_writes(setup_decision, kind):
    store = setup_decision(kind)
    decision = dict(decision="fix" if kind == "owner_fix" else kind, unused="lost text")
    before = snapshot(store)
    with pytest.raises(DecisionError, match="unused"):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before


@pytest.mark.parametrize("kind,field,value", [
    ("fix", "findings", "0"), ("fix", "findings", [True]),
    ("fix", "findings", [0.5]), ("fix", "findings", ["0"]),
    ("fix", "ruling", 7), ("fix", "later", "text"), ("accept", "later", [3]),
    ("retry", "ruling", None), ("stop", "reason", False),
    ("owner", "question", 3), ("owner", "options", "ab"),
    ("owner", "recommended", 2), ("owner_fix", "changes", "text"),
    ("owner_fix", "ruling", []),
])
def test_wrong_field_type_refused_without_writes(setup_decision, kind, field, value):
    store = setup_decision(kind)
    before = snapshot(store)
    with pytest.raises(DecisionError, match=field):
        apply_decision(store, "a", dict(decision="fix" if kind == "owner_fix" else kind,
                                       **{field: value}))
    assert snapshot(store) == before


@pytest.mark.parametrize("field,value", [("unknown", "lost"), ("file", 1),
                                        ("line", True), ("line", "7"),
                                        ("title", 1), ("body", None)])
def test_owner_change_keys_and_types_refused(setup_decision, field, value):
    store = setup_decision("owner_fix")
    before = snapshot(store)
    change = dict(title="Title", body="Body") | {field: value}
    with pytest.raises(DecisionError, match=field):
        apply_decision(store, "a", dict(decision="fix", changes=[change]))
    assert snapshot(store) == before


@pytest.mark.parametrize("kind,field", [("retry", "ruling"), ("stop", "reason"),
                                       ("accept", "reason")])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_required_text(setup_decision, kind, field, value):
    store = setup_decision(kind, codex=True)
    before = snapshot(store)
    decision = {"decision": kind}
    if value is not None:
        decision[field] = value
    with pytest.raises(DecisionError, match=field):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before


@pytest.mark.parametrize("kind,codex", [("fix", False), ("fix", True), ("accept", False),
                                      ("owner_fix", False)])
def test_reason_refused_when_unused(setup_decision, kind, codex):
    store = setup_decision(kind, codex)
    before = snapshot(store)
    with pytest.raises(DecisionError, match="reason"):
        apply_decision(store, "a", dict(decision="fix" if kind == "owner_fix" else kind,
                                       reason="Lost guidance"))
    assert snapshot(store) == before


def context(state):
    task = Task(id="a", goal="Goal", done_when="Done", files=[], depends_on=[],
                level="go", test_command="check")
    tasks = TaskList(path=None, brief="contract.md", worker_run_budget=10, tasks=[task])
    prompts = []
    engine = SimpleNamespace(task=task, tasks=tasks,
                             _maker_step=lambda state, role, prompt: prompts.append(prompt))
    return task, tasks, engine, prompts


@pytest.mark.parametrize("kind", ["fix", "accept", "retry", "stop", "owner", "owner_fix"])
def test_allowed_fields_delivered(setup_decision, monkeypatch, kind):
    store = setup_decision(kind, codex=kind in ("fix", "accept"))
    decision = dict(decision="fix" if kind == "owner_fix" else kind)
    if kind != "owner_fix":
        decision["later"] = ["Follow-up marker"]
    if kind in ("fix", "retry", "owner_fix"):
        decision["ruling"] = "Ruling marker"
    if kind == "fix":
        decision.update(findings=[0], reason="Defer marker")
    if kind == "accept":
        decision["reason"] = "Accept marker"
    if kind == "stop":
        decision["reason"] = "Stop marker"
    if kind == "owner":
        decision.update(question="Question marker?", options=["A", "B"], recommended="B")
    if kind == "owner_fix":
        decision["changes"] = [dict(title="Owner marker", body="Owner detail",
                                    file="module.py", line=9)]
    state = apply_decision(store, "a", decision)
    task, tasks, engine, prompts = context(state)
    if kind != "owner_fix":
        assert "Later finding: Follow-up marker" in pr_body(task, tasks, [], state)
    if kind in ("fix", "owner_fix"):
        Engine.step_fix(engine, state)
        assert "Ruling marker" in prompts[0]
        finding = FINDINGS[0] if kind == "fix" else decision["changes"][0]
        for value in finding.values():
            if value not in (41, "P1"):
                assert str(value) in prompts[0]
    if kind == "retry":
        Engine.step_build(engine, state)
        assert "Ruling marker" in prompts[0]
    if kind == "stop":
        assert "Stop marker" in state["reason"]
    if kind == "owner":
        assert state["needs"]["detail"] == "Question marker?"
        assert state["needs"]["options"] == ["A", "B"]
        assert state["needs"]["recommended"] == "B"
    if kind in ("fix", "accept"):
        from sousbot import github, merge

        settled = state["codex_accepted"]
        assert [s["comment_id"] for s in settled] == ([42] if kind == "fix" else [41, 42])
        assert all(s["reason"] == ("Defer marker" if kind == "fix" else "Accept marker")
                   for s in settled)
        replies = []
        monkeypatch.setattr(github, "reply_to_review_comment",
                            lambda slug, number, comment, body: replies.append((comment, body)))
        monkeypatch.setattr(github, "resolve_review_thread", lambda *a: None)
        threads = [github.ReviewThread(str(cid), False, [cid], []) for cid in (41, 42)]
        merge.settle_codex_findings("org/app", 1, settled, threads)
        assert [cid for cid, body in replies] == [s["comment_id"] for s in settled]
        for (_, body), item in zip(replies, settled, strict=True):
            assert item["reason"] in body


def test_cli_refusal_does_not_sync_notices(setup_decision, monkeypatch, tmp_path):
    from sousbot import cli

    store = setup_decision()
    monkeypatch.setattr(cli, "find_repo_root", lambda *a: tmp_path)
    monkeypatch.setattr(cli, "find_store_for_task", lambda *a: store)
    monkeypatch.setattr(cli, "read_json", lambda *a: dict(decision="fix", reason="unused"))
    calls = []
    monkeypatch.setattr(cli.notify, "sync", lambda *a, **kw: calls.append(True))
    before = snapshot(store)
    assert cli.cmd_task_decide(SimpleNamespace(id="a", file=tmp_path / "decision",
                                             no_continue=True)) == 1
    assert calls == []
    assert snapshot(store) == before
