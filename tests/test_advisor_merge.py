"""Advisor merge contract tests, version 1, with offline GitHub evidence."""

import json
from types import SimpleNamespace

import pytest

from sousbot import advise, github, gitops, merge
from sousbot.cli import main
from sousbot.state import iso, now
from test_codex_review import marker
from test_merge import codex_findings

CHARTER = "Advisor under the charter: merged; loosens a guard: no"


@pytest.fixture
def eligible(merge_engine, fake_gh, monkeypatch):
    engine = merge_engine
    engine.update(status="stopped", level="stop", tasks_file="0001-tasks.json",
                  advisor_verdicts=[{"head": "head", "tree": "tree", "verdict": "merge",
                                     "at": "2026-01-01T00:00:00Z"}])
    approved = {"tasks": [{"id": "a", "level": "stop", "loosens_guard": False}]}
    shows = []

    def git(root, *args, **kwargs):
        shows.append(args)
        if args == ("fetch", "origin", "main"):
            return SimpleNamespace(stdout="")
        assert args == ("show", "origin/main:0001-tasks.json")
        return SimpleNamespace(stdout=json.dumps(approved))

    monkeypatch.setattr(gitops, "git", git)
    original_api = github.gh_api

    def api(path, **kwargs):
        if path == "repos/acme/app/commits/merged-commit":
            return {"commit": {"message": "Task update\n\nMerged by the runner on the advisor's verdict"}}
        return original_api(path, **kwargs)

    monkeypatch.setattr(github, "gh_api", api)
    monkeypatch.setattr(merge, "remove_worktree", lambda engine: [])
    original_list = github.api_list
    files = ["app.py"]
    monkeypatch.setattr(github, "api_list", lambda path, **kw: (
        [f if isinstance(f, dict) else {"filename": f} for f in files] if path.endswith("/files")
        else original_list(path, **kw)))
    original_comment = github.comment

    def comment(slug, number, body):
        original_comment(slug, number, body)
        data = fake_gh.state()
        data["comments"][str(number)][-1]["created_at"] = iso(now())
        fake_gh.set(data)

    monkeypatch.setattr(github, "comment", comment)
    data = fake_gh.state()
    data["comments"]["1"] = [marker()]
    data["pulls"][0]["merge_commit_sha"] = "merged-commit"
    fake_gh.set(data)
    report = engine.store.path / "advisor/a-head.md"
    report.parent.mkdir()
    report.write_text("Advisor report version 1\nReviewed.", encoding="utf-8")
    return engine, approved, files, report, shows


def run(eligible):
    return advise.advisor_merge(eligible[0])


def test_merge_records_pinned_head_and_finishes(eligible, fake_gh):
    run(eligible)
    engine, _, _, _, shows = eligible
    assert shows == [("fetch", "origin", "main"), ("show", "origin/main:0001-tasks.json")]
    assert engine.state()["status"] == "done"
    assert fake_gh.state()["merge_payload"] == {
        "merge_method": "squash", "sha": "head",
        "commit_message": "Merged by the runner on the advisor's verdict"}
    assert [c["body"] for c in fake_gh.state()["comments"]["1"]].count(CHARTER) == 1
    records = [r for r in engine.store.read_log() if r["type"].startswith("advisor_merge")]
    assert [r["type"] for r in records] == ["advisor_merge_attempt", "advisor_merge"]
    assert records[1] == {"type": "advisor_merge", "task": "a", "pr": 1,
                          "head": "head", "tree": "tree", "merge_commit": "merged-commit",
                          "at": records[1]["at"]}
    writes = [c for c in fake_gh.calls() if c["method"] != "GET" and c["path"] != "graphql"]
    assert writes[0]["payload"]["body"] == CHARTER
    assert writes[1]["path"].endswith("/merge")


@pytest.mark.parametrize("settlement", ["accepted", "resolved"])
def test_settled_codex_findings_are_eligible_without_settlement_writes(eligible, fake_gh, settlement):
    codex_findings(fake_gh, [42], resolved={42} if settlement == "resolved" else ())
    if settlement == "accepted":
        eligible[0].update(codex_accepted=[{"comment_id": 42, "decision": "accept", "reason": "Later"}])
    run(eligible)
    assert eligible[0].state()["status"] == "done"
    assert not fake_gh.state().get("replies")
    assert not fake_gh.state().get("resolved")


def test_refusal_does_not_settle_accepted_findings(eligible, fake_gh):
    codex_findings(fake_gh, [42])
    eligible[0].update(brake="budget", codex_accepted=[{"comment_id": 42, "decision": "accept"}])
    with pytest.raises(advise.AdviseError, match="brake"):
        run(eligible)
    assert not fake_gh.state().get("replies")
    assert not fake_gh.state().get("resolved")


@pytest.mark.parametrize("case,expected", [
    ("running", "stopped"), ("closed", "open"), ("no_pr", "PR"),
    ("go", "stop"), ("guard", "loosens_guard"), ("missing_guard", "loosens_guard"),
    ("working_tree", "loosens_guard"), ("hold", "verdict"), ("void", "void"),
    ("new_head", "verdict"), ("verdict_tree", "tree"), ("reviewed_tree", "tree"),
    ("one_way", "one-way"), ("docs/advisor.md", "advisor"),
    ("docs/advisor-notes.md", "advisor"), ("agents/advisor.md", "advisor"),
    ("unsettled", "settled"), ("push", "latest push"), ("push_time", "time"),
    ("recheck", "recheck"), ("ci", "CI"), ("ci_failed", "CI"),
    ("absent", "Codex"), ("running_review", "Codex"), ("failed_review", "Codex"),
    ("timeout_review", "Codex"), ("P0", "Codex"), ("P1", "Codex"),
    ("STOP", "STOP"), ("brake", "brake"), ("missing_report", "report"),
    ("switched_report", "switched"),
])
def test_each_gate_refuses_without_writes(eligible, fake_gh, case, expected):
    engine, approved, files, report, _ = eligible
    data = fake_gh.state()
    if case == "running":
        engine.update(status="running")
    elif case == "closed":
        data["pulls"][0]["state"] = "closed"
    elif case == "no_pr":
        engine.update(pr=None)
    elif case == "go":
        approved["tasks"][0]["level"] = "go"
    elif case in ("guard", "working_tree"):
        approved["tasks"][0]["loosens_guard"] = True
        (engine.repo_root / "0001-tasks.json").write_text(
            '{"tasks":[{"id":"a","level":"stop","loosens_guard":false}]}', encoding="utf-8")
    elif case == "missing_guard":
        del approved["tasks"][0]["loosens_guard"]
    elif case == "hold":
        engine.update(advisor_verdicts=[{"head": "head", "tree": "tree", "verdict": "hold"}])
    elif case == "void":
        engine.update(advisor_voids=[{"head": "head"}])
    elif case == "new_head":
        data["pulls"][0]["head"]["sha"] = "new"
    elif case == "verdict_tree":
        verdict = engine.state()["advisor_verdicts"][0]
        engine.update(advisor_verdicts=[dict(verdict, tree="different")])
    elif case == "reviewed_tree":
        engine.update(reviewed_tree="different")
    elif case == "one_way":
        stem = engine.state()["handoffs"][0]
        handoff = engine.load_handoff(stem)
        handoff.update(role="builder", door="one-way", fix_round=0)
        (engine.store.handoffs_dir / "earlier-round.json").write_text(json.dumps(handoff), encoding="utf-8")
        engine.update(handoffs=["earlier-round", *engine.state()["handoffs"]])
    elif case in ("docs/advisor.md", "docs/advisor-notes.md", "agents/advisor.md"):
        files.append(case)
    elif case == "unsettled":
        engine.update(reviewed_handoff=None)
    elif case == "push":
        engine.update(pushed_sha="other")
    elif case == "push_time":
        engine.update(pushed_at=None)
    elif case == "recheck":
        engine.update(last_recheck={"verified": "no"})
    elif case in ("ci", "ci_failed"):
        value = "pending" if case == "ci" else "failure"
        data["ci"] = {"state": value, "statuses": [{"state": value}]}
    elif case == "absent":
        data["comments"]["1"] = []
    elif case == "running_review":
        data["comments"]["1"] = [marker(status="running")]
    elif case == "failed_review":
        data["comments"]["1"] = [marker(status="failed", reason="quota")]
    elif case == "timeout_review":
        data["comments"]["1"] = []
        engine.update(codex_started_sha="head", pushed_at="2020-01-01T00:00:00Z")
    elif case in ("P0", "P1"):
        data["comments"]["1"] = [marker(unresolved=True)]
        data["review_comments"] = [{"id": 42, "commit_id": "head",
                                   "user": {"login": "chatgpt-codex-connector[bot]"},
                                   "body": f"[{case}] Fix this"}]
    elif case == "STOP":
        (engine.repo_root / "STOP").write_text("Stop version 1", encoding="utf-8")
    elif case == "brake":
        engine.update(brake="budget")
    elif case == "missing_report":
        report.unlink()
    elif case == "switched_report":
        report.write_text("⚠ This agent switched to another model", encoding="utf-8")
    fake_gh.set(data)
    before = engine.store.read_log()
    with pytest.raises(advise.AdviseError, match=expected):
        run(eligible)
    assert engine.store.read_log() == before
    assert all(c["method"] == "GET" or (c["path"] == "graphql" and "mutation" not in c["payload"]["query"])
               for c in fake_gh.calls())


@pytest.mark.parametrize("raw_guard", ["null", "0", '"false"'])
def test_non_boolean_guard_refuses_without_writes(eligible, fake_gh, monkeypatch, capsys, raw_guard):
    from sousbot import cli

    engine = eligible[0]

    def git(root, *args, **kwargs):
        if args == ("fetch", "origin", "main"):
            return SimpleNamespace(stdout="")
        assert args == ("show", "origin/main:0001-tasks.json")
        return SimpleNamespace(stdout=(
            '{"tasks":[{"id":"a","level":"stop","loosens_guard":' + raw_guard + '}]}'))

    monkeypatch.setattr(gitops, "git", git)
    monkeypatch.setattr(cli, "find_repo_root", lambda root: engine.repo_root)
    monkeypatch.setattr(cli, "find_store_for_task", lambda root, task: engine.store)
    before = {p.relative_to(engine.store.path): p.read_bytes()
              for p in engine.store.path.rglob("*") if p.is_file()}
    with pytest.raises(SystemExit) as exc:
        main(["task", "advisor-merge", "a"])
    assert exc.value.code == 1
    assert capsys.readouterr().out.strip() == (
        "advisor command refused: approved task must have level stop and loosens_guard false in origin/main")
    assert {p.relative_to(engine.store.path): p.read_bytes()
            for p in engine.store.path.rglob("*") if p.is_file()} == before
    assert all(c["method"] == "GET" or (c["path"] == "graphql" and "mutation" not in c["payload"]["query"])
               for c in fake_gh.calls())


def test_lists_multiple_failed_conditions(eligible):
    eligible[0].update(status="running", brake="budget", last_recheck={})
    eligible[3].unlink()
    with pytest.raises(advise.AdviseError) as exc:
        run(eligible)
    for text in ("stopped", "brake", "recheck", "report"):
        assert text in str(exc.value)


@pytest.mark.parametrize("protected", sorted(advise.ADVISOR_FILES))
@pytest.mark.parametrize("path_key", ["filename", "previous_filename"])
def test_advisor_file_renames_refuse_without_writes(eligible, fake_gh, protected, path_key):
    engine, _, files, _, _ = eligible
    renamed = {"status": "renamed", "filename": "docs/renamed.md",
               "previous_filename": "docs/old.md"}
    renamed[path_key] = protected
    files[:] = [renamed]
    before = engine.store.read_log()
    with pytest.raises(advise.AdviseError, match=f"PR changes advisor files: {protected}"):
        run(eligible)
    assert engine.store.read_log() == before
    assert all(c["method"] == "GET" or (c["path"] == "graphql" and "mutation" not in c["payload"]["query"])
               for c in fake_gh.calls())


def test_missing_push_time_key_refuses_without_exception(eligible):
    engine = eligible[0]
    state = engine.state()
    del state["pushed_at"]
    engine.store.replace_task("a", state)
    with pytest.raises(advise.AdviseError, match="time is unknown"):
        run(eligible)


def test_resume_does_not_repeat_comment(eligible, fake_gh):
    data = fake_gh.state()
    data["fail"] = [{"method": "PUT", "path": "/merge", "times": 1}]
    fake_gh.set(data)
    with pytest.raises(github.GitHubError):
        run(eligible)
    run(eligible)
    assert [c["body"] for c in fake_gh.state()["comments"]["1"]].count(CHARTER) == 1


def test_resume_reuses_comment_when_verdict_attempt_and_comment_times_equal(eligible, fake_gh,
                                                                         monkeypatch):
    from sousbot.state import parse_iso

    timestamp = eligible[0].state()["advisor_verdicts"][0]["at"]
    monkeypatch.setattr(advise, "now", lambda: parse_iso(timestamp))
    data = fake_gh.state()
    data["fail"] = [{"method": "PUT", "path": "/merge", "times": 2}]
    fake_gh.set(data)
    with pytest.raises(github.GitHubError):
        run(eligible)
    data = fake_gh.state()
    charter = next(c for c in data["comments"]["1"] if c["body"] == CHARTER)
    charter["created_at"] = timestamp
    fake_gh.set(data)
    monkeypatch.setattr(advise, "now", lambda: parse_iso("2026-01-02T00:00:00Z"))
    with pytest.raises(github.GitHubError):
        run(eligible)
    run(eligible)
    assert [c["body"] for c in fake_gh.state()["comments"]["1"]].count(CHARTER) == 1
    attempts = [r for r in eligible[0].store.read_log() if r["type"] == "advisor_merge_attempt"]
    assert len(attempts) == 1
    assert attempts[0]["at"] == timestamp


@pytest.mark.parametrize("body,created_at,reused", [
    (CHARTER, "2026-01-02T00:00:00Z", True),
    (CHARTER, "2026-01-01T00:00:01Z", True),
    (CHARTER, "2025-01-01T00:00:00Z", False),
    (f"Quoted: {CHARTER}", "2026-01-02T00:00:00Z", False),
])
def test_only_exact_comment_since_verdict_is_reused(eligible, fake_gh, body, created_at, reused):
    eligible[0].store.append_log({"type": "advisor_merge_attempt", "task": "a", "pr": 1,
                                  "head": "head", "at": "2026-01-02T00:00:00Z"})
    data = fake_gh.state()
    data["comments"]["1"].append({"body": body, "created_at": created_at})
    fake_gh.set(data)
    run(eligible)
    posted = [c for c in fake_gh.calls() if c["method"] == "POST" and c["path"].endswith("/comments")]
    assert len(posted) == (0 if reused else 1)


def test_lost_merge_answer_recovers_and_does_not_duplicate_record(eligible, fake_gh, monkeypatch):
    original = github.gh_api

    def lose_answer(path, **kwargs):
        result = original(path, **kwargs)
        if kwargs.get("method") == "PUT":
            raise github.GitHubError("merge answer lost")
        return result

    monkeypatch.setattr(github, "gh_api", lose_answer)
    with pytest.raises(github.GitHubError, match="answer lost"):
        run(eligible)
    assert fake_gh.state()["pulls"][0]["merged"]
    assert not any(r["type"] == "advisor_merge" for r in eligible[0].store.read_log())
    run(eligible)
    run(eligible)
    assert len([r for r in eligible[0].store.read_log() if r["type"] == "advisor_merge"]) == 1
    assert [c["body"] for c in fake_gh.state()["comments"]["1"]].count(CHARTER) == 1


@pytest.mark.parametrize("change", [{"head": "other"}, {"task": "other"}, {"pr": 2}])
def test_recovery_refuses_unrelated_attempt(eligible, fake_gh, change):
    eligible[0].store.append_log({"type": "advisor_merge_attempt", "task": "a", "pr": 1,
                                  "head": "head", **change})
    data = fake_gh.state()
    data["pulls"][0].update(merged=True, state="closed")
    fake_gh.set(data)
    with pytest.raises(advise.AdviseError, match="attempt"):
        run(eligible)


@pytest.mark.parametrize("attempt", [True, False])
def test_already_merged_requires_matching_attempt(eligible, fake_gh, attempt):
    engine = eligible[0]
    if attempt:
        engine.store.append_log({"type": "advisor_merge_attempt", "task": "a", "pr": 1, "head": "head"})
    data = fake_gh.state()
    data["pulls"][0].update(merged=True, state="closed")
    fake_gh.set(data)
    if attempt:
        run(eligible)
        assert engine.state()["status"] == "done"
        assert engine.store.read_log()[-1]["merge_commit"] == "merged-commit"
    else:
        with pytest.raises(advise.AdviseError, match="attempt"):
            run(eligible)
        assert all(c["method"] == "GET" or (c["path"] == "graphql" and "mutation" not in c["payload"]["query"])
               for c in fake_gh.calls())


def test_cli_registers_advisor_merge(eligible, monkeypatch, capsys):
    from sousbot import cli
    engine = eligible[0]
    monkeypatch.setattr(cli, "find_repo_root", lambda root: engine.repo_root)
    monkeypatch.setattr(cli, "find_store_for_task", lambda root, task: engine.store)
    monkeypatch.setattr(advise, "merge_task", lambda store, task: run(eligible))
    with pytest.raises(SystemExit) as exc:
        main(["task", "advisor-merge", "a"])
    assert exc.value.code == 0
    assert "a" in capsys.readouterr().out


def test_cli_uses_saved_context_and_prints_all_refusals(eligible, monkeypatch, capsys):
    from sousbot import cli

    engine = eligible[0]
    monkeypatch.setattr(cli, "find_repo_root", lambda root: engine.repo_root)
    monkeypatch.setattr(cli, "find_store_for_task", lambda root, task: engine.store)
    engine.update(brake="budget", last_recheck={})
    eligible[3].unlink()
    with pytest.raises(SystemExit) as exc:
        main(["task", "advisor-merge", "a"])
    assert exc.value.code == 1
    text = capsys.readouterr().out
    for failed in ("brake", "recheck", "report"):
        assert failed in text


@pytest.mark.parametrize("fails", [False, True])
def test_fetch_checks_changed_remote_task_list(eligible, fake_gh, monkeypatch, fails):
    engine, approved, _, _, _ = eligible
    original = gitops.git

    def git(root, *args, **kwargs):
        if args == ("fetch", "origin", "main"):
            if fails:
                raise gitops.GitError("fetch failed")
            approved["tasks"][0]["loosens_guard"] = True
        return original(root, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", git)
    before = engine.store.read_log()
    with pytest.raises(advise.AdviseError, match="fetch" if fails else "loosens_guard"):
        run(eligible)
    assert engine.store.read_log() == before
    assert all(c["method"] == "GET" or (
        c["path"] == "graphql" and "mutation" not in c["payload"]["query"])
        for c in fake_gh.calls())


def test_manual_merge_after_attempt_is_not_advisor_merge(eligible, fake_gh, monkeypatch, capsys):
    engine = eligible[0]
    engine.store.append_log({"type": "advisor_merge_attempt", "task": "a", "pr": 1, "head": "head"})
    data = fake_gh.state()
    data["pulls"][0].update(merged=True, state="closed")
    fake_gh.set(data)
    original = github.gh_api

    def api(path, **kwargs):
        if path == "repos/acme/app/commits/merged-commit":
            return {"commit": {"message": "Merged by the owner"}}
        return original(path, **kwargs)

    monkeypatch.setattr(github, "gh_api", api)
    before = engine.store.read_log()
    run(eligible)
    assert "PR was merged outside the advisor path" in capsys.readouterr().out
    assert engine.store.read_log() == before
    assert engine.state()["status"] == "stopped"
    assert all(c["method"] == "GET" for c in fake_gh.calls())


@pytest.mark.parametrize("way", ["older_thumbs", "moved_inline", "earlier_same_commit"])
def test_advisor_stale_review_never_merges(eligible, fake_gh, unsafe_review_payload, way):
    payload = unsafe_review_payload(way, iso(merge.now()))
    data = fake_gh.state()
    data["comments"]["1"] = payload["comments"]
    data["review_comments"] = payload["inline"]
    data["reactions"] = payload["reactions"]
    fake_gh.set(data)
    before = eligible[0].store.state_path.read_bytes()
    with pytest.raises(advise.AdviseError, match="Codex"):
        run(eligible)
    assert eligible[0].store.state_path.read_bytes() == before
    assert not any(c["path"].endswith("/merge") for c in fake_gh.calls())


@pytest.mark.parametrize("completion", ["none", "open", "clean"])
def test_advisor_sees_manual_request_after_runner_stops(eligible, fake_gh, completion):
    from datetime import timedelta
    from test_merge import issue_comment
    at = merge.now() - timedelta(minutes=1)
    engine = eligible[0]
    data = fake_gh.state()
    data["comments"]["1"] = [
        issue_comment(10, iso(at - timedelta(seconds=1)), "<!-- sousbot-handoff:run/reviewer -->"),
        issue_comment(20, iso(at), "@codex review please", "other")]
    if completion != "none":
        data["comments"]["1"].append(dict(marker(unresolved=completion == "open"),
                                          updated_at=iso(at + timedelta(seconds=1))))
    fake_gh.set(data)
    if completion == "clean":
        run(eligible)
        assert engine.state()["status"] == "done"
    else:
        with pytest.raises(advise.AdviseError, match="Codex"):
            run(eligible)
        assert not any(c["path"].endswith("/merge") for c in fake_gh.calls())
    assert not engine.state().get("codex_request")
    assert not any(r["type"] == "codex_request" for r in engine.store.read_log())
