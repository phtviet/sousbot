"""Terminal project status contract tests, version 1."""
import json
import os
from pathlib import Path

import pytest

from sousbot import cli, github, status


@pytest.fixture
def env(repo, fake_gh, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / "AGENTS.md").write_text("map-issue: 1\n", encoding="utf-8")
    fake_gh.set({"contents": {"docs/briefs/0013-view.md": "Status: Building\n"}})
    return repo, fake_gh


def write(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data), encoding="utf-8")
    return target


def run(capsys, *args):
    with pytest.raises(SystemExit) as result:
        cli.main(["status", *args])
    capture = capsys.readouterr()
    return result.value.code, capture.out


def view(capsys):
    code, text = run(capsys, "--json")
    return code, json.loads(text)


def saved(root, brief="0013", state="open", **extra):
    title = "Choose café storage"
    decision = dict(number=1, title=title, options_first=True, state=state, **extra)
    if state != "open":
        decision.update(closed_at="2026-12-02T00:00:00Z", closed_by="planner")
    return write(root, f".sousbot/questions/{brief}-01.json", dict(
        format=1, id=f"{brief}-01", brief=brief, project="acme/app", title="Round",
        text=f"Full round: {title}\nOptions: a or b", answer_in="the planner chat",
        still_open=[], saved_at="2026-12-01T00:00:00Z", decisions=[decision]))


def task_list(root, fake, data):
    path = "docs/briefs/0013-tasks.json"
    state = fake.state()
    state["contents"][path] = json.dumps(data)
    fake.set(state)
    return write(root, path, data)


def task(root, fake, status="stopped", **fields):
    task_list(root, fake, {"tasks": [
        {"id": "a", "level": "stop", "loosens_guard": False}]})
    return write(root, ".sousbot/runs/brief-0013/state.json", {"tasks": {
        "a": dict(status=status, updated_at="2026-12-03T00:00:00Z", **fields)}})


def pr(fake, *, fork=False, merged=False, branch="task/0013-a", number=1):
    data = fake.state()
    data.setdefault("pulls", []).append(dict(number=number, title=f"Change {number}",
        state="closed" if merged else "open", merged_at="today" if merged else None,
        html_url=f"https://github.com/acme/app/pull/{number}",
        head={"ref": branch, "sha": "head", "repo": {"full_name": "other/app" if fork else "acme/app"}},
        base={"ref": "main"}))
    fake.set(data)


def offline(monkeypatch):
    def fail(*a, **k):
        raise github.GitHubError("offline")
    monkeypatch.setattr(github, "gh_api", fail)


def test_open_decision_and_json(env, capsys):
    root, _ = env
    saved(root)
    code, text = run(capsys)
    assert code == 0
    for word in ("0013-01#1", "Choose café storage", "age", "the planner chat", "sousbot question show 0013-01"):
        assert word in text
    code, data = view(capsys)
    assert code == 0
    assert set(data) == set("format project version project_copy brief last_moved waiting put_off withdrawn tasks real_use start_checks next notes unread".split())
    assert data["waiting"][0]["text"] == "Full round: Choose café storage\nOptions: a or b"
    assert data["waiting"][0]["options_first"] is True


def test_no_questions_and_unreadable(env, capsys):
    root, _ = env
    code, text = run(capsys)
    assert code == 0
    assert "No saved questions are open on this computer." in text
    p = write(root, ".sousbot/questions/broken.json", {})
    code, text = run(capsys)
    assert code == 1
    assert "Some saved questions could not be read; an open one may be missing here." in text
    assert "No saved questions are open" not in text
    assert p.name in text


@pytest.mark.parametrize("state,extra,section", [
    ("answered", {}, None), ("withdrawn", {"reason": "changed scope", "replaced_by": "none"}, "withdrawn"),
    ("put_off", {"to": "0012"}, "waiting"), ("put_off", {"to": "0013"}, "waiting"),
    ("put_off", {"to": "0014"}, "put_off")])
def test_closed_and_deferred(env, capsys, state, extra, section):
    root, _ = env
    saved(root, state=state, **extra)
    code, data = view(capsys)
    assert code == 0
    if section:
        assert data[section][0]["title"] == "Choose café storage"
    else:
        assert not data["waiting"]


@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("brake", ["secret", "budget", "stop_file", "fix_rounds", "invalid_handoff", "planner"])
def test_stops_without_pr(env, capsys, monkeypatch, failure, brake):
    root, fake = env
    task(root, fake, reason="stopped for checking", brake=brake)
    if failure:
        offline(monkeypatch)
    code, text = run(capsys)
    assert code == int(failure)
    assert "stopped for checking" in text and brake in text
    if failure:
        assert "could not check whether brief 0013 is closed" in text


@pytest.mark.parametrize("has_pr", [False, True])
def test_dead_runner(env, capsys, has_pr, monkeypatch):
    root, fake = env
    task(root, fake, "running", pid=999999, step="build")
    monkeypatch.setattr("sousbot.taskcmd.pid_alive", lambda pid: False)
    if has_pr:
        pr(fake)
    _, data = view(capsys)
    assert data["waiting"][0]["status"] == "failed"
    assert "runner process ended" in data["waiting"][0]["error"]


READY = "ready for your review; CI: passed; Codex: reviewed the latest commit"


@pytest.mark.parametrize("reason,actor", [(READY, "the advisor's verdict or your merge"),
    ("ready for your review; CI: failed; Codex: findings settled", "your review"),
    ("ready for your review; CI: passed; Codex: no review", "your review"),
    ("stopped by the planner", None)])
def test_pr_actor(env, capsys, reason, actor):
    root, fake = env
    task(root, fake, reason=reason)
    pr(fake)
    _, data = view(capsys)
    entry = data["waiting"][0]
    assert entry["reason"] == reason
    if actor:
        assert entry["next_actor"] == "waits for " + actor
    else:
        assert "merge" not in entry["next_actor"]
    assert len(data["waiting"]) == 1


@pytest.mark.parametrize("guard", ["hold", "void", "one-way", "unread"])
def test_advisor_excluded(env, capsys, guard):
    root, fake = env
    fields = {}
    if guard == "hold":
        fields["advisor_verdicts"] = [{"head": "head", "verdict": "hold"}]
    elif guard == "void":
        fields["advisor_voids"] = [{"head": "head"}]
    else:
        fields["handoffs"] = ["a-build"]
        if guard == "one-way":
            write(root, ".sousbot/runs/brief-0013/handoffs/a-build.json", {"door": "one-way"})
    task(root, fake, reason=READY, **fields)
    pr(fake)
    _, data = view(capsys)
    assert data["waiting"][0]["next_actor"] == "waits for your merge"


def test_owner_question_join(env, capsys):
    root, fake = env
    p = saved(root)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["task"] = "a"
    p.write_text(json.dumps(data), encoding="utf-8")
    task(root, fake, "needs_planner", needs={"kind": "owner", "detail": "Which format?", "options": ["a", "b"]})
    pr(fake)
    _, data = view(capsys)
    assert len(data["waiting"]) == 1
    entry = data["waiting"][0]
    assert entry["needs"]["detail"] == "Which format?"
    assert entry["decisions"][0]["title"] == "Choose café storage"
    assert "owner's answer" in entry["next_actor"]


def test_merged_beats_local_and_fork_is_separate(env, capsys):
    root, fake = env
    task(root, fake, reason="local stop")
    pr(fake, merged=True)
    pr(fake, fork=True, number=2)
    _, data = view(capsys)
    assert data["tasks"][0]["status"] == "merged"
    assert len(data["waiting"]) == 1
    assert data["waiting"][0]["from_fork"] is True


def test_all_pages(env, capsys):
    _, fake = env
    for number in range(1, 103):
        pr(fake, branch=f"plan-{number}", number=number)
    _, data = view(capsys)
    assert len(data["waiting"]) == 102
    assert all(call["method"] == "GET" for call in fake.calls())


@pytest.mark.parametrize("damage", ["{", "[]", '{"tasks": []}'])
def test_damaged_run_state(env, capsys, damage):
    root, fake = env
    p = task(root, fake, reason="stop")
    p.write_text(damage, encoding="utf-8")
    code, text = run(capsys)
    assert code == 1
    assert "state.json" in text
    assert "No saved questions" in text


def test_read_only_and_vocabulary(env, capsys, monkeypatch):
    from sousbot import notify
    from sousbot.state import RunStore
    root, fake = env
    def forbidden(*a, **k):
        pytest.fail("write helper called")
    monkeypatch.setattr(notify, "sync", forbidden)
    monkeypatch.setattr(RunStore, "ensure", forbidden)
    monkeypatch.setattr(RunStore, "outbox_id", forbidden)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    remote = fake.state_path.read_bytes()
    _, text = run(capsys)
    assert before == {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert remote == fake.state_path.read_bytes()
    for phrase in ("nothing waits", "nothing is waiting", "nothing to do", "nothing for you", "no action", "all clear", "all done", "up to date", "you are done"):
        assert phrase not in text.lower()
    assert all(c["method"] == "GET" for c in fake.calls())


def test_alive_runner(env, capsys):
    root, fake = env
    task(root, fake, "running", pid=os.getpid(), step="build")
    pr(fake)
    _, text = run(capsys)
    assert "the runner is still working on it" in text


def closed(fake, number="0013", status="Done", report=None):
    data = fake.state()
    data["contents"] = {f"docs/briefs/{number}-view.md": f"Status: {status}\n"}
    if report is not None:
        data["contents"][f"docs/reports/{number}.md"] = report
    fake.set(data)


def passed(root, brief="0013", **extra):
    return write(root, f".sousbot/start-checks/{brief}.json", dict(format=1,
        project="acme/app", brief=brief, passed_at="2026-12-04T00:00:00Z",
        notes=[], drops=[], **extra))


@pytest.mark.parametrize("report,expected", [
    ("## What's next\nTry the next feature.\n\n## Other\nLater.", "Try the next feature."),
    ("## Results\nTested.", "has no What's next"), (None, "No report")])
def test_between_briefs_and_reports(env, capsys, report, expected):
    _, fake = env
    closed(fake, report=report)
    code, text = run(capsys)
    assert code == 0
    assert "Between briefs; last closed brief: 0013" in text
    assert expected in text
    if report:
        assert "Later." not in text


@pytest.mark.parametrize("status", ["Stopped", "Abandoned"])
def test_closed_brief_is_not_current(env, capsys, status):
    root, fake = env
    task(root, fake, reason="old task")
    passed(root)
    closed(fake, status=status)
    code, data = view(capsys)
    assert code == 0 and data["brief"] is None
    assert not data["tasks"]


@pytest.mark.parametrize("to,section", [("0012", "waiting"), ("0013", "waiting"), ("0014", "put_off")])
def test_deferred_between_briefs(env, capsys, to, section):
    root, fake = env
    saved(root, state="put_off", to=to)
    closed(fake)
    code, data = view(capsys)
    assert code == 0 and data["brief"] is None
    assert data[section][0]["to"] == to


def test_withdrawn_older_counted_current_shown(env, capsys):
    root, _ = env
    saved(root, "0012", "withdrawn", reason="replaced scope", replaced_by="0013-01#1")
    saved(root, "0013", "withdrawn", reason="current reason", replaced_by="none")
    code, text = run(capsys)
    assert code == 0
    assert "1 withdrawn decisions from older briefs" in text
    assert "replaced scope" not in text
    assert "current reason" in text and "none" in text
    _, data = view(capsys)
    assert len(data["withdrawn"]) == 2
    assert data["withdrawn"][0]["reason"] == "replaced scope"


@pytest.mark.parametrize("has_pr", [False, True])
@pytest.mark.parametrize("failure", [False, True])
def test_failed_task(env, capsys, monkeypatch, has_pr, failure):
    root, fake = env
    task(root, fake, "failed", error="worker exited with an error")
    if has_pr:
        pr(fake)
    if failure:
        offline(monkeypatch)
    code, text = run(capsys)
    assert code == int(failure)
    assert "worker exited with an error" in text


def test_stop_file(env, capsys):
    root, fake = env
    task(root, fake, reason="paused")
    (root / "STOP").write_text("Pause for owner checks.", encoding="utf-8")
    _, data = view(capsys)
    assert any(e["kind"] == "stop_file" and e["text"] == "Pause for owner checks." for e in data["waiting"])


@pytest.mark.parametrize("level", ["go", "stop"])
def test_open_pr_no_local_record(env, capsys, level):
    root, fake = env
    task_list(root, fake, {"tasks": [{"id": "a", "level": level}]})
    pr(fake)
    code, data = view(capsys)
    assert code == 0
    assert data["tasks"][0]["status"] == "open"
    assert "this computer has no record" in data["waiting"][0]["next_actor"]
    if level == "go":
        assert "merge" not in data["waiting"][0]["next_actor"]


@pytest.mark.parametrize("level", ["go", "stop"])
@pytest.mark.parametrize("codex", ["re-check was not verified", "no review", "findings settled"])
def test_review_readiness_on_both_levels(env, capsys, level, codex):
    root, fake = env
    task(root, fake, reason=f"ready for your review; CI: passed; Codex: {codex}")
    task_list(root, fake, {"tasks": [{"id": "a", "level": level}]})
    pr(fake)
    _, data = view(capsys)
    assert data["waiting"][0]["next_actor"] == (
        "waits for your merge" if codex == "findings settled" else "waits for your review")


def test_planner_needs_and_owner_question_precedence(env, capsys):
    root, fake = env
    task(root, fake, "needs_planner", needs={"kind": "review", "detail": "Settle open findings"})
    pr(fake)
    _, text = run(capsys)
    assert "the planner must settle this first" in text and "Settle open findings" in text
    task(root, fake, "needs_planner", needs={"kind": "owner", "detail": "Choose a format", "options": ["text", "table"]})
    _, text = run(capsys)
    assert "owner's answer" in text and "Choose a format" in text
    assert "text" in text and "table" in text
    assert "planner must settle" not in text


def test_go_task_stop_with_pr(env, capsys):
    root, fake = env
    task(root, fake, reason="planner asked to stop", brake="budget")
    task_list(root, fake, {"tasks": [{"id": "a", "level": "go"}]})
    pr(fake)
    _, data = view(capsys)
    assert data["waiting"][0]["reason"] == "planner asked to stop"
    assert "merge" not in data["waiting"][0]["next_actor"]


def test_boxes_anyway_and_drop_history(env, capsys):
    root, fake = env
    data = fake.state()
    data["comments"] = {"1": [
        {"id": 1, "body": "Brief 0012\n- [ ] in real use?", "author_association": "OWNER"},
        {"id": 2, "body": "A box\n- [ ] in real use?", "author_association": "OWNER"}]}
    fake.set(data)
    previous = dict(format=1, project="acme/app", brief="0013", passed_at="2026-12-01T00:00:00Z",
        notes=[], drops=[], dropped_at="2026-12-02T00:00:00Z", drop_reason="paused to check",
        anyway={"words": "Owner wants to try", "at": "2026-12-01T00:00:00Z", "recorded_from": "a terminal"})
    p = passed(root)
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec["drops"] = [previous]
    rec["anyway"] = dict(words="Try again", at="2026-12-04T00:00:00Z", recorded_from="an agent's session")
    p.write_text(json.dumps(rec), encoding="utf-8")
    code, text = run(capsys)
    assert code == 0
    for word in ("0012", "not named", "paused to check", "Owner wants to try", "a terminal", "Try again", "an agent's session"):
        assert word in text
    _, data = view(capsys)
    assert len(data["real_use"]) == 2
    assert len(data["start_checks"]) == 3
    closed(fake)
    _, data = view(capsys)
    assert all(e["kind"] != "drop" for e in data["start_checks"])
    assert len(data["start_checks"]) == 2


@pytest.mark.parametrize("record", [None, "round", "none"])
def test_checkpoint_name_only(env, capsys, record):
    root, _ = env
    folder = root / ".sousbot/planner/checkpoints/10-approval"
    folder.mkdir(parents=True)
    (folder / "secret-view.txt").write_text("PRIVATE CHECKPOINT BODY", encoding="utf-8")
    (folder.parent / "9-review").mkdir()
    if record == "round":
        p = saved(root)
        data = json.loads(p.read_text(encoding="utf-8"))
        data["checkpoint"] = "10-approval"
        p.write_text(json.dumps(data), encoding="utf-8")
    elif record == "none":
        write(root, ".sousbot/questions/no-question.json", dict(format=1, project="acme/app",
            checkpoints=[dict(checkpoint="10-approval", reason="No question this time", at="2026-12-01T00:00:00Z")]))
    _, text = run(capsys)
    assert ("a round is being prepared or was not saved" in text) == (record is None)
    assert "PRIVATE CHECKPOINT BODY" not in text


@pytest.mark.parametrize("source", ["task update", "run log", "saved decision", "closed decision", "start check"])
def test_last_moved_each_source(env, capsys, source):
    root, fake = env
    if source == "task update":
        task(root, fake, reason="budget used", brake="budget")
    elif source == "run log":
        p = root / ".sousbot/runs/brief-0013/run-log.jsonl"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"end": "2026-12-02T00:00:00Z", "type": "worker_run"}) + "\n", encoding="utf-8")
    elif source == "start check":
        passed(root)
    elif source == "closed decision":
        saved(root, state="answered")
    else:
        saved(root)
    code, data = view(capsys)
    assert code == 0
    moved = data["last_moved"]
    assert moved["brief"] == "0013" and moved["source"] == source
    assert moved["at"].startswith("2026-12-")
    if source == "task update":
        assert "budget used" in moved["detail"]


def test_latest_movement_ignores_other_brief(env, capsys):
    root, _ = env
    passed(root)
    p = saved(root, brief="0012")
    data = json.loads(p.read_text(encoding="utf-8"))
    data["saved_at"] = "2099-01-01T00:00:00Z"
    p.write_text(json.dumps(data), encoding="utf-8")
    _, data = view(capsys)
    assert data["last_moved"]["brief"] == "0013"
    assert data["last_moved"]["source"] == "start check"


def test_no_last_moved_record(env, capsys):
    _, text = run(capsys)
    assert "When the run last moved: no record on this computer for brief 0013." in text
    assert "2026-" not in text


def test_foreign_round_counted_and_saved_words_preserved(env, capsys):
    root, _ = env
    p = saved(root)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["project"] = "other/app"
    p.write_text(json.dumps(data), encoding="utf-8")
    _, text = run(capsys)
    assert "1 saved rounds of other projects" in text
    assert "Choose café storage" not in text
    data["project"] = "acme/app"
    data["decisions"][0]["title"] = "All clear or nothing to do?"
    data["text"] = "All clear or nothing to do?"
    p.write_text(json.dumps(data), encoding="utf-8")
    _, text = run(capsys)
    assert "All clear or nothing to do?" in text


def test_no_origin_keeps_local_evidence(env, capsys, monkeypatch):
    root, fake = env
    task(root, fake, reason="local evidence remains")
    monkeypatch.delenv("SOUSBOT_REPO")
    code, text = run(capsys)
    assert code == 1
    assert "could not read project repository" in text
    assert "local evidence remains" in text


def test_all_tasks_merged_and_being_planned(env, capsys):
    root, fake = env
    _, text = run(capsys)
    assert "being planned" in text
    task(root, fake, reason="local stop")
    pr(fake, merged=True)
    _, text = run(capsys)
    assert "building" in text
    assert "the close-out comes next" in text
    assert "local stop" not in text.split("Waiting for you")[1].split("Tasks")[0]


def test_merged_task_owner_question_does_not_wait(env, capsys):
    root, fake = env
    p = saved(root)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["task"] = "a"
    p.write_text(json.dumps(data), encoding="utf-8")
    task(root, fake, "needs_planner", needs={"kind": "owner", "detail": "Old question"})
    pr(fake, merged=True)
    _, data = view(capsys)
    assert len(data["waiting"]) == 1
    assert data["waiting"][0]["reference"] == "0013-01#1"
    assert data["waiting"][0]["kind"] == "decision"
    code, text = run(capsys)
    assert code == 0
    waiting = text.split("Waiting for you\n")[1].split("\nTasks")[0]
    assert "Choose café storage" in waiting and "Old question" not in waiting


@pytest.mark.parametrize("state,extra", [("open", {}), ("put_off", {"to": "0013"})])
def test_saved_decision_of_merged_task_still_waits(env, capsys, state, extra):
    root, fake = env
    path = saved(root, state=state, **extra)
    record = json.loads(path.read_text(encoding="utf-8"))
    record["task"] = "a"
    path.write_text(json.dumps(record), encoding="utf-8")
    task(root, fake, "needs_planner", needs={"kind": "owner", "detail": "Old question"})
    pr(fake, merged=True)
    code, text = run(capsys)
    assert code == 0
    waiting = text.split("Waiting for you\n")[1].split("\nTasks")[0]
    for words in ("0013-01#1", "Choose café storage", "sousbot question show 0013-01"):
        assert words in waiting
    assert "Old question" not in waiting
    if state == "open":
        assert "No saved questions are open on this computer." not in text
    code, data = view(capsys)
    assert code == 0 and len(data["waiting"]) == 1
    item = data["waiting"][0]
    assert item["kind"] == "decision" and item["reference"] == "0013-01#1"
    assert item["title"] == "Choose café storage"
    assert item["show"] == "sousbot question show 0013-01"
    if state == "put_off":
        assert item["due"] == "put off to brief 0013, which has come"
    else:
        assert "No saved questions are open on this computer." not in data["notes"]


@pytest.mark.parametrize("listed,local,expected", [
    ("go", "stop", "stop"), ("stop", "go", "go"),
    ("go", None, "go"), ("stop", None, "stop"), ("go", "unknown", "go"),
])
def test_task_level_uses_run_state(env, capsys, listed, local, expected):
    root, fake = env
    task(root, fake, reason=READY, **({"level": local} if local is not None else {}))
    task_list(root, fake, {"tasks": [
        {"id": "a", "level": listed, "loosens_guard": False}]})
    pr(fake)
    code, text = run(capsys)
    assert code == 0 and f"a [{expected}]: stopped" in text
    code, data = view(capsys)
    assert code == 0
    assert data["tasks"][0]["level"] == data["waiting"][0]["level"] == expected
    assert data["waiting"][0]["next_actor"] == (
        "waits for the advisor's verdict or your merge" if listed == "stop"
        else "waits for your merge")


@pytest.mark.parametrize("json_output", [False, True])
def test_denied_question_listing(env, capsys, monkeypatch, json_output):
    root, _ = env
    saved(root)
    original = os.scandir

    def scandir(path):
        if Path(path) == root / ".sousbot/questions":
            raise PermissionError("questions listing denied")
        return original(path)

    monkeypatch.setattr(os, "scandir", scandir)
    code, text = run(capsys, *(["--json"] if json_output else []))
    assert code == 1
    assert "Some saved questions could not be read; an open one may be missing here." in text
    assert "could not read .sousbot/questions: questions listing denied" in text
    assert "No saved questions are open on this computer." not in text


def test_owner_question_multiline_words(env, capsys):
    root, fake = env
    detail = "Choose the export.\nKeep the accents: café."
    task(root, fake, "needs_planner", needs={"kind": "owner", "detail": detail, "options": ["a", "b"]})
    _, text = run(capsys)
    assert detail in text


def test_due_decision_keeps_saved_note(env, capsys):
    root, _ = env
    saved(root, state="put_off", to="0012", note="Keep this saved explanation.")
    _, text = run(capsys)
    assert "Keep this saved explanation." in text
    assert "put off to brief 0012, which has come" in text


@pytest.mark.parametrize("payload", [{}, {"door": "unknown"}, []])
def test_damaged_handoff_falls_back_to_owner(env, capsys, payload):
    root, fake = env
    task(root, fake, reason=READY, handoffs=["a-build"])
    write(root, ".sousbot/runs/brief-0013/handoffs/a-build.json", payload)
    pr(fake)
    code, data = view(capsys)
    assert code == 1
    assert data["waiting"][0]["next_actor"] == "waits for your merge"
    assert any("handoff" in error for error in data["unread"])


@pytest.mark.parametrize("local_status", ["done", "merged"])
def test_github_open_overrides_local_finish(env, capsys, local_status):
    root, fake = env
    task(root, fake, local_status, reason="merged locally")
    pr(fake)
    code, data = view(capsys)
    assert code == 0
    assert data["tasks"][0]["status"] == "open"
    assert data["waiting"][0]["status"] == "open"
    assert data["tasks"][0]["local_status"] == local_status


@pytest.mark.parametrize("fields", [{"status": []}, {"needs": ["not an object"]}])
def test_damaged_task_shape(env, capsys, fields):
    root, _ = env
    write(root, ".sousbot/runs/brief-0013/state.json", {"tasks": {"a": fields}})
    code, data = view(capsys)
    assert code == 1
    assert any("state.json" in error for error in data["unread"])


def test_planning_document_confirmed_absent(env, capsys):
    root, _ = env
    passed(root, "0014")
    code, text = run(capsys)
    assert code == 0
    assert "Brief: 0014" in text and "Brief 0014: being planned." in text
    code, data = view(capsys)
    assert code == 0 and data["unread"] == []


@pytest.mark.parametrize("worker", [123, {"events": 123}])
def test_damaged_worker_keeps_other_evidence(env, capsys, worker):
    root, fake = env
    saved(root)
    task(root, fake, "running", worker=worker)
    code, text = run(capsys)
    assert code == 1
    assert "state.json" in text and "worker" in text
    assert "Choose café storage" in text


@pytest.mark.parametrize("fields", [
    {"advisor_verdicts": [None]}, {"advisor_voids": [None]},
    {"advisor_verdicts": 123}, {"handoffs": [None]},
    {"advisor_verdicts": [{}]}, {"advisor_voids": [{}]},
    {"advisor_verdicts": [{"head": "head", "verdict": "unknown"}]},
    {"advisor_verdicts": [{"head": 123, "verdict": "merge"}]},
    {"advisor_voids": [{"head": 123}]},
    {"advisor_verdicts": [{"head": "older", "verdict": "unknown"}]},
])
def test_damaged_advisor_records_wait_for_owner(env, capsys, fields):
    root, fake = env
    task(root, fake, reason=READY, **fields)
    pr(fake)
    code, text = run(capsys)
    assert code == 1
    assert "waits for your merge" in text
    assert "advisor's verdict or your merge" not in text
    assert "handoffs or advisor records" in text
    code, data = view(capsys)
    assert code == 1
    assert data["waiting"][0]["next_actor"] == "waits for your merge"
    assert any("handoffs or advisor records" in error for error in data["unread"])


@pytest.mark.parametrize("timestamp", [123, 0, [], {}])
def test_non_text_log_time_keeps_other_evidence(env, capsys, timestamp):
    root, _ = env
    saved(root)
    path = root / ".sousbot/runs/brief-0013/run-log.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"at": timestamp}) + "\n", encoding="utf-8")
    code, text = run(capsys)
    assert code == 1
    assert "could not read brief 0013 run log time: timestamp must be text" in text
    assert "Choose café storage" in text
    code, data = view(capsys)
    assert code == 1 and data["last_moved"]["source"] == "saved decision"


def test_log_unicode_separator_is_not_a_line_break(env, capsys):
    root, _ = env
    record = {"at": "2026-12-05T00:00:00Z", "type": "brake", "reason": "Check\u2028again"}
    path = root / ".sousbot/runs/brief-0013/run-log.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    code, data = view(capsys)
    assert code == 0 and data["unread"] == []
    assert data["last_moved"]["detail"] == record
    code, text = run(capsys)
    assert code == 0 and record["reason"] in text


@pytest.mark.parametrize("denied", ["folder", "state"])
def test_run_access_denied_keeps_other_evidence(env, capsys, monkeypatch, denied):
    from sousbot import status
    root, fake = env
    saved(root)
    state = task(root, fake, reason="local stop")
    if denied == "folder":
        original = status.os.scandir

        def scandir(path):
            if Path(path) == root / ".sousbot/runs":
                raise PermissionError("listing denied")
            return original(path)

        monkeypatch.setattr(status.os, "scandir", scandir)
        expected = "could not read .sousbot/runs: listing denied"
    else:
        original = Path.read_text

        def read_text(path, *args, **kwargs):
            if path == state:
                raise PermissionError("state access denied")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read_text)
        expected = "could not read .sousbot/runs/brief-0013/state.json: state access denied"
    code, text = run(capsys)
    assert code == 1 and expected in text
    assert "Project: acme/app" in text and "Choose café storage" in text
    code, data = view(capsys)
    assert code == 1 and expected in data["unread"]


def test_unread_question_folder_path_and_checkpoint(env, capsys, monkeypatch):
    root, _ = env
    (root / ".sousbot/planner/checkpoints/10-approval").mkdir(parents=True)
    monkeypatch.setattr("sousbot.status.read_questions", lambda *a, **k: (
        [], 0, set(), [(root / ".sousbot/questions", "listing denied")]))
    code, text = run(capsys)
    assert code == 1
    assert "could not read .sousbot/questions: listing denied" in text
    assert "Some saved questions could not be read; an open one may be missing here." in text
    assert "a round is being prepared or was not saved" not in text
    code, data = view(capsys)
    assert code == 1
    assert "could not read .sousbot/questions: listing denied" in data["unread"]
    assert not any("a round is being prepared" in note for note in data["notes"])


def test_plain_log_movement_is_short_and_json_keeps_record(env, capsys):
    root, _ = env
    record = dict(at="2026-12-05T00:00:00Z", type="brake", role="builder",
                  task="a", reason="budget used", usage={"turns": 10}, other="extra log data")
    path = root / ".sousbot/runs/brief-0013/run-log.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    code, text = run(capsys)
    assert code == 0
    assert ("When the run last moved: 2026-12-05T00:00:00Z; brief 0013; "
            "run log: brake; builder; a; budget used") in text
    assert "extra log data" not in text and "usage" not in text
    code, data = view(capsys)
    assert code == 0 and data["last_moved"]["detail"] == record


@pytest.mark.parametrize("part,operation", [
    (part, operation) for part in ("log", "STOP", "tasks", "worker")
    for operation in ("stat", "read")
] + [("handoff", "read")])
def test_denied_local_file_keeps_readable_facts(env, capsys, monkeypatch, part, operation):
    root, fake = env
    saved(root)
    if part == "tasks":
        original_main_file = github.main_file

        def main_file(slug, path):
            if path == "docs/briefs/0013-tasks.json":
                raise github.GitHubError("task list unavailable")
            return original_main_file(slug, path)

        monkeypatch.setattr(github, "main_file", main_file)
    fields = dict(reason=READY, handoffs=["a-build"])
    if part == "worker":
        fields = dict(worker={"events": str(root / "worker-events.jsonl")})
    task(root, fake, "running" if part == "worker" else "stopped", **fields)
    pr(fake)
    targets = {
        "log": (".sousbot/runs/brief-0013/run-log.jsonl", "brief 0013 run-log.jsonl"),
        "STOP": ("STOP", "STOP"),
        "tasks": ("docs/briefs/0013-tasks.json", "docs/briefs/0013-tasks.json"),
        "handoff": (".sousbot/runs/brief-0013/handoffs/a-build.json", "0013/a handoffs or advisor records"),
        "worker": ("worker-events.jsonl", "task a run activity"),
    }
    relative, label = targets[part]
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if part != "tasks":
        target.write_text('{"door": "two-way"}\n', encoding="utf-8")
    # Worker event reads use open(), while the other readers use read_text().
    import builtins
    method = "stat" if operation == "stat" else ("open" if part == "worker" else "read_text")
    owner = builtins if method == "open" else Path
    original = getattr(owner, method)

    def denied(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError(f"{part} {operation} denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(owner, method, denied)
    expected = f"could not read {label}: {part} {operation} denied"
    code, text = run(capsys)
    assert code == 1 and expected in text
    assert "Project: acme/app" in text and "Choose café storage" in text
    assert "PR #1" in text
    code, data = view(capsys)
    assert code == 1 and expected in data["unread"]
    assert data["project"] == "acme/app"
    assert any(item.get("reference") == "0013-01#1" for item in data["waiting"])
    assert any(item.get("pr", {}).get("number") == 1 for item in data["waiting"])
    if part == "handoff":
        assert data["waiting"][0]["next_actor"] == "waits for your merge"


@pytest.mark.parametrize("operation", ["listing", "metadata"])
def test_denied_checkpoint_keeps_readable_facts(env, capsys, monkeypatch, operation):
    root, _ = env
    saved(root)
    folder = root / ".sousbot/planner/checkpoints"
    checkpoint = folder / "10-approval"
    checkpoint.mkdir(parents=True)
    method = "iterdir" if operation == "listing" else "stat"
    target = folder if operation == "listing" else checkpoint
    original = getattr(Path, method)

    def denied(path, *args, **kwargs):
        if path == target:
            raise PermissionError("checkpoint denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, method, denied)
    label = "folder names" if operation == "listing" else "10-approval"
    expected = f"could not read planner checkpoint {label}: checkpoint denied"
    code, text = run(capsys)
    assert code == 1 and expected in text
    assert "Project: acme/app" in text and "Choose café storage" in text
    code, data = view(capsys)
    assert code == 1 and expected in data["unread"]
    assert data["project"] == "acme/app" and data["waiting"][0]["title"] == "Choose café storage"


EMPTY_WAITING = ("Found nothing in the saved questions, tasks and pull requests it could read. "
                 "A question asked only in a chat does not show here.")


def test_merged_entry_discards_local_review(env, capsys, monkeypatch):
    root, fake = env
    task(root, fake, reason=READY, step="pr_open", brake="stop_task",
         needs={"kind": "owner", "detail": "Old owner question"})
    pr(fake, merged=True)
    data = status.collect(root)
    assert data["unread"] == []
    entry = data["tasks"][0]
    assert set(entry) == {"kind", "task", "level", "status", "pr"}
    expected = "a [stop]: merged; PR #1: Change 1 https://github.com/acme/app/pull/1"
    assert status.render(data).split("\nTasks\n")[1] == expected
    code, output = view(capsys)
    assert code == 0 and output["tasks"] == [entry]
    # The open list can predate the merge that the history read observes.
    monkeypatch.setattr(github, "open_main_prs", lambda slug: fake.state()["pulls"])
    data = status.collect(root)
    assert data["waiting"] == [] and data["tasks"] == [entry]
    assert status.render(data).split("\nTasks\n")[1] == expected
    code, output = view(capsys)
    assert code == 0 and output["waiting"] == [] and output["tasks"] == [entry]


@pytest.mark.parametrize("unread", [False, True])
def test_draft_task_list_only_when_main_unreadable(env, capsys, monkeypatch, unread):
    root, _ = env
    write(root, "docs/briefs/0013-tasks.json", {"tasks": [{"id": "draft", "level": "go"}]})
    if unread:
        original = github.main_file

        def main_file(slug, path):
            if path == "docs/briefs/0013-tasks.json":
                raise github.GitHubError("task list unavailable")
            return original(slug, path)

        monkeypatch.setattr(github, "main_file", main_file)
    data = status.collect(root)
    text = status.render(data)
    if unread:
        assert [t["task"] for t in data["tasks"]] == ["draft"]
        assert "Tasks come from a draft on this computer." in text
        assert "could not read docs/briefs/0013-tasks.json on main: task list unavailable" in text
    else:
        assert data["tasks"] == []
        assert "Brief 0013: being planned." in text
        assert "draft" not in text
    code, output = view(capsys)
    assert code == int(unread) and output["tasks"] == data["tasks"]
    if not unread:
        write(root, ".sousbot/runs/brief-0013/state.json", {"tasks": {
            "local": {"status": "stopped", "level": "stop", "reason": "Saved local work"}}})
        data = status.collect(root)
        assert [item["task"] for item in data["tasks"]] == ["local"]
        assert "Brief 0013: being planned." in status.render(data)
        code, output = view(capsys)
        assert code == 0 and output["tasks"] == data["tasks"]


@pytest.mark.parametrize("box", [False, True])
def test_empty_waiting_exact_words(env, capsys, box):
    root, fake = env
    if box:
        state = fake.state()
        state["comments"] = {"1": [{"id": 1, "body": "Brief 0012\n- [ ] in real use?",
                                    "author_association": "OWNER"}]}
        fake.set(state)
    data = status.collect(root)
    text = status.render(data)
    expected = EMPTY_WAITING + (" Open real-use boxes are listed below." if box else "")
    assert text.split("Waiting for you\n")[1].split("\nTasks")[0] == expected
    code, output = view(capsys)
    assert code == 0 and output["waiting"] == data["waiting"]
    saved(root)
    data = status.collect(root)
    text = status.render(data)
    assert EMPTY_WAITING not in text
    assert "Open real-use boxes are listed below." not in text
    code, output = view(capsys)
    assert code == 0 and output["waiting"] == data["waiting"]


def older_task(root, fake, *, local_status="stopped", closed_brief=False):
    passed(root)
    state = fake.state()
    state["contents"]["docs/briefs/0012-old.md"] = "Status: Done\n" if closed_brief else "Status: Building\n"
    fake.set(state)
    write(root, ".sousbot/runs/brief-0012/state.json", {"tasks": {"old": {
        "status": local_status, "level": "stop", "reason": "Older task needs checking",
        "pid": 999999, "step": "build"}}})


@pytest.mark.parametrize("local_status", ["stopped", "failed", "needs_planner", "running"])
def test_older_unfinished_task_waits(env, capsys, monkeypatch, local_status):
    root, fake = env
    older_task(root, fake, local_status=local_status)
    monkeypatch.setattr("sousbot.taskcmd.pid_alive", lambda pid: False)
    data = status.collect(root)
    assert data["unread"] == []
    item = data["waiting"][0]
    assert item["brief"] == "0012" and item["task"] == "old"
    assert item["status"] == ("failed" if local_status == "running" else local_status)
    assert "brief 0012; old [stop]" in status.render(data)
    code, output = view(capsys)
    assert code == 0 and output["waiting"][0] == item


@pytest.mark.parametrize("case", ["closed", "merged", "open_pr"])
def test_older_task_not_duplicated_or_finished(env, capsys, case):
    root, fake = env
    older_task(root, fake)
    assert status.collect(root)["waiting"][0]["task"] == "old"
    if case == "closed":
        state = fake.state()
        state["contents"]["docs/briefs/0012-old.md"] = "Status: Done\n"
        fake.set(state)
    if case != "closed":
        pr(fake, branch="task/0012-old", merged=case == "merged")
    data = status.collect(root)
    assert data["unread"] == []
    if case == "open_pr":
        assert len(data["waiting"]) == 1 and data["waiting"][0]["pr"]["number"] == 1
    else:
        assert data["waiting"] == []
    code, text = run(capsys)
    assert code == 0
    assert "Older task needs checking" not in text


@pytest.mark.parametrize("failure", ["history", "briefs"])
def test_older_task_unread_evidence(env, capsys, monkeypatch, failure):
    root, fake = env
    older_task(root, fake)
    original = github.gh_api

    def api(endpoint, **kwargs):
        fields = kwargs.get("fields", {})
        if failure == "history" and fields.get("head") == "acme:task/0012-old":
            raise github.GitHubError("history unavailable")
        if failure == "briefs" and "/contents/docs/briefs" in endpoint:
            raise github.GitHubError("briefs unavailable")
        return original(endpoint, **kwargs)

    monkeypatch.setattr(github, "gh_api", api)
    data = status.collect(root)
    text = status.render(data)
    if failure == "history":
        assert data["waiting"][0]["task"] == "old"
        assert "could not check on GitHub whether it is merged" in text
        assert any("old pull requests" in line for line in data["unread"])
    else:
        assert data["waiting"] == []
        assert ("could not check whether these briefs are closed; their unfinished tasks "
                "are not listed: 0012") in text
    code, output = view(capsys)
    assert code == 1 and output["unread"] == data["unread"]


def test_version_identifies_project_copy(env, capsys, monkeypatch):
    root, _ = env
    for own_copy in (True, False):
        monkeypatch.setattr(status, "__file__", str((root if own_copy else root.parent) / "src/sousbot/status.py"))
        data = status.collect(root)
        expected = f"sousbot {data['version']}"
        if own_copy:
            expected += " (this project's own copy, not the one installed for you)"
        assert status.render(data).splitlines()[1] == expected
        code, text = run(capsys)
        assert code == 0 and text.splitlines()[1] == expected


def test_equal_closed_decision_times_use_saved_order(env, capsys):
    root, _ = env
    path = saved(root, state="answered")
    record = json.loads(path.read_text(encoding="utf-8"))
    record["decisions"].extend(dict(record["decisions"][0], number=n) for n in (2, 3))
    path.write_text(json.dumps(record), encoding="utf-8")
    data = status.collect(root)
    assert data["last_moved"]["detail"] == "0013-01#3: answered"
    assert "closed decision: 0013-01#3: answered" in status.render(data)
    code, output = view(capsys)
    assert code == 0 and output["last_moved"] == data["last_moved"]


@pytest.mark.parametrize("failure", ["open_list", "task_history"])
def test_single_pr_read_failure(env, capsys, monkeypatch, failure):
    root, fake = env
    task(root, fake, reason="Retain readable task")
    pr(fake)
    original = github.gh_api

    def api(endpoint, **kwargs):
        fields = kwargs.get("fields", {})
        if endpoint == "repos/acme/app/pulls" and (
            (failure == "open_list" and fields.get("state") == "open") or
            (failure == "task_history" and fields.get("head") == "acme:task/0013-a")
        ):
            raise github.GitHubError("single read failed")
        return original(endpoint, **kwargs)

    monkeypatch.setattr(github, "gh_api", api)
    data = status.collect(root)
    expected = ("could not read open pull requests on GitHub: single read failed"
                if failure == "open_list" else "could not read task a pull requests: single read failed")
    assert data["unread"] == [expected]
    assert expected in status.render(data)
    code, text = run(capsys)
    assert code == 1 and expected in text and "Retain readable task" in text
    code, output = view(capsys)
    assert code == 1 and output["unread"] == [expected]
