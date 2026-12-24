import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import git
from sousbot import gitops
from sousbot.engine import (
    DecisionError,
    Engine,
    apply_decision,
    find_store_for_task,
    resume_after_brake,
)
from sousbot.state import RunStore
from sousbot.stoplist import SousbotConfig
from sousbot.tasks import Task, TaskList
from sousbot.worker import CodexWorker

CHECK = """\
import pathlib, sys
p = pathlib.Path("result.txt")
sys.exit(0 if p.exists() and p.read_text().strip() == "pass" else 1)
"""
FINDING = {"advisor_decision": 0, "priority": "P1", "title": "Bug", "body": "It breaks.", "file": "app.py", "line": 3}
PASS = {"write": {"result.txt": "pass\n"}, "commands": [["python check.py", 0]]}
FAIL = {"write": {"result.txt": "fail\n"}, "output": {"claims": ['tests printed "1 passed"']}}
CLEAN = {}
WITH_FINDING = {"output": {"findings": [FINDING]}}


def make_engine(repo: Path, budget: int = 20, level: str = "go") -> Engine:
    """A task in its own worktree under .sousbot/worktrees/, as the runner makes it."""
    (repo / "check.py").write_text(CHECK, encoding="utf-8")
    (repo / ".gitignore").write_text(".sousbot/\n", encoding="utf-8")
    gitops.commit_all(repo, "add check")
    worktree = repo / ".sousbot" / "worktrees" / "t1"
    git(repo, "worktree", "add", "-q", "-b", "task/0001-t1", str(worktree))
    task = Task(
        id="t1", goal="Make the check pass.", done_when="check.py exits 0.",
        files=["result.txt"], depends_on=[], level=level,
        test_command=f'"{sys.executable}" check.py',
    )
    tasks = TaskList(path=repo / "0001-tasks.json", brief="docs/briefs/0001-x.md",
                     worker_run_budget=budget, tasks=[task])
    store = RunStore.for_brief(repo, "0001")
    store.replace_task("t1", {"status": "running", "step": "build", "fix_round": 0,
                              "level": level, "base_sha": gitops.head_sha(worktree)})
    engine = Engine(
        repo_root=repo, tasks=tasks, task=task, store=store,
        config=SousbotConfig(present=True, stop_files=["hooks/**"]),
        worktree=worktree, worker=CodexWorker(poll_seconds=0.02), use_sandbox=False,
    )
    # These tests end where the review passes; test_pr_step.py covers push and PR.
    engine.handlers["push"] = lambda state: engine.stop("review passed")
    return engine


def worker_records(engine: Engine) -> list[dict]:
    return [r for r in engine.store.read_log() if r["type"] == "worker_run"]


@pytest.mark.parametrize("role", ["builder", "reviewer", "fixer"])
@pytest.mark.parametrize("fix_round", [0, 1, 2])
def test_saving_one_way_handoff_keeps_stop_level(repo, role, fix_round):
    from sousbot.events import EventSummary
    from sousbot.handoff import build_handoff
    from sousbot.prbody import pr_body

    engine = make_engine(repo)
    handoff = build_handoff(
        task="t1", role=role, attempt=1, fix_round=fix_round,
        output={"status": "done", "summary": "Checked.", "door": "one-way",
                "blast_radius": "Task output."},
        events=EventSummary(), worker_exit="0", files_changed=[],
    )
    stem = engine.save_handoff(handoff)
    assert engine.state()["level"] == "stop"
    engine.save_handoff(dict(handoff, door="two-way"))
    assert engine.state()["level"] == "stop"
    body = pr_body(engine.task, engine.tasks, [engine.load_handoff(stem)], engine.state())
    assert f"Level: stop. One-way door set by the {role}, fix round {fix_round}." in body


OWNER_FIX = {"decision": "fix", "changes": [{"title": "Adjust result", "body": "Keep the check passing."}],
             "ruling": "Requested by the owner."}


def stopped_owner_task(project, fake_gh, level="stop"):
    from conftest import simple_task, write_tasks
    from sousbot.taskcmd import load_context, make_engine

    task = dict(simple_task("a"), level=level)
    tasks_path = write_tasks(project, [task])
    ctx = load_context(project, tasks_path, "a")
    git(project, "worktree", "add", "-q", "-b", ctx.branch, str(ctx.worktree))
    base = gitops.head_sha(ctx.worktree)
    (ctx.worktree / "result.txt").write_text("pass\n")
    gitops.commit_all(ctx.worktree, "initial task work")
    git(ctx.worktree, "push", "-q", "origin", ctx.branch)
    number = fake_gh.add_pr(ctx.branch, sha=gitops.head_sha(ctx.worktree))
    data = fake_gh.state()
    data.update(ci={"state": "success", "statuses": [{"state": "success"}]}, checks={"check_runs": []})
    fake_gh.set(data)
    ctx.store.replace_task("a", {
        "status": "stopped", "step": "pr_open", "brake": None, "reason": "ready for your review",
        "fix_round": 0, "level": level, "base_sha": base, "branch": ctx.branch,
        "pushed_sha": gitops.head_sha(ctx.worktree),
        "worktree": ctx.worktree.relative_to(project).as_posix(), "tasks_file": str(tasks_path),
        "pr": {"number": number, "url": "https://github.com/acme/app/pull/1"},
    })
    engine = make_engine(ctx)
    engine.use_sandbox = False
    engine.worker = CodexWorker(poll_seconds=0.02)
    return engine


@pytest.mark.parametrize("level", ["stop", "go"])
def test_owner_fix_runs_full_round(project, fake_gh, fake_codex, monkeypatch, level):
    # R4: previously relied on a go task merging with no review.
    engine = stopped_owner_task(project, fake_gh, level)
    fake_codex.set({"fixer": [dict(PASS, write={"result.txt": "pass\n", "fixed.txt": "fixed\n"})],
                    "reviewer": [CLEAN]})
    pushes = []
    original = gitops.git

    def observe(cwd, *args, **kwargs):
        if args[0] == "push":
            pushes.append(args)
        return original(cwd, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", observe)
    # Fake GitHub reads do not automatically learn about a push to the bare remote.
    push = engine.handlers["push"]

    def pushed(state):
        push(state)
        data = fake_gh.state()
        data["pulls"][0]["head"]["sha"] = engine.state()["pushed_sha"]
        if level == "go":
            from test_codex_review import marker
            data["comments"].setdefault("1", []).append(marker(sha=engine.state()["pushed_sha"]))
        fake_gh.set(data)

    engine.handlers["push"] = pushed
    state = apply_decision(engine.store, "a", OWNER_FIX)
    assert (state["status"], state["step"], state["fix_round"]) == ("running", "fix", 1)
    assert state["reason"] is None and state["brake"] is None
    assert state["pending_fix"]["findings"] == [dict(OWNER_FIX["changes"][0], priority="owner")]
    record = json.loads(next(engine.store.decisions_dir.glob("a-*.json")).read_text())
    assert record["needs"]["kind"] == "owner_fix"
    assert next(r for r in engine.store.read_log() if r["type"] == "decision")["needs"] == "owner_fix"
    state = engine.run()
    assert [r["role"] for r in worker_records(engine)] == ["fixer", "reviewer"]
    assert worker_records(engine)[0]["verified"] == "yes"
    assert '"priority": "owner"' in fake_codex.calls("fixer")[0]["prompt"]
    assert pushes and not any("force" in arg for args in pushes for arg in args)
    assert len(fake_gh.state()["comments"]["1"]) >= 2
    if level == "stop":
        assert state["status"] == "stopped" and state["step"] == "pr_open"
        assert fake_gh.state()["pulls"][0]["state"] == "open"
        assert "ready for your review" in state["reason"]
    else:
        assert state["status"] == "done"
        assert fake_gh.state()["pulls"][0]["merged"]


@pytest.mark.parametrize("limit", ["fix_rounds", "budget", "budget_after_fixer", "stop_file"])
def test_owner_fix_obeys_brakes(project, fake_gh, fake_codex, limit):
    engine = stopped_owner_task(project, fake_gh)
    if limit == "fix_rounds":
        engine.update(fix_round=3)
    elif limit.startswith("budget"):
        engine.tasks.worker_run_budget = 1 if limit == "budget_after_fixer" else 0
        fake_codex.set({"fixer": [PASS]})
    else:
        (project / "STOP").write_text("")
    state = apply_decision(engine.store, "a", OWNER_FIX)
    if limit != "fix_rounds":
        state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == limit.removesuffix("_after_fixer")
    assert len(list(engine.store.decisions_dir.glob("a-*.json"))) == 1
    if limit == "budget_after_fixer":
        assert [r["role"] for r in worker_records(engine)] == ["fixer"]
        assert state["resume_step"] == "review"
    else:
        assert fake_codex.calls() == []


@pytest.mark.parametrize("merge_main", [False, True])
def test_owner_fix_keeps_remote_commits_and_refreshes_base(project, fake_gh, fake_codex, tmp_path, merge_main):
    engine = stopped_owner_task(project, fake_gh, "go")
    branch = engine.state()["branch"]
    owner = tmp_path / "owner"
    git(project, "worktree", "add", "-q", "--detach", str(owner), branch)
    if merge_main:
        (project / "hooks").mkdir()
        (project / "hooks" / "guard.py").write_text("# main change\n")
        gitops.commit_all(project, "main update")
        git(project, "push", "-q", "origin", "main")
        git(owner, "merge", "--no-edit", "main")
    (owner / "owner.txt").write_text("owner work\n")
    gitops.commit_all(owner, "owner update")
    owner_sha = gitops.head_sha(owner)
    git(owner, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    state = apply_decision(engine.store, "a", OWNER_FIX)
    assert gitops.head_sha(engine.worktree) == owner_sha
    assert state["base_sha"] == gitops.head_sha(project)
    assert engine._abandoned_remote_lease(branch, state) == []
    fake_codex.set({"fixer": [dict(PASS, write={"result.txt": "pass\n", "fixed.txt": "fixed\n"})],
                    "reviewer": [CLEAN]})
    # Keep this test's worktree to inspect the completed round's diff and ancestry.
    engine.handlers["pr_open"] = lambda state: engine.stop("inspect push")
    state = engine.run()
    assert git(engine.worktree, "rev-parse", "HEAD^") == owner_sha
    assert git(Path(git(project, "remote", "get-url", "origin")), "rev-parse", branch) == state["pushed_sha"]
    assert state["level"] == "go"
    assert "hooks/guard.py" not in gitops.changed_files(engine.worktree, state["base_sha"])
    assert "hooks/guard.py" not in worker_records(engine)[0]["actual_files"]
    fixer = engine.load_handoff(state["handoffs"][0])
    assert fixer["files_changed"] == ["fixed.txt"]
    assert state["round_bases"]["1"] == owner_sha


@pytest.mark.parametrize("fix_files", [{"extra-0.txt": "fixed\n", "extra-1.txt": "fixed\n"}, {}])
def test_round_files_keep_branch_stop_checks_and_log(repo, fake_codex, fix_files):
    branch_files = {"result.txt": "pass\n", "hooks/guard.py": "# guard\n",
                    **{f"extra-{i}.txt": "original\n" for i in range(6)}}
    fake_codex.set({"builder": [{"write": branch_files}],
                    "reviewer": [WITH_FINDING, WITH_FINDING, CLEAN],
                    "fixer": [{"write": fix_files}, {"write": {"extra-2.txt": "fixed again\n"}}]})
    engine = make_engine(repo)
    base = engine.state()["base_sha"]
    state = engine.run()
    builder_head = gitops.head_sha(engine.worktree)
    builder = engine.load_handoff(state["handoffs"][0])
    assert builder["files_changed"] == sorted(branch_files)
    assert state["round_bases"]["0"] == base
    apply_decision(engine.store, "t1", {"decision": "fix"})
    state = engine.run()
    fixer = engine.load_handoff(state["handoffs"][2])
    assert fixer["files_changed"] == sorted(fix_files)
    assert state["round_bases"]["1"] == builder_head
    assert fixer["stop_files_changed"] == ["hooks/guard.py"]
    assert state["level"] == "stop"
    for record in worker_records(engine):
        assert record["actual_files"] == sorted(branch_files)
    first_fix_head = gitops.head_sha(engine.worktree)
    if not fix_files:
        assert first_fix_head == builder_head
    apply_decision(engine.store, "t1", {"decision": "fix"})
    state = engine.run()
    second_fixer = engine.load_handoff(state["handoffs"][4])
    assert second_fixer["files_changed"] == ["extra-2.txt"]
    assert state["round_bases"]["2"] == first_fix_head


def test_older_recheck_without_round_base_uses_branch_files(repo, fake_codex):
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING, CLEAN], "fixer": [CLEAN]})
    engine = make_engine(repo)
    engine.run()
    apply_decision(engine.store, "t1", {"decision": "fix"})

    def older_recheck(state):
        engine.update(round_bases={})
        Engine.step_recheck(engine, engine.state())

    engine.handlers["recheck"] = older_recheck
    state = engine.run()
    assert engine.load_handoff(state["handoffs"][2])["files_changed"] == ["result.txt"]


@pytest.mark.parametrize("role, fix_round", [("builder", 0), ("fixer", 1)])
def test_round_base_is_saved_before_worker_and_kept_on_invalid_retry(repo, fake_codex, monkeypatch,
                                                                  role, fix_round):
    fake_codex.set({role: [{"raw_output": "invalid"}, PASS], "reviewer": [CLEAN]})
    engine = make_engine(repo)
    engine.update(step="fix" if fix_round else "build", fix_round=fix_round)
    base = gitops.head_sha(engine.worktree)
    original = engine.worker.run
    observed = []

    def observe(request, **kwargs):
        observed.append(engine.state().get("round_bases", {}).get(str(fix_round)))
        return original(request, **kwargs)

    monkeypatch.setattr(engine.worker, "run", observe)
    assert engine.run()["step"] == "push"
    assert observed[:2] == [base, base]


def test_passing_build_and_clean_review_pass_review(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [CLEAN]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "stopped" and state["step"] == "push"
    assert state["reason"].startswith("review passed")
    assert [(r["role"], r["verified"]) for r in worker_records(engine)] == [
        ("builder", "yes"), ("reviewer", "n/a"),
    ]
    assert state["handoffs"] == ["t1-01-builder", "t1-02-reviewer"]
    handoff = json.loads((engine.store.handoffs_dir / "t1-01-builder.json").read_text())
    assert handoff["verified_by_runner"] == "yes"
    assert handoff["commands"] == [{"command": "python check.py", "exit_code": 0, "status": "completed"}]
    assert "result.txt" in handoff["files_changed"]
    assert (engine.store.handoffs_dir / "t1-01-builder.md").exists()
    assert git(engine.worktree, "log", "-1", "--format=%s") == "t1: builder (fix round 0)"
    builder_call = fake_codex.calls("builder")[0]
    assert builder_call["env"]["UV_OFFLINE"] == "1"


def test_worker_log_uses_git_files_including_unplanned_changes(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"write": {"result.txt": "pass\n", "extra.txt": "extra"}}],
                    "reviewer": [CLEAN]})
    engine = make_engine(repo)
    engine.run()
    for record in worker_records(engine):
        assert record["planned_files"] == ["result.txt"]
        assert record["actual_files"] == ["extra.txt", "result.txt"]


def test_invalid_worker_logs_files_before_discarding_them(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder_default": {"write": {"extra.txt": "extra"}, "raw_output": "invalid"}})
    engine = make_engine(repo)
    engine.run()
    for record in worker_records(engine):
        assert record["planned_files"] == ["result.txt"]
        assert record["actual_files"] == ["extra.txt"]


def test_findings_go_through_triage_and_a_fix_round(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING, CLEAN], "fixer": [PASS]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "needs_planner"
    assert state["needs"]["kind"] == "triage" and state["needs"]["findings"] == [FINDING]

    state = apply_decision(engine.store, "t1", {"decision": "fix", "ruling": "Fix the bug only.",
                                                "later": ["Rename the module."]})
    assert state["status"] == "running" and state["step"] == "fix" and state["fix_round"] == 1
    state = engine.run()
    assert state["step"] == "push"
    assert state["later"] == ["Rename the module."]
    fixer_prompt = fake_codex.calls("fixer")[0]["prompt"]
    assert "Fix the bug only." in fixer_prompt and '"title": "Bug"' in fixer_prompt
    roles = [r["role"] for r in worker_records(engine)]
    assert roles == ["builder", "reviewer", "fixer", "reviewer"]
    decisions = [r for r in engine.store.read_log() if r["type"] == "decision"]
    assert decisions[0]["decision"] == "fix"
    rechecks = [r for r in engine.store.read_log() if r["type"] == "recheck"]
    assert [(r["role"], r["fix_round"], r["verified"]) for r in rechecks] == [
        ("builder", 0, "yes"), ("fixer", 1, "yes")]


def test_fourth_fix_round_is_refused(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer_default": WITH_FINDING, "fixer_default": PASS})
    engine = make_engine(repo)
    state = engine.run()
    for expected_round in (1, 2, 3):
        state = apply_decision(engine.store, "t1", {"decision": "fix"})
        assert state["fix_round"] == expected_round
        state = engine.run()
        assert state["status"] == "needs_planner"
    state = apply_decision(engine.store, "t1", {"decision": "fix"})
    assert state["status"] == "stopped" and state["brake"] == "fix_rounds"
    assert "fix round 4 refused" in state["reason"]
    assert len(fake_codex.calls("fixer")) == 3


def test_budget_brake_stops_and_resumes_after_a_raise(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING, CLEAN], "fixer": [PASS]})
    engine = make_engine(repo, budget=2)
    engine.run()
    apply_decision(engine.store, "t1", {"decision": "fix"})
    state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == "budget"
    assert state["resume_step"] == "fix"
    assert "used up (2 of 2)" in state["reason"]
    assert fake_codex.calls("fixer") == []
    brakes = [r for r in engine.store.read_log() if r["type"] == "brake"]
    assert brakes[0]["brake"] == "budget"

    engine.tasks.worker_run_budget = 4  # the owner raised it in the tasks file
    resume_after_brake(engine.store, "t1")
    state = engine.run()
    assert state["step"] == "push"
    assert len(worker_records(engine)) == 4


def test_stop_file_halts_at_the_next_step_and_resumes(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [CLEAN]})
    engine = make_engine(repo)
    (repo / "STOP").write_text("")
    state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == "stop_file"
    assert state["resume_step"] == "build"
    assert fake_codex.calls() == []
    (repo / "STOP").unlink()
    resume_after_brake(engine.store, "t1")
    assert engine.run()["step"] == "push"


def test_stop_file_between_steps(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS]})
    engine = make_engine(repo)

    def build_then_stop(state: dict) -> None:
        Engine.step_build(engine, state)
        (repo / "STOP").write_text("")

    engine.handlers["build"] = build_then_stop
    state = engine.run()
    assert state["status"] == "stopped" and state["resume_step"] == "recheck"
    (repo / "STOP").unlink()


def test_failing_test_is_not_verified_even_when_claimed(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [FAIL]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "needs_planner"
    assert state["needs"]["findings"][0]["title"] == "The runner's test run failed"
    handoff = json.loads((engine.store.handoffs_dir / "t1-01-builder.json").read_text())
    assert handoff["verified_by_runner"] == "no"
    assert 'tests printed "1 passed"' in handoff["claims"]
    assert worker_records(engine)[0]["verified"] == "no"
    [record] = [r for r in engine.store.read_log() if r["type"] == "recheck"]
    assert record["test_exit_code"] != 0 and record["verified"] == "no"
    with pytest.raises(DecisionError, match="did not pass"):
        apply_decision(engine.store, "t1", {"decision": "accept"})


def test_invalid_handoff_is_retried_once_then_stops(repo: Path, fake_codex) -> None:
    junk = {"raw_output": "not json", "write": {"junk.txt": "x"}}
    fake_codex.set({"builder": [junk, junk]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == "invalid_handoff"
    assert len(fake_codex.calls("builder")) == 2
    assert len(worker_records(engine)) == 2
    assert not (engine.worktree / "junk.txt").exists()


def test_invalid_handoff_then_a_valid_one(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"raw_output": "{}"}, PASS], "reviewer": [CLEAN]})
    engine = make_engine(repo)
    assert engine.run()["step"] == "push"


def test_secret_in_the_diff_stops_the_task(repo: Path, fake_codex) -> None:
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    fake_codex.set({"builder": [{"write": {"result.txt": "pass\n", "conf.py": f"K = '{key}'\n"}}]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == "secret"
    assert "conf.py:1 (AWS access key id)" in state["reason"]
    assert key not in json.dumps(state)


def test_stop_file_change_makes_the_task_stop_level(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [{"write": {"result.txt": "pass\n", "hooks/guard.py": "x\n"}}],
                    "reviewer": [CLEAN]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["level"] == "stop" and state["step"] == "push"


def test_blocked_builder_needs_a_ruling_then_retries(repo: Path, fake_codex) -> None:
    blocked = {"output": {"status": "blocked", "questions": ["Which format?"]}}
    fake_codex.set({"builder": [blocked, PASS], "reviewer": [CLEAN]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "needs_planner" and state["needs"]["kind"] == "ruling"
    assert "Which format?" in state["needs"]["detail"]
    with pytest.raises(DecisionError, match="needs a triage"):
        apply_decision(engine.store, "t1", {"decision": "fix"})
    state = apply_decision(engine.store, "t1", {"decision": "retry", "ruling": "Use JSON."})
    assert state["step"] == "build"
    assert engine.run()["step"] == "push"
    assert "Use JSON." in fake_codex.calls("builder")[1]["prompt"]


def test_reviewer_changes_are_discarded(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{"write": {"sneaky.txt": "x"}}]})
    engine = make_engine(repo)
    engine.run()
    assert not (engine.worktree / "sneaky.txt").exists()
    handoff = json.loads((engine.store.handoffs_dir / "t1-02-reviewer.json").read_text())
    assert any("discarded" in c for c in handoff["claims"])


def test_missing_codex_fails_the_task(repo: Path, monkeypatch, tmp_path: Path) -> None:
    engine = make_engine(repo)
    # Only git stays on the PATH: the runner always needs it (on Windows the worker's
    # environment keeps the worktree's tool folders excluded from git).
    git_dir = str(Path(shutil.which("git")).parent)
    monkeypatch.setenv("PATH", str(tmp_path / "empty") + os.pathsep + git_dir)
    state = engine.run()
    assert state["status"] == "failed" and "codex not found" in state["error"]


def test_decisions_are_checked(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING]})
    engine = make_engine(repo)
    with pytest.raises(DecisionError, match="not waiting"):
        apply_decision(engine.store, "t1", {"decision": "fix"})
    engine.run()
    with pytest.raises(DecisionError, match="must be one of"):
        apply_decision(engine.store, "t1", {"decision": "maybe"})
    with pytest.raises(DecisionError, match="indexes"):
        apply_decision(engine.store, "t1", {"decision": "fix", "findings": [5]})
    state = apply_decision(engine.store, "t1", {"decision": "stop", "reason": "Wrong approach."})
    assert state["status"] == "stopped" and "Wrong approach." in state["reason"]
    assert len(list(engine.store.decisions_dir.glob("t1-*.json"))) == 1


def test_accept_moves_on_to_push(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{"output": {"findings": [dict(FINDING, priority="P3")]}}]})
    engine = make_engine(repo)
    engine.run()
    state = apply_decision(engine.store, "t1", {"decision": "accept", "later": ["Tidy names."]})
    assert state["step"] == "push" and state["later"] == ["Tidy names."]


def test_cli_decide(repo: Path, fake_codex, tmp_path: Path) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING]})
    engine = make_engine(repo)
    engine.run()
    assert find_store_for_task(repo, "t1").path == engine.store.path
    decision = tmp_path / "decision.json"
    decision.write_text(json.dumps({"decision": "fix", "findings": [0]}))
    result = subprocess.run(["sousbot", "task", "decide", "t1", str(decision), "--no-continue"], cwd=repo,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "t1: running, next step fix"
    again = subprocess.run(["sousbot", "task", "decide", "t1", str(decision), "--no-continue"], cwd=repo,
                           capture_output=True, text=True)
    assert again.returncode == 1 and "not waiting for the planner" in again.stdout
    missing = subprocess.run(["sousbot", "task", "decide", "nope", str(decision), "--no-continue"], cwd=repo,
                             capture_output=True, text=True)
    assert missing.returncode == 1 and "no run has a task nope" in missing.stdout


def test_retry_is_refused_for_a_triage(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [FAIL]})
    engine = make_engine(repo)
    engine.run()
    with pytest.raises(DecisionError, match="retry answers a ruling"):
        apply_decision(engine.store, "t1", {"decision": "retry", "ruling": "Retry the work."})


def test_blocked_fixer_gets_the_retry_ruling(repo: Path, fake_codex) -> None:
    blocked = {"output": {"status": "blocked", "questions": ["Which format?"]}}
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING, CLEAN], "fixer": [blocked, PASS]})
    engine = make_engine(repo)
    engine.run()
    apply_decision(engine.store, "t1", {"decision": "fix", "ruling": "Fix the bug."})
    state = engine.run()
    assert state["needs"]["kind"] == "ruling"
    apply_decision(engine.store, "t1", {"decision": "retry", "ruling": "Use JSON."})
    assert engine.run()["step"] == "push"
    second = fake_codex.calls("fixer")[1]["prompt"]
    assert "Use JSON." in second and "Fix the bug." in second


def test_blocked_reviewer_gets_the_retry_ruling(repo: Path, fake_codex) -> None:
    blocked = {"output": {"status": "blocked", "questions": ["Is the old API still used?"]}}
    fake_codex.set({"builder": [PASS], "reviewer": [blocked, CLEAN]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["needs"]["kind"] == "ruling"
    apply_decision(engine.store, "t1", {"decision": "retry", "ruling": "No, it was removed."})
    assert engine.run()["step"] == "push"
    assert "No, it was removed." in fake_codex.calls("reviewer")[1]["prompt"]


def test_worker_waiting_for_its_recheck_counts_toward_the_budget(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS]})
    engine = make_engine(repo, budget=1)

    def build_then_stop(state: dict) -> None:
        Engine.step_build(engine, state)
        (repo / "STOP").write_text("")

    engine.handlers["build"] = build_then_stop
    engine.run()
    assert engine.store.worker_runs_used() == 0  # not logged until its recheck
    from sousbot.engine import worker_runs_counted

    assert worker_runs_counted(engine.store) == 1
    (repo / "STOP").unlink()


def test_failed_worker_run_is_not_trusted_even_with_a_valid_handoff(repo: Path, fake_codex) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{"exit_code": 3}, {"exit_code": 3}]})
    engine = make_engine(repo)
    state = engine.run()
    assert state["status"] == "stopped" and state["brake"] == "invalid_handoff"
    assert "exit code 3" in state["reason"]
    assert len(fake_codex.calls("reviewer")) == 2
def test_runner_hands_over_after_a_decision(repo: Path, fake_codex) -> None:
    """A decision applied while the old runner is still finishing its step wins."""
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING]})
    engine = make_engine(repo)
    original = engine.handlers["review"]

    def review_then_decide(state: dict) -> None:
        original(state)
        apply_decision(engine.store, "t1", {"decision": "fix"})  # the planner is quick

    engine.handlers["review"] = review_then_decide
    state = engine.run()
    assert state["status"] == "running" and state["step"] == "fix"
    assert fake_codex.calls("fixer") == []  # left for the new runner


def test_a_failed_step_is_recorded_for_the_map_issue(repo: Path, fake_codex) -> None:
    engine = make_engine(repo)

    def broken(state):
        raise OSError("disk full")

    engine.handlers["build"] = broken
    assert engine.run()["status"] == "failed"
    failed = [r for r in engine.store.read_log() if r["type"] == "failed"]
    assert len(failed) == 1 and failed[0]["notify"] and "disk full" in failed[0]["error"]


def test_an_already_failed_task_is_not_recorded_again(repo: Path, fake_codex) -> None:
    engine = make_engine(repo)
    engine.update(status="failed", error="old")
    engine.run()
    assert not any(r["type"] == "failed" for r in engine.store.read_log())


def prepared_push(project, fake_codex):
    engine = make_engine(project)
    fake_codex.set({"builder": [PASS], "reviewer": [CLEAN]})
    engine.run()
    engine.update(status="running", step="push")
    return engine


@pytest.mark.parametrize("resumed", [False, True])
def test_push_refuses_files_committed_after_review(project, fake_codex, monkeypatch, resumed):
    engine = prepared_push(project, fake_codex)
    if resumed:
        original = gitops.git

        def interrupted(cwd, *args, **kwargs):
            if args[0] == "push":
                raise OSError("interrupted push")
            return original(cwd, *args, **kwargs)

        monkeypatch.setattr(gitops, "git", interrupted)
        engine.handlers["push"] = engine.step_push
        assert engine.run()["status"] == "failed"
        monkeypatch.setattr(gitops, "git", original)
    (engine.worktree / "extra.txt").write_text("unreviewed", encoding="utf-8")
    gitops.commit_all(engine.worktree, "extra files")
    engine.update(status="running")
    engine.step_push(engine.state())
    assert engine.state()["status"] == "failed"
    assert engine.state()["error"] == "branch files differ from the reviewed tree; not pushing"
    assert not git(engine.worktree, "ls-remote", "origin", "refs/heads/task/0001-t1")


@pytest.mark.parametrize("case", ["dirty", "empty", "missing_tree", "unsettled"])
def test_push_refuses_unsafe_state(project, fake_codex, case):
    engine = prepared_push(project, fake_codex)
    if case == "dirty":
        (engine.worktree / "extra.txt").write_text("dirty", encoding="utf-8")
        reason = "dirty worktree"
    elif case == "empty":
        engine.update(base_sha=gitops.head_sha(engine.worktree))
        reason = "no commit over the task base"
    elif case == "missing_tree":
        engine.update(reviewed_tree=None)
        reason = "branch files differ from the reviewed tree; not pushing"
    else:
        stem = engine.state()["handoffs"][-1]
        path = engine.store.handoffs_dir / f"{stem}.json"
        review = engine.load_handoff(stem)
        review["findings"] = [FINDING]
        path.write_text(json.dumps(review), encoding="utf-8")
        reason = "latest review is not settled; not pushing"
    engine.step_push(engine.state())
    assert engine.state()["status"] == "failed"
    assert reason in engine.state()["error"]
    assert not git(engine.worktree, "ls-remote", "origin", "refs/heads/task/0001-t1")


@pytest.mark.parametrize("interrupt", [None, "commit-tree", "update-ref"])
def test_first_push_squashes_and_resumes(project, fake_codex, monkeypatch, interrupt):
    engine = prepared_push(project, fake_codex)
    (engine.worktree / "result.txt").write_text("fixed", encoding="utf-8")
    gitops.commit_all(engine.worktree, "fixer")
    tree = git(engine.worktree, "rev-parse", "HEAD^{tree}")
    engine.update(reviewed_tree=tree, fix_round=1)
    original = gitops.git
    interrupted = False

    def run(cwd, *args, **kwargs):
        nonlocal interrupted
        result = original(cwd, *args, **kwargs)
        if args[0] == interrupt and not interrupted:
            interrupted = True
            raise OSError("interrupted")
        return result

    monkeypatch.setattr(gitops, "git", run)
    if interrupt:
        with pytest.raises(OSError, match="interrupted"):
            engine.step_push(engine.state())
    engine.step_push(engine.state())
    state = engine.state()
    assert state["step"] == "pr", state
    assert git(engine.worktree, "rev-parse", "HEAD^{tree}") == tree
    assert git(engine.worktree, "rev-parse", "HEAD^") == state["base_sha"]
    assert git(engine.worktree, "rev-list", "--count", f"{state['base_sha']}..HEAD") == "1"
    assert git(engine.worktree, "log", "-1", "--format=%s") == "t1: squashed before first push (rounds: builder, fixer (fix round 1))"
    remote = Path(git(project, "remote", "get-url", "origin"))
    assert git(remote, "rev-parse", "task/0001-t1") == state["pushed_sha"]


def test_push_keeps_one_commit_and_later_history_and_logs(project, fake_codex):
    engine = prepared_push(project, fake_codex)
    first_sha = gitops.head_sha(engine.worktree)
    engine.step_push(engine.state())
    assert engine.state()["pushed_sha"] == first_sha
    (engine.worktree / "extra.txt").write_text("reviewed later", encoding="utf-8")
    gitops.commit_all(engine.worktree, "later fix")
    later_sha = gitops.head_sha(engine.worktree)
    engine.update(step="push", reviewed_tree=git(engine.worktree, "rev-parse", "HEAD^{tree}"))
    engine.step_push(engine.state())
    assert engine.state()["pushed_sha"] == later_sha
    assert git(engine.worktree, "rev-parse", "HEAD^") == first_sha
    pushes = [r for r in engine.store.read_log() if r["type"] == "push"]
    assert [(r["first"], r["sha"], r["commits_over_base"]) for r in pushes] == [(True, first_sha, 1), (False, later_sha, 2)]
    assert all(r["task"] == "t1" and r["at"] for r in pushes)
    [record] = [r for r in engine.store.read_log() if r["type"] == "recheck"]
    assert record["task"] == "t1" and record["role"] == "builder" and record["fix_round"] == 0
    assert record["start"] <= record["end"] and record["duration_s"] >= 0
    assert record["test_exit_code"] == 0 and record["verified"] == "yes"


@pytest.mark.parametrize("published", [False, True])
def test_push_resume_preserves_only_published_history(project, fake_codex, monkeypatch, published):
    engine = prepared_push(project, fake_codex)
    original = gitops.git
    before = gitops.head_sha(engine.worktree)

    def interrupted(cwd, *args, **kwargs):
        if args[0] == "push":
            if published:
                original(cwd, *args, **kwargs)
            raise OSError("lost push response")
        return original(cwd, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", interrupted)
    with pytest.raises(OSError, match="lost push response"):
        engine.step_push(engine.state())
    monkeypatch.setattr(gitops, "git", original)
    (engine.worktree / "result.txt").write_text("fixed", encoding="utf-8")
    gitops.commit_all(engine.worktree, "fixer")
    tree = git(engine.worktree, "rev-parse", "HEAD^{tree}")
    engine.update(reviewed_tree=tree, fix_round=1)
    engine.step_push(engine.state())
    assert engine.state()["step"] == "pr"
    expected_parent = before if published else engine.state()["base_sha"]
    assert git(engine.worktree, "rev-parse", "HEAD^") == expected_parent
    assert git(engine.worktree, "rev-parse", "HEAD^{tree}") == tree


@pytest.mark.parametrize("later_commit", [False, True])
def test_push_recovers_lost_answer_records(project, fake_codex, monkeypatch, later_commit):
    from sousbot.state import iso, parse_iso

    engine = prepared_push(project, fake_codex)
    prepared_sha = gitops.head_sha(engine.worktree)
    original = gitops.git
    current = parse_iso("2026-12-24T01:00:00Z")
    monkeypatch.setattr("sousbot.engine.now", lambda: current)

    def lost_answer(cwd, *args, **kwargs):
        result = original(cwd, *args, **kwargs)
        if args[0] == "push":
            assert result.returncode == 0
            raise OSError("lost push response")
        return result

    monkeypatch.setattr(gitops, "git", lost_answer)
    with pytest.raises(OSError, match="lost push response"):
        engine.step_push(engine.state())
    assert engine.state()["push_prepared_sha"] == prepared_sha
    assert not engine.state().get("pushed_sha")
    assert not [r for r in engine.store.read_log() if r["type"] == "push"]
    monkeypatch.setattr(gitops, "git", original)
    if later_commit:
        git(engine.worktree, "commit", "--allow-empty", "-m", "same reviewed tree")
    head = gitops.head_sha(engine.worktree)
    assert gitops.tree_sha(engine.worktree, head) == engine.state()["reviewed_tree"]
    current = parse_iso("2026-12-24T02:00:00Z")
    recovery_at = iso(current)

    def resume_push(cwd, *args, **kwargs):
        nonlocal current
        if args[0] == "push":
            pushes = [r for r in engine.store.read_log() if r["type"] == "push"]
            if later_commit:
                assert pushes == [{"type": "push", "task": "t1", "sha": prepared_sha,
                                   "commits_over_base": 1, "first": True, "at": recovery_at}]
                assert engine.state()["pushed_sha"] == prepared_sha
                assert engine.state()["pushed_at"] == recovery_at
                current = parse_iso("2026-12-24T02:01:00Z")
            else:
                assert pushes == []
        return original(cwd, *args, **kwargs)

    monkeypatch.setattr(gitops, "git", resume_push)
    engine.step_push(engine.state())
    pushes = [r for r in engine.store.read_log() if r["type"] == "push"]
    expected = [(True, prepared_sha, 1, recovery_at)]
    if later_commit:
        expected.append((False, head, 2, iso(current)))
    assert [(r["first"], r["sha"], r["commits_over_base"], r["at"]) for r in pushes] == expected
    assert engine.state()["step"] == "pr"
    assert engine.state()["pushed_sha"] == head
    assert engine.state()["pushed_at"] == iso(current)
    assert git(engine.worktree, "ls-remote", "origin", "refs/heads/task/0001-t1").split()[0] == head


@pytest.mark.parametrize("ruff", [False, True])
def test_reviewer_prompt_saved_with_advisor_decisions(repo, fake_codex, monkeypatch, ruff):
    engine = make_engine(repo)
    monkeypatch.chdir(repo)
    (repo / "pyproject.toml").write_text("" if ruff else "[tool.ruff]\n", encoding="utf-8")
    (engine.worktree / "pyproject.toml").write_text("[tool.ruff]\n" if ruff else "", encoding="utf-8")
    engine.store.append_log(dict(type="decision", task="t1", decision="retry",
                                 decided_by="advisor", ruling="Use marker",
                                 advisor_reason="Reason marker", advisor_rejected="Rejected marker",
                                 advisor_report="advisor/t1-q1.md"))
    fake_codex.set({"builder": [PASS], "reviewer": [WITH_FINDING, CLEAN], "fixer": [PASS]})
    state = engine.run()
    first = engine.store.workers_dir / "t1-reviewer-01.prompt.md"
    text = first.read_text(encoding="utf-8")
    assert fake_codex.calls("reviewer")[0]["prompt"] == text
    assert "Advisor decisions on this task" in text
    assert all(marker in text for marker in ["1.", "Use marker", "Reason marker", "Rejected marker"])
    assert "advisor/t1-q1.md" not in text
    apply_decision(engine.store, "t1", dict(decision="fix"))
    engine.run()
    for role in ("builder", "reviewer", "fixer"):
        assert ("Run `uv run ruff check`" in fake_codex.calls(role)[0]["prompt"]) == ruff
    assert (engine.store.workers_dir / "t1-reviewer-02.prompt.md").is_file()
    assert first.read_text(encoding="utf-8") == text
    assert state["needs"]["findings"][0]["advisor_decision"] == 0


def test_unknown_advisor_number_reaches_triage(repo, fake_codex):
    engine = make_engine(repo)
    finding = dict(FINDING, advisor_decision=999)
    fake_codex.set({"builder": [PASS], "reviewer": [{"output": {"findings": [finding]}}]})
    state = engine.run()
    assert state["needs"]["kind"] == "triage"
    assert state["needs"]["findings"] == [finding]
    with pytest.raises(DecisionError, match="owner"):
        apply_decision(engine.store, "t1", dict(decision="fix"))
