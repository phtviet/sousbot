"""Close-out combines GitHub evidence with the brief's local run log."""

import json

import pytest

from sousbot import cli, github

API_LIST = github.api_list


@pytest.mark.parametrize("case", ["matching", "no_record", "wrong_commit", "quoted", "none"])
def test_advisor_merges_require_exact_comment_and_merge_record(evidence, monkeypatch, case):
    from sousbot.closeout import draft_closeout

    root, path, _ = evidence
    charter = "Advisor under the charter: merged; loosens a guard: no"
    original = github.api_list

    def api_list(endpoint, **kwargs):
        items = original(endpoint, **kwargs)
        if endpoint.endswith("pulls?state=all"):
            for pr in items:
                pr["merge_commit_sha"] = "merge-sha"
        if endpoint.endswith("issues/1/comments") and case != "none":
            return [{"body": f"Quoted: {charter}" if case == "quoted" else f"  {charter}\n"}]
        return items

    monkeypatch.setattr(github, "api_list", api_list)
    if case in ("matching", "wrong_commit", "quoted"):
        record = {"type": "advisor_merge", "pr": 1,
                  "merge_commit": "other" if case == "wrong_commit" else "merge-sha"}
        (root / ".sousbot/runs/brief-0002/run-log.jsonl").write_text(
            json.dumps(record) + "\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    section = draft_closeout(root, path, "1.0.0").split("## Advisor merges\n")[1].split("\n## ")[0]
    if case == "matching":
        assert "#1" in section and "merge-sha" in section
        assert "counted as the owner's" not in section
    elif case in ("no_record", "wrong_commit"):
        assert "#1" in section
        assert "charter comment without a runner merge record: counted as the owner's" in section
    else:
        assert section.strip() == "No advisor merges."
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_codex_inline_comments_include_all_attempts_and_log_status(evidence, monkeypatch):
    from sousbot.closeout import draft_closeout
    from sousbot.codex_review import BOT

    root, path, _ = evidence
    original = github.api_list
    comments = {
        1: [{"id": 101, "user": {"login": BOT},
             "body": "**<sub>![P2 Badge](https://example.com/badge)</sub> Check totals**\nDetails",
             "path": "app.py", "line": 12, "commit_id": "older",
             "html_url": "https://github.com/acme/app/pull/1#discussion_r101"}],
        2: [{"id": 102, "user": {"login": BOT}, "body": "**Check export**\nP3",
             "path": "export.py", "line": None, "original_line": 7,
             "html_url": "https://github.com/acme/app/pull/2#discussion_r102"},
            {"id": 103, "user": {"login": "reviewer"}, "body": "Human inline note"}],
        9: [{"id": 104, "user": {"login": BOT}, "body": "Check old attempt",
             "path": "old.py", "line": 4,
             "html_url": "https://github.com/acme/app/pull/9#discussion_r104"}],
    }

    def api_list(endpoint, **kwargs):
        for number, items in comments.items():
            if endpoint.endswith(f"/pulls/{number}/comments"):
                return items
        if endpoint.endswith("/pulls?state=all"):
            return list(reversed(original(endpoint, **kwargs)))
        return original(endpoint, **kwargs)

    monkeypatch.setattr(github, "api_list", api_list)
    log = root / ".sousbot/runs/brief-0002/run-log.jsonl"
    records = [{"type": "codex_comment", "comment_id": 101},
               {"type": "other", "comment_id": 102}]
    log.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    draft = draft_closeout(root, path, "1.0.0")
    section = draft.split("## Codex inline comments\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("- ")]
    assert len(lines) == 3
    for line, number, priority, title, location, logged in zip(
        lines, [1, 2, 9], ["P2", "P3", "none"],
        ["Check totals", "Check export", "Check old attempt"],
        ["app.py:12", "export.py:7", "old.py:4"], ["yes", "no", "no"], strict=True,
    ):
        comment = comments[number][0]
        for text in [f"#{number}", priority, title, location,
                     comment["html_url"], f"in run log: {logged}"]:
            assert text in line
    followups = draft.split("## Follow-ups\n", 1)[1].split("\n## ", 1)[0]
    for number, priority in [(1, "P2"), (2, "P3"), (9, "none")]:
        assert any(priority in line and comments[number][0]["html_url"] in line
                   for line in followups.splitlines())
    assert "Human inline note" not in section
    assert "Human inline note" not in followups


def test_no_codex_inline_comments(evidence):
    from sousbot.closeout import draft_closeout

    root, path, _ = evidence
    draft = draft_closeout(root, path, "1.0.0")
    section = draft.split("## Codex inline comments\n", 1)[1].split("\n## ", 1)[0]
    assert section.strip() == "No Codex inline comments."


def test_missing_run_log_refuses_with_task_list_number(evidence):
    from sousbot.closeout import CloseoutError, draft_closeout

    root, path, calls = evidence
    (root / ".sousbot/runs/brief-0002/run-log.jsonl").unlink()
    with pytest.raises(CloseoutError) as exc:
        draft_closeout(root, path, "1.0.0")
    assert str(exc.value) == "run log not found: .sousbot/runs/brief-0002/run-log.jsonl"
    assert calls == []


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    path = tmp_path / "0002-tasks.json"
    path.write_text(json.dumps({
        "brief": "brief.md", "worker_run_budget": 8,
        "tasks": [{"id": name, "goal": "Build", "done_when": "Tests pass",
                   "files": ["app.py"], "depends_on": [], "level": "go",
                   "test_command": "pytest"} for name in ["a", "b"]],
    }), encoding="utf-8")
    (tmp_path / "brief.md").write_text(
        "Status: Planned | Target version: 1.0.0\n\n# Brief 0002: Weekly report\n\n"
        "### Real-use check\n"
        "The owner uses the report each week.\n\n### Serious harm\nLost data.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(github, "repo_slug", lambda root: "acme/app")
    calls = []

    def api_list(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint.endswith("/pulls?state=all"):
            return [{"number": n, "merged_at": "today" if n != 9 else None,
                     "head": {"ref": branch, "repo": {"full_name": "acme/app"}},
                     "base": {"ref": "main"}, "body": body}
                    for n, branch, body in [
                        (1, "task/0002-a", "## Suggested follow-ups\n\n- Later finding: Add export.\n"),
                        (2, "task/0002-b", "## Suggested follow-ups\n\n- add   export.\n"),
                        (3, "task/0001-a", "## Later\n- Unrelated\n"),
                        (9, "task/0002-a", "## Later\n- Keep old attempt\n")]]
        if endpoint.endswith("/issues/2/comments"):
            return [{"body": "## Later findings\n\n- Check totals\n  across currencies\n\n## Other\n- Ignore this\n"}]
        return []

    monkeypatch.setattr(github, "api_list", api_list)
    log = tmp_path / ".sousbot/runs/brief-0002/run-log.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text("", encoding="utf-8")
    return tmp_path, path, calls


def test_draft_gathers_all_prs_merges_duplicates_and_keeps_sources(evidence):
    from sousbot.closeout import draft_closeout

    root, path, calls = evidence
    draft = draft_closeout(root, path, "1.0.0")
    assert "Status: Done | Version: 1.0.0 | PRs: #1, #2, #9" in draft
    proposals = draft.split("## Full PR evidence")[0]
    assert proposals.count("Add export.") == 1
    assert "#1, #2" in draft
    assert "Keep old attempt" in draft
    assert "Check totals across currencies" in draft
    assert "Unrelated" not in draft and "Ignore this" not in proposals
    assert "repos/acme/app/issues/9/comments" in calls
    for text in ["CHANGELOG", "VISION", "retro", "suggested test or rule",
                 "hands-on minutes", "VISION and AGENTS.md changes wait for owner approval",
                 "- [ ] in real use? The owner uses the report each week.",
                 "Door: two-way", "Blast radius:", "## Suggested follow-ups"]:
        assert text in draft
    assert (root / "brief.md").read_text().startswith("Status: Planned")


def test_draft_proposes_each_finding_and_map_edits(evidence):
    from sousbot.closeout import draft_closeout

    root, path, _ = evidence
    draft = draft_closeout(root, path, "1.0.0")
    followups = draft.split("## Follow-ups\n", 1)[1].split("\n## ", 1)[0]
    assert "Create each as an issue labelled `proposed` plus its kind" in followups
    for finding, sources in [
        ("Add export.", "#1, #2"),
        ("Check totals across currencies", "#2"),
        ("Keep old attempt", "#9"),
    ]:
        assert (
            f"- {finding} (sources: {sources}). "
            "Kind: [technical or business]. "
            "Recommendation: [keep, drop or fold into a brief; reason]."
        ) in followups
    proposals = draft.split("## Full PR evidence", 1)[0].lower()
    for obsolete in ["issues wait for owner approval", "issue or skip",
                     "pending owner approval", "create only approved issues"]:
        assert obsolete not in proposals
    edits = draft.split("## Map issue edits\n", 1)[1].split("\n## ", 1)[0]
    for placeholder in ["Sequence ticks: [old line -> new line]",
                        "Fog answers: [old line -> new line, with answer link]",
                        "Corrected lines: [old line -> new line]"]:
        assert placeholder in edits
    assert (
        "Ask the owner to tick any earlier brief's box whose real-use check "
        "is this brief's run."
    ) in draft


@pytest.mark.parametrize("heading,number,name", [
    ("# Brief 0002: Weekly report", "0002", "Weekly report"),
    ("# Brief 0042: A later brief's report", "0042", "A later brief's report"),
    ("# Brief: Weekly report", "0002", "Weekly report"),
])
def test_draft_real_use_status_and_map_box_belong_to_brief_r17(evidence, monkeypatch,
                                                            heading, number, name):
    from sousbot.closeout import draft_closeout
    from sousbot.startcheck import read_real_use_boxes

    root, path, _ = evidence
    brief = root / "brief.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace(
        "# Brief 0002: Weekly report", heading), encoding="utf-8")
    draft = draft_closeout(root, path, "1.0.0")
    status = draft.split("## Brief status proposal\n\n", 1)[1].splitlines()[0]
    assert status == (
        "Status: Done | Version: 1.0.0 | PRs: #1, #2, #9 | "
        "Real use: pending owner confirmation"
    )
    comment = draft.split("## Map issue proposal\n\n", 1)[1].split("\n## ", 1)[0]
    assert comment.startswith(
        f"Brief {number} ({name}) is delivered\n\n"
        "- [ ] in real use? The owner uses the report each week.\n"
    )
    (root / "AGENTS.md").write_text("map-issue: 1\n", encoding="utf-8")
    monkeypatch.setattr(github, "api_list", lambda *args, **kwargs: [{
        "id": 7, "author_association": "OWNER", "body": comment,
    }])
    boxes = read_real_use_boxes(root)
    assert boxes.errors == [] and boxes.stray == []
    assert [(box["brief"], box["ticked"]) for box in boxes.boxes] == [(number, False)]


def test_draft_marks_missing_brief_name_for_planner(evidence):
    from sousbot.closeout import draft_closeout

    root, path, _ = evidence
    brief = root / "brief.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace(
        "# Brief 0002: Weekly report", "# Weekly report"), encoding="utf-8")
    draft = draft_closeout(root, path, "1.0.0")
    assert "Brief 0002 ([planner: Brief name missing]) is delivered" in draft


def test_closeout_refuses_until_every_task_merged(evidence, monkeypatch):
    from sousbot.closeout import CloseoutError, draft_closeout

    root, path, _ = evidence
    original = github.api_list
    monkeypatch.setattr(github, "api_list", lambda endpoint, **kw: [
        p for p in original(endpoint, **kw) if p.get("number") != 2])
    with pytest.raises(CloseoutError, match="b.*no merged PR"):
        draft_closeout(root, path, "1.0.0")


@pytest.mark.parametrize("repo,base", [("fork/app", "main"), ("acme/app", "experiment")])
@pytest.mark.parametrize("has_delivery_pr", [False, True])
def test_ignores_prs_from_forks_or_other_bases(evidence, monkeypatch, repo, base,
                                             has_delivery_pr):
    from sousbot.closeout import CloseoutError, draft_closeout

    root, path, calls = evidence
    original = github.api_list
    unrelated = {
        "number": 20, "merged_at": "today",
        "head": {"ref": "task/0002-b", "repo": {"full_name": repo}},
        "base": {"ref": base}, "body": "## Later\n- Excluded PR body",
    }

    def api_list(endpoint, **kwargs):
        if endpoint.endswith("/pulls?state=all"):
            prs = original(endpoint, **kwargs)
            return [pr for pr in prs if has_delivery_pr or pr["number"] != 2] + [unrelated]
        if endpoint in {f"repos/acme/app/{surface}" for surface in (
            "issues/20/comments", "pulls/20/reviews", "pulls/20/comments",
        )}:
            calls.append(endpoint)
            return [{"body": "## Later\n- Excluded PR comment"}]
        return original(endpoint, **kwargs)

    monkeypatch.setattr(github, "api_list", api_list)
    if has_delivery_pr:
        draft = draft_closeout(root, path, "1.0.0")
        assert "Status: Done | Version: 1.0.0 | PRs: #1, #2, #9" in draft
        assert "Excluded PR body" not in draft
        assert "Excluded PR comment" not in draft
        assert "#20" not in draft
    else:
        with pytest.raises(CloseoutError, match="b: no merged PR"):
            draft_closeout(root, path, "1.0.0")
    assert not any("/20/" in endpoint for endpoint in calls)


def test_cli_draft_is_read_only(evidence, monkeypatch, capsys):
    root, path, _ = evidence
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    fake_list = github.api_list
    methods = []

    def api(endpoint, *, method="GET", **kwargs):
        methods.append(method)
        assert method not in {"POST", "PATCH", "PUT", "DELETE"}
        assert method == "GET"
        return fake_list(endpoint)

    monkeypatch.setattr(github, "api_list", API_LIST)
    monkeypatch.setattr(github, "gh_api", api)
    monkeypatch.setattr(cli, "find_repo_root", lambda start: root)
    with pytest.raises(SystemExit) as exc:
        cli.main(["closeout", str(path), "--version", "1.0.0"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert "Status: Done" in output
    assert "## Brief report draft (docs/reports/0002.md)" in output
    assert output.index("## Full PR evidence") < output.index("## Brief report draft")
    assert 'brief: "0002"' in output
    assert "## Codex findings" in output
    assert "## Advisor's notes" in output
    assert methods and set(methods) == {"GET"}
    assert {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_missing_real_use_check_refuses(evidence):
    from sousbot.closeout import CloseoutError, draft_closeout

    root, path, _ = evidence
    (root / "brief.md").write_text("Status: Planned\n")
    with pytest.raises(CloseoutError, match="Real-use check"):
        draft_closeout(root, path, "1.0.0")


def test_reads_every_page_and_review_surface(evidence, monkeypatch):
    from sousbot.closeout import draft_closeout

    root, path, _ = evidence
    original_list = github.api_list
    prs = original_list("repos/acme/app/pulls?state=all")
    # Use the real paginator, with enough PRs and comments to require a second page.
    monkeypatch.setattr(github, "api_list", API_LIST)
    calls = []

    def api(endpoint, *, fields):
        calls.append((endpoint, fields["page"]))
        if endpoint.endswith("pulls?state=all"):
            return ([{"number": n, "head": {"ref": "unrelated"}}
                     for n in range(100, 200)] if fields["page"] == "1" else prs)
        if endpoint.endswith("issues/1/comments"):
            return ([{"body": "Nothing"}] * 100 if fields["page"] == "1"
                    else [{"body": "## Later\n- On page two"}])
        if endpoint.endswith("pulls/2/reviews"):
            return [{"body": "## Follow-ups\n- From review"}]
        if endpoint.endswith("pulls/2/comments"):
            return [{"body": "- Later finding: From inline comment"}]
        return []

    monkeypatch.setattr(github, "gh_api", api)
    draft = draft_closeout(root, path, "1.0.0")
    for text in ["On page two", "From review", "From inline comment"]:
        assert text in draft
    assert ("repos/acme/app/pulls?state=all", "2") in calls
    assert ("repos/acme/app/issues/1/comments", "2") in calls


def test_cli_reports_github_failure_without_a_partial_draft(evidence, monkeypatch, capsys):
    root, path, _ = evidence
    monkeypatch.setattr(cli, "find_repo_root", lambda start: root)

    def unavailable(*args, **kwargs):
        raise github.GitHubError("pagination limit reached")

    monkeypatch.setattr(github, "api_list", unavailable)
    with pytest.raises(SystemExit) as exc:
        cli.main(["closeout", str(path), "--version", "1.0.0"])
    assert exc.value.code == 1
    assert capsys.readouterr().out == "close-out refused: pagination limit reached\n"


@pytest.mark.parametrize("brief", ["../outside.md", ""])
def test_refuses_brief_outside_repo_or_missing_path(evidence, brief):
    from sousbot.closeout import CloseoutError, draft_closeout

    root, path, _ = evidence
    data = json.loads(path.read_text())
    data["brief"] = brief
    path.write_text(json.dumps(data))
    with pytest.raises(CloseoutError, match="inside the repository"):
        draft_closeout(root, path, "1.0.0")
