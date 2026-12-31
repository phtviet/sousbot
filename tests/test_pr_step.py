import json
from pathlib import Path

import pytest

from conftest import git, simple_task, write_tasks
from sousbot.engine import apply_decision
from sousbot.prbody import pr_body, pr_title
from sousbot.state import RunStore
from sousbot.tasks import Task, load_task_list
from sousbot.taskcmd import run_task, start_task

TASKS = Path("docs/briefs/0001-tasks.json")
PASS = {"write": {"result.txt": "pass\n"}, "commands": [["python check.py", 0]],
        "output": {"follow_ups": ["Add logging."], "blast_radius": "result.txt only."}}
FINDING = {"advisor_decision": 0, "priority": "P3", "title": "Name", "body": "Rename it.", "file": "result.txt", "line": 1}


def run(project: Path, task_id: str = "a") -> dict:
    outcome = start_task(project, project / TASKS, task_id, spawn=lambda ctx: 1)
    assert outcome.code == 0, outcome.message
    run_task(project, project / TASKS, task_id)
    return RunStore.for_brief(project, "0001").task_state(task_id)


def origin(project: Path) -> Path:
    return Path(git(project, "remote", "get-url", "origin"))


@pytest.mark.parametrize("clock_shift", [-2, 2])
def test_review_passed_pushes_and_opens_the_pr(project: Path, fake_codex, fake_gh, monkeypatch, clock_shift) -> None:
    # R16: use passed CI so the test clock cannot make CI win the timeout race.
    from datetime import timedelta
    from sousbot import github, merge
    clock = merge.now
    monkeypatch.setattr(merge, "now", lambda: clock() + timedelta(seconds=clock_shift))
    monkeypatch.setattr(github, "ci_state", lambda *args: ("passed", ""))
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    main_before = git(origin(project), "rev-parse", "main")
    state = run(project)

    assert state["status"] == "stopped" and state["step"] == "pr_open"
    assert state["reason"] == (
        "no Codex review after a request; ready for your review; "
        f"{state['pr']['url']}; CI: passed; Codex: no Codex review after a request")
    assert state["pr"] == {"number": 1, "url": "https://github.com/acme/app/pull/1"}

    pushed = git(origin(project), "rev-parse", "task/0001-a")
    assert pushed == state["pushed_sha"]
    assert git(origin(project), "rev-parse", "main") == main_before

    (pr,) = fake_gh.state()["pulls"]
    assert pr["head"]["ref"] == "task/0001-a" and pr["base"]["ref"] == "main"
    assert not pr.get("merged")
    assert pr["title"] == "a: Make the check pass"
    body = pr["body"]
    assert f"Reviewed tree: {state['reviewed_tree']}" in body
    store = RunStore.for_brief(project, "0001")
    review = json.loads((store.handoffs_dir / f"{state['handoffs'][-1]}.json").read_text(encoding="utf-8"))
    assert f"runner note: reviewed commit {state['reviewed_commit']}, tree {state['reviewed_tree']}" in review["claims"]
    assert "\nDoor: two-way\n" in body
    assert "\nBlast radius: result.txt only.\n" in body
    assert "## Suggested follow-ups\n\n- Add logging.\n" in body
    assert "Verified by runner: yes." in body

    comments = fake_gh.state()["comments"]["1"]
    assert [c["body"].splitlines()[0] for c in comments] == [
        "### Handoff: builder for a (fix round 0)",
        "### Handoff: reviewer for a (fix round 0)",
        "@codex review",
    ]
    assert state["posted_handoffs"] == state["handoffs"]


def test_accepted_findings_become_follow_ups(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{"output": {"findings": [FINDING],
                                                                 "door": "one-way"}}]})
    state = run(project)
    assert state["status"] == "needs_planner"
    store = RunStore.for_brief(project, "0001")
    apply_decision(store, "a", {"decision": "accept", "later": ["Rename result.txt (P3)."]})
    run_task(project, project / TASKS, "a")
    body = fake_gh.state()["pulls"][0]["body"]
    assert "- Later finding: Rename result.txt (P3)." in body
    assert "the planner accepted the work" in body


def test_stop_task_opens_pr_for_owner_and_never_merges(project: Path, fake_codex, fake_gh) -> None:
    task = simple_task("a")
    task["level"] = "stop"
    write_tasks(project, [task])
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    main_before = git(origin(project), "rev-parse", "main")
    state = run(project)
    assert state["status"] == "stopped" and state["step"] == "pr_open"
    assert state["reason"] == (
        "no Codex review after a request; ready for your review; "
        f"{state['pr']['url']}; CI: pending; Codex: no Codex review after a request")
    requests = [r for r in RunStore.for_brief(project, "0001").read_log()
                if r.get("type") == "codex_request"]
    assert requests == [state["codex_request"]]
    assert sum(c["body"] == "@codex review" for c in fake_gh.state()["comments"]["1"]) == 1
    assert not fake_gh.state()["pulls"][0].get("merged")
    assert not any(call["path"].endswith("/merge") for call in fake_gh.calls())
    assert git(origin(project), "rev-parse", "main") == main_before


def test_one_way_door_wins(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [dict(PASS, output=dict(PASS["output"], door="one-way"))], "reviewer": [{}]})
    state = run(project)
    assert state["level"] == "stop"
    assert "Level: stop. One-way door set by the builder, fix round 0." in fake_gh.state()["pulls"][0]["body"]
    assert "\nDoor: one-way (set by the builder, fix round 0)\n" in fake_gh.state()["pulls"][0]["body"]


def test_never_pushes_a_non_task_branch(project: Path, fake_codex, fake_gh) -> None:
    from sousbot.taskcmd import load_context, make_engine

    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    start_task(project, project / TASKS, "a", spawn=lambda ctx: 1)
    ctx = load_context(project, project / TASKS, "a")
    original = ctx.store.update_task

    def tamper(task_id: str, **changes):
        if changes.get("step") == "push":
            changes["branch"] = "main"
        return original(task_id, **changes)

    ctx.store.update_task = tamper
    state = make_engine(ctx).run()
    assert state["status"] == "failed" and "refusing to push branch 'main'" in state["error"]
    assert fake_gh.state()["pulls"] == []


def test_comment_failure_is_resumed_without_duplicates(project: Path, fake_codex, fake_gh) -> None:
    # R4: previously relied on a go task getting no request.
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    data = fake_gh.state()
    data["fail"] = [{"method": "POST", "path": "comments", "times": 1, "message": "HTTP 502"}]
    fake_gh.set(data)
    state = run(project)
    assert state["status"] == "failed" and "HTTP 502" in state["error"]
    store = RunStore.for_brief(project, "0001")
    outcome = start_task(project, project / TASKS, "a", spawn=lambda ctx: 1)
    assert outcome.code == 0 and "continuing at step pr" in outcome.message
    run_task(project, project / TASKS, "a")
    state = store.task_state("a")
    assert state["step"] == "pr_open"
    assert len(fake_gh.state()["pulls"]) == 1
    assert sum(c["body"] != "@codex review" for c in fake_gh.state()["comments"]["1"]) == 2


def test_rerun_after_the_pr_is_open_is_refused(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    run(project)
    again = start_task(project, project / TASKS, "a", spawn=lambda ctx: 1)
    assert again.code == 1
    fresh = start_task(project, project / TASKS, "a", fresh=True, spawn=lambda ctx: 1)
    assert fresh.code == 1 and "abandon the open PR" in fresh.message
    assert fake_gh.state()["pulls"][0]["state"] == "open"


def test_pr_title() -> None:
    task = Task(id="t9", goal="Push the branch. Then open the PR.", done_when="x", files=["a"],
                depends_on=[], level="go", test_command="x")
    assert pr_title(task) == "t9: Push the branch"
    long = Task(id="t9", goal="word " * 40, done_when="x", files=["a"], depends_on=[],
                level="go", test_command="x")
    assert len(pr_title(long)) <= 72 and pr_title(long).endswith("...")


def test_handoff_json_is_kept(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    state = run(project)
    store = RunStore.for_brief(project, "0001")
    first = json.loads((store.handoffs_dir / f"{state['handoffs'][0]}.json").read_text())
    assert first["schema_version"] == 1 and first["verified_by_runner"] == "yes"


def run_with_lost_pr_answer(project: Path, fake_codex, fake_gh) -> dict:
    """The PR POST fails, and so does the check for a PR that GitHub might have made."""
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
    data = fake_gh.state()
    data["fail"] = [{"method": "POST", "path": "pulls", "times": 1, "message": "connection reset"},
                    {"method": "GET", "path": "pulls", "times": 3, "message": "HTTP 502"}]
    fake_gh.set(data)
    run_task(project, project / TASKS, "a")
    return RunStore.for_brief(project, "0001").task_state("a")


def test_pr_created_but_not_recorded_is_adopted(project: Path, fake_codex, fake_gh) -> None:
    # R4: previously relied on a go task getting no request.
    state = run_with_lost_pr_answer(project, fake_codex, fake_gh)
    assert state["status"] == "failed" and state["step"] == "pr" and not state.get("pr")
    fake_gh.add_pr("task/0001-a", sha=state["pushed_sha"])  # what GitHub really did

    outcome = start_task(project, project / TASKS, "a", spawn=lambda ctx: 1)
    assert outcome.code == 0, outcome.message
    run_task(project, project / TASKS, "a")
    final = RunStore.for_brief(project, "0001").task_state("a")
    assert final["step"] == "pr_open"
    assert len(fake_gh.state()["pulls"]) == 1
    assert sum(c["body"] != "@codex review" for c in fake_gh.state()["comments"]["1"]) == 2


def test_open_pr_with_another_head_is_still_refused(project: Path, fake_codex, fake_gh) -> None:
    run_with_lost_pr_answer(project, fake_codex, fake_gh)
    fake_gh.add_pr("task/0001-a", sha="0" * 40)
    outcome = start_task(project, project / TASKS, "a", spawn=lambda ctx: 1)
    assert outcome.code == 1 and "from another run" in outcome.message


def test_comment_posted_but_answer_lost_is_not_posted_again(project: Path, fake_codex, fake_gh) -> None:
    # R4: previously relied on a go task getting no request.
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
    from sousbot import github

    real_comment = github.comment
    calls = []

    def lost_answer(slug, number, body, **kwargs):
        calls.append(body)
        real_comment(slug, number, body, **kwargs)  # GitHub stores it...
        if len(calls) == 1:
            raise github.GitHubError("connection reset")  # ...but the answer is lost

    github.comment = lost_answer
    try:
        run_task(project, project / TASKS, "a")
    finally:
        github.comment = real_comment
    store = RunStore.for_brief(project, "0001")
    assert store.task_state("a")["status"] == "failed"
    assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
    run_task(project, project / TASKS, "a")
    bodies = [c["body"] for c in fake_gh.state()["comments"]["1"]]
    assert bodies.count("@codex review") == 1
    bodies = [body for body in bodies if body != "@codex review"]
    assert len(bodies) == 2
    assert "<!-- sousbot-handoff:brief-0001/a-01-builder -->" in bodies[0]
    assert "<!-- sousbot-handoff:brief-0001/a-02-reviewer -->" in bodies[1]


def test_task_left_running_at_merge_stops_when_ci_times_out(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    state = run(project)
    store = RunStore.for_brief(project, "0001")
    store.update_task("a", status="running", reason=None)  # as an older crash could leave it
    run_task(project, project / TASKS, "a")
    final = store.task_state("a")
    assert final["status"] == "stopped" and final["step"] == "pr_open"
    assert final["reason"] == state["reason"]


@pytest.mark.parametrize("merged", [False, True])
def test_closed_pr_gets_no_more_handoffs(project: Path, fake_codex, fake_gh, merged) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
    data = fake_gh.state()
    data["fail"] = [{"method": "POST", "path": "comments", "times": 1, "message": "HTTP 502"}]
    fake_gh.set(data)
    run_task(project, project / TASKS, "a")
    store = RunStore.for_brief(project, "0001")
    assert store.task_state("a")["status"] == "failed"
    data = fake_gh.state()
    data["pulls"][0]["state"] = "closed"  # the owner closed it
    data["pulls"][0]["merged"] = merged
    old_body = data["pulls"][0]["body"]
    fake_gh.set(data)
    if merged:
        from sousbot.taskcmd import load_context, make_engine

        make_engine(load_context(project, project / TASKS, "a")).step_pr(store.task_state("a"))
    else:
        assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
        run_task(project, project / TASKS, "a")
    state = store.task_state("a")
    assert state["status"] == "stopped" and state["step"] == "pr_closed"
    assert f"is {'merged' if merged else 'closed'}" in state["reason"]
    assert fake_gh.state()["comments"].get("1", []) == []
    assert fake_gh.state()["pulls"][0]["body"] == old_body
    assert not any(c["method"] == "PATCH" for c in fake_gh.calls())


@pytest.mark.parametrize("update_fails", [False, True])
def test_owner_fix_refreshes_open_pr_description(project: Path, fake_codex, fake_gh, update_fails) -> None:
    # R4: previously relied on a go task getting no request.
    fixer = dict(PASS, write={"result.txt": "pass\n", "fix.txt": "fixed\n"},
                 output={"summary": "Applied owner change.", "follow_ups": ["Add fix metrics."]})
    fake_codex.set({"builder": [PASS], "fixer": [fixer], "reviewer": [{}, {}]})
    state = run(project)
    assert state["status"] == "stopped"
    initial = fake_gh.state()["pulls"][0]
    store = RunStore.for_brief(project, "0001")
    apply_decision(store, "a", {"decision": "fix", "changes": [
        {"title": "Adjust output", "body": "Record the requested change."},
    ]})
    if update_fails:
        data = fake_gh.state()
        data["fail"] = [{"method": "PATCH", "path": "pulls/1", "times": 1,
                         "message": "HTTP 422: update refused"}]
        fake_gh.set(data)
    run_task(project, project / TASKS, "a")
    state = store.task_state("a")
    if update_fails:
        assert state["status"] == "failed" and state["step"] == "pr"
        assert "update refused" in state["error"]
        assert state["posted_handoffs"] == state["handoffs"]
        assert fake_gh.state()["pulls"][0]["body"] == initial["body"]
        assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
        run_task(project, project / TASKS, "a")
        state = store.task_state("a")
    assert state["status"] == "stopped" and state["step"] == "pr_open"
    pr = fake_gh.state()["pulls"][0]
    assert pr["title"] == initial["title"]
    assert "Fix (fix round 1): Applied owner change." in pr["body"]
    assert "Fix rounds: 1" in pr["body"]
    assert "- Add logging." in pr["body"] and "- Add fix metrics." in pr["body"]
    assert sum(c["body"] != "@codex review" for c in fake_gh.state()["comments"]["1"]) == 4
    writes = [c for c in fake_gh.calls() if c["method"] in ("POST", "PATCH")
              and (c.get("payload") or {}).get("body") != "@codex review"
              and c["path"] in ("repos/acme/app/issues/1/comments", "repos/acme/app/pulls/1")]
    assert writes[-1]["method"] == "PATCH" and writes[-1]["payload"] == {"body": pr["body"]}


def test_reviewer_one_way_door_counts(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{"output": {"door": "one-way"}}]})
    state = run(project)
    assert state["level"] == "stop"
    assert "Level: stop. One-way door set by the reviewer, fix round 0." in fake_gh.state()["pulls"][0]["body"]
    assert "\nDoor: one-way (set by the reviewer, fix round 0)\n" in fake_gh.state()["pulls"][0]["body"]


def test_fresh_start_replaces_an_abandoned_remote_branch(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS, PASS], "reviewer_default": {}})
    first = run(project)
    old_sha = first["pushed_sha"]
    data = fake_gh.state()
    data["pulls"][0]["state"] = "closed"  # the owner closed the first PR
    fake_gh.set(data)
    outcome = start_task(project, project / TASKS, "a", fresh=True, spawn=lambda ctx: 1)
    assert outcome.code == 0, outcome.message
    run_task(project, project / TASKS, "a")
    state = RunStore.for_brief(project, "0001").task_state("a")
    assert state["step"] == "pr_open", state.get("error")
    assert state["replaced_remote_sha"] == old_sha
    assert git(origin(project), "rev-parse", "task/0001-a") == state["pushed_sha"] != old_sha


def test_remote_branch_with_an_open_pr_is_never_replaced(project: Path, fake_codex, fake_gh) -> None:
    fake_codex.set({"builder": [PASS, PASS], "reviewer_default": {}})
    first = run(project)
    data = fake_gh.state()
    data["pulls"][0]["state"] = "closed"
    fake_gh.set(data)
    assert start_task(project, project / TASKS, "a", fresh=True, spawn=lambda ctx: 1).code == 0
    fake_gh.add_pr("task/0001-a")  # someone opened a PR on the old branch meanwhile
    run_task(project, project / TASKS, "a")
    state = RunStore.for_brief(project, "0001").task_state("a")
    assert state["status"] == "failed" and "not replacing it" in state["error"]
    assert git(origin(project), "rev-parse", "task/0001-a") == first["pushed_sha"]


def test_divergent_remote_work_is_never_replaced_without_fresh(project: Path, fake_codex, fake_gh, tmp_path: Path) -> None:
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    other = tmp_path / "other-machine"
    git(tmp_path, "clone", "-q", str(origin(project)), str(other))
    git(other, "config", "user.email", "o@example.com")
    git(other, "config", "user.name", "Other")
    git(other, "checkout", "-q", "-b", "task/0001-a")
    (other / "theirs.txt").write_text("work from another machine\n")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "their work")
    git(other, "push", "-q", "origin", "task/0001-a")
    theirs = git(other, "rev-parse", "HEAD")

    state = run(project)  # an ordinary first start, no --fresh
    assert state["status"] == "failed" and "not replacing them" in state["error"]
    assert git(origin(project), "rev-parse", "task/0001-a") == theirs



def body_for(tmp_path: Path, handoffs: list[dict], **changes) -> str:
    task = simple_task("a")
    task.update(changes)
    path = tmp_path / "0001-tasks.json"
    path.write_text(json.dumps({"brief": "docs/briefs/0001-example.md",
                                "worker_run_budget": 4, "tasks": [task]}), encoding="utf-8")
    tasks = load_task_list(path)
    return pr_body(tasks.get("a"), tasks, handoffs, {})


def test_ninety_character_goal_title_ends_at_a_whole_word() -> None:
    goal = "Implement " + "readable " * 8 + "outputxx"
    assert len(goal) == 90
    task = Task("a", goal, "done", [], [], "go", "pytest")
    title = pr_title(task)
    assert title == f"a: {goal}"[:69].rsplit(" ", 1)[0] + "..."
    assert len(title) <= 72


def test_single_overlong_word_does_not_lose_the_goal() -> None:
    task = Task("a", "x" * 90, "done", [], [], "go", "pytest")
    assert pr_title(task) == "a: " + "x" * 66 + "..."


def test_follow_ups_keep_first_form_after_normalizing(tmp_path: Path) -> None:
    body = body_for(tmp_path, [
        {"role": "reviewer", "door": "two-way", "findings": [],
         "follow_ups": ["Add   logging.", " add logging ", "ADD\tLOGGING.", "Add metrics."]},
    ])
    assert body.split("## Suggested follow-ups\n\n")[1].split("\n\n")[0] == (
        "- Add   logging.\n- Add metrics."
    )


@pytest.mark.parametrize("fix_round, source", [(None, "reviewer"), (0, "reviewer, fix round 0"),
                                               (1, "reviewer, fix round 1")])
def test_door_names_first_one_way_handoff(tmp_path: Path, fix_round, source) -> None:
    reviewer = {"role": "reviewer", "door": "one-way", "findings": [], "follow_ups": []}
    if fix_round is not None:
        reviewer["fix_round"] = fix_round
    later = dict(reviewer, role="fixer", attempt=1, summary="Fixed.", test_exit_code=0,
                 recheck_sandboxed=True, verified_by_runner="yes", stop_files_changed=[],
                 blast_radius="Task output.", fix_round=2)
    body = body_for(tmp_path, [reviewer, later])
    assert f"\nDoor: one-way (set by the {source})\n" in body
    assert f"Level: stop. One-way door set by the {source}." in body


def test_two_way_body_and_verbatim_brief_note(tmp_path: Path) -> None:
    note = "  Required text.\n\nKeep **this** spacing.  "
    body = body_for(tmp_path, [], pr_note=note)
    assert "\nDoor: two-way\n" in body
    assert f"Done when: check.py exits 0.\n\n## Note from the brief\n\n{note}\n\n## Summary" in body


def test_brief_note_section_is_optional(tmp_path: Path) -> None:
    assert "## Note from the brief" not in body_for(tmp_path, [])


@pytest.mark.parametrize("role, fix_round, label", [
    ("builder", 0, "Build"),
    ("fixer", 2, "Fix (fix round 2)"),
    ("builder", None, "Build (attempt 1)"),
    ("fixer", None, "Fix (attempt 1)"),
])
def test_summary_labels_role_and_round(tmp_path: Path, role, fix_round, label) -> None:
    handoff = dict(role=role, attempt=1, summary="Updated output.", door="two-way",
                   test_exit_code=0, recheck_sandboxed="yes", verified_by_runner="yes",
                   stop_files_changed=[], blast_radius="Task output.", follow_ups=[])
    if fix_round is not None:
        handoff["fix_round"] = fix_round
    body = body_for(tmp_path, [handoff])
    assert f"## Summary (worker's claims)\n\n- {label}: Updated output.\n" in body


def test_two_fix_rounds_reach_pr_summary_and_comments(project: Path, fake_codex, fake_gh) -> None:
    write_tasks(project, [simple_task("a")], budget=8)
    review = {"output": {"findings": [FINDING]}}
    fake_codex.set({"builder": [PASS], "fixer": [PASS, PASS],
                    "reviewer": [review, review, {"output": {"door": "one-way"}}]})
    state = run(project)
    store = RunStore.for_brief(project, "0001")
    for fix_round in (1, 2):
        assert state["status"] == "needs_planner"
        apply_decision(store, "a", {"decision": "fix"})
        run_task(project, project / TASKS, "a")
        state = store.task_state("a")
        assert state["fix_round"] == fix_round

    handoffs = [json.loads((store.handoffs_dir / f"{stem}.json").read_text(encoding="utf-8"))
                for stem in state["handoffs"]]
    assert [(h["role"], h["fix_round"]) for h in handoffs] == [
        ("builder", 0), ("reviewer", 0), ("fixer", 1), ("reviewer", 1),
        ("fixer", 2), ("reviewer", 2),
    ]
    body = fake_gh.state()["pulls"][0]["body"]
    assert "\n- Build: " in body
    assert "\n- Fix (fix round 2): " in body
    assert "\nDoor: one-way (set by the reviewer, fix round 2)\n" in body
    headings = [c["body"].splitlines()[0] for c in fake_gh.state()["comments"]["1"]]
    assert "### Handoff: fixer for a (fix round 2)" in headings
    assert "### Handoff: reviewer for a (fix round 2)" in headings


def test_blast_radius_includes_builder_and_test_only_fixer(tmp_path: Path) -> None:
    builder = dict(role="builder", attempt=1, summary="Changed behavior.", door="two-way",
                   test_exit_code=0, recheck_sandboxed="yes", verified_by_runner="yes",
                   stop_files_changed=[], blast_radius="Application behavior.", follow_ups=[])
    fixer = dict(builder, role="fixer", fix_round=1, summary="Added tests.",
                 blast_radius="Tests only.")
    duplicate = dict(fixer, fix_round=2)
    body = body_for(tmp_path, [builder, fixer, duplicate])
    assert "\nBlast radius: Application behavior. Tests only.\n" in body


def test_advisor_comment_scrub_and_pr_body_rebuilt(project, fake_codex, fake_gh):
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    run(project)
    store = RunStore.for_brief(project, "0001")
    store.update_task("a", status="needs_planner", needs=dict(kind="ruling", step="build"))
    decision = dict(decision="retry", ruling=f"Use {Path.home()}/work/result.txt",
                    decided_by="advisor", advisor_reason="Reason marker",
                    advisor_rejected="Rejected marker", advisor_report="private/report.md")
    apply_decision(store, "a", decision)
    comment = fake_gh.state()["comments"]["1"][-1]["body"]
    assert "Reason marker" in comment and "Rejected marker" in comment
    assert str(Path.home()) not in comment and "private/report.md" not in comment
    assert "result.txt" in comment
    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    run_task(project, project / TASKS, "a")
    body = fake_gh.state()["pulls"][0]["body"]
    assert "## Advisor decisions" in body
    assert "Reason marker" in body and "Rejected marker" in body
    assert "private/report.md" not in body


# Brief 0012 PR failure log regression, version 1.
@pytest.mark.parametrize("scenario,record_count,post_count", [
    ("retry", 1, 2), ("lost", 1, 1), ("both", 2, 2), ("lookup", 1, 1),
    ("headers", 1, 2), ("body", 1, 2),
])
def test_pr_creation_failure_log(project, fake_codex, fake_gh, monkeypatch,
                                 scenario, record_count, post_count):
    from sousbot import github
    from sousbot.state import iso, now

    fake_codex.set({"builder": [PASS], "reviewer": [{}]})
    assert start_task(project, project / TASKS, "a", spawn=lambda ctx: 1).code == 0
    data = fake_gh.state()
    data["fail"] = [{"method": "POST", "path": "pulls", "times": 1,
                     "message": "first failure", "stdout": "HTTP/2.0 502 Bad Gateway\n\n"}]
    if scenario == "both":
        data["fail"].append({"method": "POST", "path": "pulls", "times": 1,
                             "message": "second failure"})
    if scenario == "lookup":
        data["fail"].append({"method": "GET", "path": "pulls", "times": 1,
                             "message": "HTTP 403: lookup failed"})
    if scenario == "lost":
        data["fail"] = []
        data["pr_answer_lost"] = True
    if scenario in ("headers", "body"):
        data["fail"][0].update(
            exit_code=0,
            stdout="HTTP/2.0 201 Created" + ("\n\n" if scenario == "body" else "\n") + "invalid",
        )
    fake_gh.set(data)
    store = RunStore.for_brief(project, "0001")
    pauses = []

    def pause(seconds):
        records = [r for r in store.read_log() if r.get("type") == "pr_create_failed"]
        assert len(records) == 1  # Durable before the retry wait.
        pauses.append(seconds)

    monkeypatch.setattr(github, "sleep", pause)
    before = iso(now())
    run_task(project, project / TASKS, "a")
    after = iso(now())
    state = store.task_state("a")
    records = [r for r in store.read_log() if r.get("type") == "pr_create_failed"]
    assert len(records) == record_count
    assert [r["attempt"] for r in records] == list(range(1, record_count + 1))
    for record in records:
        assert record["task"] == "a" and before <= record["at"] <= after
        assert record["error"]
    expected_status = "unknown" if scenario == "lost" else 201 if scenario in ("headers", "body") else 502
    assert records[0]["status"] == expected_status
    if scenario in ("headers", "body"):
        assert ("JSON" if scenario == "body" else "headers") in records[0]["error"]
    posts = [c for c in fake_gh.calls() if c["path"].endswith("/pulls") and c["method"] == "POST"]
    assert len(posts) == post_count
    if scenario in ("both", "lookup"):
        assert state["status"] == "failed" and state["step"] == "pr"
        assert fake_gh.state()["pulls"] == []
        if scenario == "both":
            assert records[1]["status"] == "unknown"
            assert "first failure" in state["error"] and "second failure" in state["error"]
        else:
            assert "lookup failed" in state["error"]
    else:
        assert state["step"] == "pr_open" and len(fake_gh.state()["pulls"]) == 1
    assert pauses == ([60] if scenario in ("retry", "both", "headers", "body") else [])
