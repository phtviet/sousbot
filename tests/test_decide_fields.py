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


def context(worktree):
    task = Task(id="a", goal="Goal", done_when="Done", files=[], depends_on=[],
                level="go", test_command="check")
    tasks = TaskList(path=None, brief="contract.md", worker_run_budget=10, tasks=[task])
    prompts = []
    engine = SimpleNamespace(task=task, tasks=tasks, worktree=worktree,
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
    task, tasks, engine, prompts = context(store.repo_root)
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


ADVISOR = dict(decided_by="advisor", advisor_reason="Reason marker",
               advisor_rejected="Rejected marker", advisor_report="advisor/a-q1.md")


@pytest.mark.parametrize("field", ["advisor_reason", "advisor_rejected", "advisor_report"])
@pytest.mark.parametrize("value", [None, "", "   ", 4])
def test_advisor_requires_nonempty_fields(setup_decision, field, value):
    store = setup_decision("retry")
    decision = dict(decision="retry", ruling="Use marker", **ADVISOR)
    if value is None:
        decision.pop(field)
    else:
        decision[field] = value
    before = snapshot(store)
    with pytest.raises(DecisionError, match=field):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before


@pytest.mark.parametrize("extra", [dict(advisor_reason="x"), dict(advisor_rejected="x"),
                                    dict(advisor_report="x"), dict(advisor_other="x"),
                                    dict(decided_by="unknown")])
def test_advisor_metadata_refused_without_advisor(setup_decision, extra):
    store = setup_decision("retry")
    before = snapshot(store)
    with pytest.raises(DecisionError):
        apply_decision(store, "a", dict(decision="retry", ruling="Use marker", **extra))
    assert snapshot(store) == before


@pytest.mark.parametrize("kind", ["accept", "fix"])
@pytest.mark.parametrize("codex", [False, True])
def test_advisor_cannot_accept_or_defer_codex(setup_decision, kind, codex):
    store = setup_decision(codex=codex)
    before = snapshot(store)
    decision = dict(decision=kind, **ADVISOR)
    if codex:
        decision["reason"] = "Defer marker"
    if kind == "fix":
        decision["findings"] = [0]
    with pytest.raises(DecisionError, match="advisor"):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before


@pytest.mark.parametrize("decider", ["planner", "advisor", "owner"])
@pytest.mark.parametrize("kind", ["fix", "accept", "retry"])
def test_disagreement_requires_owner_question(setup_decision, decider, kind):
    store = setup_decision()
    state = store.task_state("a")
    state["needs"]["findings"] = [dict(FINDINGS[0], advisor_decision=999)]
    store.replace_task("a", state)
    before = snapshot(store)
    decision = dict(decision=kind, decided_by=decider)
    if kind == "retry":
        decision["ruling"] = "Try again"
    if decider == "advisor":
        decision.update(ADVISOR)
    with pytest.raises(DecisionError):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before


@pytest.mark.parametrize("answer", ["fix", "accept", "stop"])
@pytest.mark.parametrize("decider", [None, "owner"])
def test_owner_question_allows_disagreement_answer(setup_decision, answer, decider):
    store = setup_decision()
    state = store.task_state("a")
    state["needs"]["findings"] = [dict(FINDINGS[0], advisor_decision=999)]
    store.replace_task("a", state)
    apply_decision(store, "a", dict(decision="owner", question="Both views?",
                                    options=["Fix", "Keep"]))
    decision = dict(decision=answer)
    if decider is not None:
        decision["decided_by"] = decider
    if answer == "stop":
        decision["reason"] = "Stop marker"
    result = apply_decision(store, "a", decision)
    assert result["status"] == ("stopped" if answer == "stop" else "running")
    assert result["needs"] is None
    assert any(r["type"] == "owner_question" for r in store.read_log())


@pytest.mark.parametrize("kind", ["fix", "accept", "retry", "stop", "owner"])
@pytest.mark.parametrize("advisor_decision", [0, 999])
def test_advisor_cannot_answer_owner_question(setup_decision, monkeypatch, kind,
                                            advisor_decision):
    from sousbot import github

    store = setup_decision()
    state = store.task_state("a")
    state["needs"]["findings"] = [dict(FINDINGS[0], advisor_decision=advisor_decision)]
    store.replace_task("a", state)
    apply_decision(store, "a", dict(decision="owner", question="Both views?",
                                    options=["Fix", "Keep"]))
    store.update_task("a", pr={"number": 7})
    comments = []
    monkeypatch.setattr(github, "repo_slug", lambda *a: "org/app")
    monkeypatch.setattr(github, "comment", lambda *a: comments.append(a))
    decision = dict(decision=kind, **ADVISOR)
    if kind in ("fix", "retry"):
        decision["ruling"] = "Use marker"
    if kind == "stop":
        decision["reason"] = "Stop marker"
    if kind == "owner":
        decision.update(question="Another question?", options=["Fix", "Keep"])
    before = snapshot(store)
    with pytest.raises(DecisionError, match="advisor cannot answer an owner question"):
        apply_decision(store, "a", decision)
    assert snapshot(store) == before
    assert comments == []


@pytest.mark.parametrize("decider", [None, "planner", "owner", "advisor"])
def test_decision_log_preserves_text_and_decider(setup_decision, decider):
    store = setup_decision("retry")
    decision = dict(decision="retry", ruling="Use marker", later=["Later marker"])
    if decider:
        decision["decided_by"] = decider
    if decider == "advisor":
        decision.update(ADVISOR)
    apply_decision(store, "a", decision)
    record = next(r for r in store.read_log() if r["type"] == "decision")
    assert record["decided_by"] == (decider or "planner")
    for field, value in decision.items():
        assert record[field] == value


def test_advisor_comment_failure_writes_nothing(setup_decision, monkeypatch):
    from sousbot import github
    store = setup_decision("retry")
    store.update_task("a", pr={"number": 7})
    monkeypatch.setattr(github, "repo_slug", lambda *a: "org/app")
    def fail(*a, **kw):
        raise github.GitHubError("comment failed")
    monkeypatch.setattr(github, "comment", fail)
    before = snapshot(store)
    with pytest.raises(DecisionError, match="comment failed"):
        apply_decision(store, "a", dict(decision="retry", ruling="Use marker", **ADVISOR))
    assert snapshot(store) == before


@pytest.mark.parametrize("kind", ["fix", "retry", "stop", "owner", "owner_fix"])
def test_advisor_allowed_on_each_permitted_type(setup_decision, kind):
    store = setup_decision(kind)
    decision = dict(decision="fix" if kind == "owner_fix" else kind, **ADVISOR)
    if kind in ("retry", "fix", "owner_fix"):
        decision["ruling"] = "Use marker"
    if kind == "owner_fix":
        decision["changes"] = [dict(title="Change marker", body="Change detail")]
    if kind == "stop":
        decision["reason"] = "Stop marker"
    if kind == "owner":
        decision.update(question="Question marker?", options=["A", "B"])
    apply_decision(store, "a", decision)
    record = next(r for r in store.read_log() if r["type"] == "decision")
    assert all(record[key] == value for key, value in decision.items())


def test_advisor_fix_all_codex_findings_allowed(setup_decision):
    store = setup_decision(codex=True)
    state = apply_decision(store, "a", dict(decision="fix", **ADVISOR))
    assert state["pending_fix"]["findings"] == FINDINGS
    assert not state.get("codex_accepted")


def test_disagreement_allows_stop_without_owner_question(setup_decision):
    store = setup_decision()
    state = store.task_state("a")
    state["needs"]["findings"] = [dict(FINDINGS[0], advisor_decision=1)]
    store.replace_task("a", state)
    state = apply_decision(store, "a", dict(decision="stop", reason="Wait for owner"))
    assert state["status"] == "stopped"
