"""Start-check contract tests, version 1."""

import json
import os
from pathlib import Path

import pytest

from sousbot import cli, startcheck


@pytest.fixture
def check_env(repo, fake_gh, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / "AGENTS.md").write_text("map-issue: 1\n", encoding="utf-8")
    fake_gh.set({"contents": {"docs/briefs/0012-last.md":
        "Status: Done | Real use: confirmed\n"}, "main_sha": "main-head",
        "ci": {"state": "success", "statuses": [{"state": "success"}]}})
    return repo, fake_gh


def run(brief="0013", *options):
    with pytest.raises(SystemExit) as result:
        cli.main(["start-check", brief, *options])
    return result.value.code


def document(fake, number, status):
    data = fake.state()
    data.setdefault("contents", {})[f"docs/briefs/{number}-last.md"] = status + "\n"
    fake.set(data)


def box(fake, brief="0012", checked=False, association="OWNER", prefix=None):
    data = fake.state()
    comments = data.setdefault("comments", {}).setdefault("1", [])
    comments.append({"id": len(comments) + 1, "author_association": association,
                     "body": (prefix if prefix is not None else f"Brief {brief}")
                     + f"\n- [{'x' if checked else ' '}] in real use?"})
    fake.set(data)


def record(repo, brief="0013"):
    return repo / ".sousbot" / "start-checks" / f"{brief}.json"


@pytest.mark.parametrize("closed", [False, True])
def test_brief_name_mentioning_another_number_is_read_as_itself(check_env, capsys, closed):
    repo, fake = check_env
    data = fake.state()
    status = "Status: Done | Real use: confirmed" if closed else "Status: Building"
    data["contents"]["docs/briefs/0013-follow-up-to-0012.md"] = status + "\n"
    fake.set(data)
    own = startcheck.read_status("owner/project", "0013")
    earlier = startcheck.read_status("owner/project", "0012")
    assert not own.errors and own.brief == "0013" and own.line == status
    assert not earlier.errors and earlier.brief == "0012" and earlier.closed
    assert run("0014") == (0 if closed else 1)
    if closed:
        assert record(repo, "0014").exists()
    else:
        assert "close-out: brief 0013" in capsys.readouterr().err
        assert not record(repo, "0014").exists()


@pytest.mark.parametrize("brief", ["0011", "0013"])
@pytest.mark.parametrize("no_ci", [False, True])
def test_higher_brief_requires_next_number(check_env, capsys, brief, no_ci):
    repo, fake = check_env
    document(fake, "0014", "Status: Done | Real use: confirmed")
    if no_ci:
        data = fake.state()
        data["ci"] = {"state": "pending", "statuses": []}
        fake.set(data)
    assert run(brief) == 1
    output = capsys.readouterr().err
    assert "0015" in output and "0014" in output
    if no_ci:
        assert "CI on main" in output
    assert not record(repo, brief).exists()


@pytest.mark.parametrize("checked", [False, True])
def test_real_use_brief_name_mentioning_another_number(check_env, checked):
    repo, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=checked,
        prefix="Brief 0012 (Preparing for Brief 0013) is delivered")
    result = startcheck.read_real_use_boxes(repo)
    assert not result.errors and not result.stray
    assert [(b["brief"], b["ticked"]) for b in result.boxes] == [("0012", checked)]
    assert run() == (0 if checked else 1)
    assert record(repo).exists() == checked


def test_empty_comment_bodies_do_not_hide_boxes(check_env):
    repo, fake = check_env
    document(fake, "0012", "Status: Done")
    data = fake.state()
    data["comments"] = {"1": [{"id": 1}, {"id": 2, "body": None}, {"id": 3, "body": ""}]}
    fake.set(data)
    box(fake, checked=True)
    result = startcheck.read_real_use_boxes(repo)
    assert not result.errors
    assert [(b["brief"], b["ticked"]) for b in result.boxes] == [("0012", True)]
    assert run() == 0


def test_closeout_refusal(check_env, capsys):
    repo, fake = check_env
    document(fake, "0012", "Status: Building | Real use: confirmed")
    assert run() == 1
    assert "close-out" in capsys.readouterr().err.lower()
    assert not record(repo).exists()


def test_ci_refusal(check_env, capsys):
    _, fake = check_env
    data = fake.state()
    data["ci"] = {"state": "pending", "statuses": [{"state": "pending"}]}
    fake.set(data)
    assert run() == 1
    assert "CI" in capsys.readouterr().err


def test_another_brief_refusal(check_env, capsys):
    _, fake = check_env
    document(fake, "0011", "Status: Building | Real use: confirmed")
    assert run() == 1
    assert "another brief" in capsys.readouterr().err.lower()


def test_real_use_refusal(check_env, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    assert run() == 1
    assert "real use" in capsys.readouterr().err.lower()


def test_all_reasons(check_env, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Building")
    document(fake, "0011", "Status: Building")
    data = fake.state()
    data["ci"] = {"state": "failure", "statuses": [{"state": "failure"}]}
    fake.set(data)
    assert run() == 1
    text = capsys.readouterr().err.lower()
    assert all(word in text for word in ("close-out", "ci", "another brief", "real use"))


@pytest.mark.parametrize("checked,expected", [(True, 0), (False, 1)])
def test_map_box(check_env, checked, expected):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=checked)
    assert run() == expected


@pytest.mark.parametrize("closed", [False, True])
def test_confirmed_and_repeat_without_github(check_env, closed):
    repo, fake = check_env
    assert run() == 0
    before = fake.calls()
    document(fake, "0013", "Status: Done" if closed else "Status: Building")
    assert run() == 0
    assert fake.calls() == before
    assert json.loads(record(repo).read_text(encoding="utf-8"))["drops"] == []
    assert all(c["method"] == "GET" for c in before)


@pytest.mark.parametrize("status", ["Stopped", "Abandoned"])
def test_stopped_and_abandoned(check_env, status, capsys):
    _, fake = check_env
    document(fake, "0012", f"Status: {status}")
    assert run() == 0
    assert "0012" in capsys.readouterr().out


@pytest.mark.parametrize("intervening", [False, True])
@pytest.mark.parametrize("confirmed", [False, True])
def test_deferred_run(check_env, intervening, confirmed, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done | Real use: confirmed")
    document(fake, "0013", "Status: Done | checked by brief 0014's run")
    if intervening:
        document(fake, "0014", "Status: Done | Real use: confirmed")
    if confirmed:
        box(fake, brief="0013", checked=True)
    assert run("0015") == (0 if confirmed else 1)
    if not confirmed:
        assert "0013" in capsys.readouterr().err
        assert run("0015", "--anyway", "Owner needs the next run") == 0


def test_deferred_current_run(check_env, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done | checked by brief 0013's run")
    assert run() == 0
    assert "0013's run" in capsys.readouterr().out


@pytest.mark.parametrize("path", ["contents/docs/briefs", "contents/docs/briefs/0012-last.md",
    "commits/heads/main", "commits/main-head/status", "commits/main-head/statuses",
    "commits/main-head/check-runs", "issues/1/comments"])
def test_each_github_read_error(check_env, path, capsys):
    repo, fake = check_env
    document(fake, "0012", "Status: Done")
    data = fake.state()
    data["fail"] = [{"method": "GET", "path": path, "times": 10, "message": "HTTP 403 denied"}]
    fake.set(data)
    assert run() == 1
    assert "could not read" in capsys.readouterr().err
    assert not record(repo).exists()


def test_missing_status(check_env, capsys):
    _, fake = check_env
    document(fake, "0012", "# No status")
    assert run() == 1
    assert "Status" in capsys.readouterr().err


def test_missing_map_issue(check_env, capsys):
    repo, fake = check_env
    document(fake, "0012", "Status: Done")
    (repo / "AGENTS.md").write_text("# App\n", encoding="utf-8")
    assert run() == 1
    assert "map-issue" in capsys.readouterr().err


@pytest.mark.parametrize("options", [("--anyway", " "), ("--drop", " "),
    ("--anyway", "words", "--drop", "reason"), ("--drop", "reason")])
def test_invalid_options(check_env, options):
    repo, _ = check_env
    assert run("0013", *options) == 1
    assert not record(repo).exists()


@pytest.mark.parametrize("agent", [False, True])
def test_anyway_and_drop_history(check_env, monkeypatch, agent):
    repo, fake = check_env
    if agent:
        monkeypatch.setenv("CLAUDE_CODE_CHILD_SESSION", "1")
    else:
        monkeypatch.delenv("CLAUDE_CODE_CHILD_SESSION", raising=False)
    document(fake, "0012", "Status: Done")
    assert run("0013", "--anyway", "Use the next run") == 0
    first = json.loads(record(repo).read_text(encoding="utf-8"))
    assert first["anyway"]["recorded_from"] == ("an agent's session" if agent else "a terminal")
    assert run("0013", "--drop", "Changed direction") == 0
    assert run("0013", "--anyway", "Try again") == 0
    latest = json.loads(record(repo).read_text(encoding="utf-8"))
    assert latest["drops"][0]["anyway"] == first["anyway"]
    assert latest["drops"][0]["drop_reason"] == "Changed direction"
    assert latest["drops"][0]["passed_at"] == first["passed_at"]
    assert latest["drops"][0]["dropped_at"]


@pytest.mark.parametrize("value", ["broken", '{"format": 1, "project": "other/app"}'])
def test_bad_own_record_unchanged(check_env, value, capsys):
    repo, _ = check_env
    path = record(repo)
    path.parent.mkdir(parents=True)
    path.write_text(value, encoding="utf-8")
    assert run() == 1
    assert "0013.json" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == value


def test_sample_is_parsed_but_refused(check_env):
    assert cli.build_parser().parse_args(["start-check", "sample"]).brief == "sample"
    assert run("sample") == 1


def test_anyway_skips_both_real_use_parts(check_env):
    _, fake = check_env
    document(fake, "0012", "Status: Done | checked by brief 0013's run")
    document(fake, "0013", "Status: Done")
    assert run("0014") == 1
    assert run("0014", "--anyway", "Check both in the next run") == 0


def test_existing_task_answers_before_github(check_env):
    repo, fake = check_env
    from sousbot.state import RunStore

    RunStore.for_brief(repo, "0013").replace_task("a", {"status": "stopped"})
    assert run() == 0
    assert fake.calls() == []


def test_second_comment_page(check_env):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    data = fake.state()
    data["comments"] = {"1": [{"body": "A note", "id": n} for n in range(100)]}
    fake.set(data)
    box(fake, checked=True)
    assert run() == 0
    assert any(c["fields"].get("page") == "2" for c in fake.calls())


@pytest.mark.parametrize("prefix", ["Brief 0011, checked by brief 0012", "No brief here"])
def test_box_does_not_confirm_another_brief(check_env, prefix, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=True, prefix=prefix)
    assert run() == 1
    assert "0012" in capsys.readouterr().err


def test_earliest_brief_line_before_box(check_env):
    repo, fake = check_env
    box(fake, checked=True, prefix="Preamble\nBrief 0012 checked by brief 0013\nBrief 0013")
    result = startcheck.read_real_use_boxes(repo)
    assert [b["brief"] for b in result.boxes] == ["0012"]


def test_stray_does_not_refuse_alone(check_env, capsys):
    _, fake = check_env
    box(fake, prefix="No brief here")
    assert run() == 0
    assert "stray" in capsys.readouterr().out


@pytest.mark.parametrize("owner_checked", [True, False])
@pytest.mark.parametrize("stranger_checked", [True, False])
def test_stranger_changes_no_confirmation(check_env, owner_checked, stranger_checked, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=owner_checked)
    box(fake, checked=stranger_checked, association="NONE")
    assert run() == (0 if owner_checked else 1)
    output = capsys.readouterr()
    assert "stray" in output.out + output.err


@pytest.mark.parametrize("checked", [True, False])
def test_stranger_alone_confirms_nothing(check_env, checked):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=checked, association="CONTRIBUTOR")
    assert run() == 1


@pytest.mark.parametrize("last", [True, False])
def test_last_box_counts(check_env, last):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    box(fake, checked=not last)
    box(fake, checked=last)
    assert run() == (0 if last else 1)


def test_no_box_and_no_settled_status(check_env, capsys):
    _, fake = check_env
    document(fake, "0012", "Status: Done")
    assert run() == 1
    assert "no box was found" in capsys.readouterr().err


def test_earlier_open_box_with_no_named_run_does_not_refuse(check_env):
    _, fake = check_env
    document(fake, "0011", "Status: Done")
    box(fake, brief="0011", checked=False)
    assert run() == 0


@pytest.mark.parametrize("status", ["Stopped", "Abandoned"])
def test_earlier_stopped_real_use(check_env, status, capsys):
    _, fake = check_env
    document(fake, "0011", f"Status: {status} | checked by brief 0012's run")
    assert run() == 0
    assert "0011" in capsys.readouterr().out


def test_deferred_confirmed_in_status(check_env):
    _, fake = check_env
    document(fake, "0013", "Status: Done | checked by brief 0014's run | Real use: confirmed")
    assert run("0015") == 0


@pytest.mark.parametrize("ci", ["passed", "none", "pending", "failed"])
def test_first_brief_ci(check_env, ci, capsys):
    _, fake = check_env
    data = fake.state()
    data["contents"] = {"docs/briefs/0001-tasks.json": "{}",
                        "docs/briefs/0002-folder.md": {}}
    data["ci"] = {"state": {"passed": "success", "none": "pending", "pending": "pending",
                            "failed": "failure"}[ci],
                  "statuses": [] if ci == "none" else [{"state": {"passed": "success",
                            "pending": "pending", "failed": "failure"}[ci]}]}
    fake.set(data)
    assert run("0001") == (0 if ci in ("passed", "none") else 1)
    if ci == "none":
        assert "no CI checks reported" in capsys.readouterr().out


def test_later_brief_without_ci_refuses(check_env):
    _, fake = check_env
    data = fake.state()
    data["ci"] = {"state": "pending", "statuses": []}
    fake.set(data)
    assert run() == 1


def test_closed_own_document_without_record_refuses(check_env, capsys):
    _, fake = check_env
    document(fake, "0013", "Status: Done | Real use: confirmed")
    assert run() == 1
    assert "0013 is already closed" in capsys.readouterr().err


@pytest.mark.parametrize("reason", ["closeout", "ci", "another"])
def test_anyway_does_not_skip_other_reasons(check_env, reason):
    repo, fake = check_env
    document(fake, "0012", "Status: Building" if reason == "closeout" else "Status: Done")
    if reason == "another":
        document(fake, "0011", "Status: Building | Real use: confirmed")
    if reason == "ci":
        data = fake.state()
        data["ci"] = {"state": "pending", "statuses": [{"state": "pending"}]}
        fake.set(data)
    assert run("0013", "--anyway", "Proceed") == 1
    assert not record(repo).exists()


def test_unneeded_anyway(check_env, capsys):
    repo, _ = check_env
    assert run("0013", "--anyway", "Proceed") == 0
    assert "not needed" in capsys.readouterr().out
    assert "anyway" not in json.loads(record(repo).read_text(encoding="utf-8"))


def test_dropped_pass_no_longer_blocks(check_env):
    _, _fake = check_env
    assert run("0013") == 0
    assert run("0014") == 1
    assert run("0013", "--drop", "No longer planned") == 0
    assert run("0014") == 0


def test_multiple_drops_kept(check_env):
    repo, _ = check_env
    for reason in ("First stop", "Second stop"):
        assert run() == 0
        assert run("0013", "--drop", reason) == 0
    assert run() == 0
    data = json.loads(record(repo).read_text(encoding="utf-8"))
    assert [d["drop_reason"] for d in data["drops"]] == ["First stop", "Second stop"]


def test_damaged_other_record_refuses(check_env, capsys):
    repo, _ = check_env
    path = record(repo, "0010")
    path.parent.mkdir(parents=True)
    path.write_text("bad", encoding="utf-8")
    assert run() == 1
    assert "0010.json" in capsys.readouterr().err


def test_status_reader(check_env):
    _, fake = check_env
    document(fake, "0013", "Status: Stopped | checked by brief 0014's run")
    result = startcheck.read_status("acme/app", "0013")
    assert result.closed and result.line == "Status: Stopped | checked by brief 0014's run"
    assert not result.errors
    document(fake, "0013", "No status")
    assert "Status" in startcheck.read_status("acme/app", "0013").errors[0]
    assert "0010" in startcheck.read_status("acme/app", "0010").errors[0]


def test_box_reader(check_env):
    repo, fake = check_env
    box(fake, checked=False)
    box(fake, checked=True)
    box(fake, prefix="Unnamed")
    box(fake, checked=True, association="NONE")
    result = startcheck.read_real_use_boxes(repo)
    assert [(b["brief"], b["ticked"]) for b in result.boxes] == [("0012", False), ("0012", True)]
    assert len(result.stray) == 2 and not result.errors
    assert all(b["brief"] is None and b["comment"] for b in result.stray)
    (repo / "AGENTS.md").write_text("# App", encoding="utf-8")
    assert "map-issue" in startcheck.read_real_use_boxes(repo).errors[0]


def test_record_reader(check_env):
    repo, fake = check_env
    document(fake, "0012", "Status: Done")
    assert run("0013", "--anyway", "Next run") == 0
    assert run("0013", "--drop", "Wait") == 0
    result = startcheck.read_records(repo)
    saved = result.records[0]
    assert saved["anyway"]["words"] == "Next run" and saved["drop_reason"] == "Wait"
    assert saved["drops"] == [] and not result.errors
    assert run("0013", "--anyway", "Again") == 0
    saved = startcheck.read_records(repo).records[0]
    assert saved["drops"][0]["drop_reason"] == "Wait"
    record(repo, "0010").write_text("bad", encoding="utf-8")
    foreign = dict(saved, project="other/app", brief="0011")
    record(repo, "0011").write_text(json.dumps(foreign), encoding="utf-8")
    result = startcheck.read_records(repo)
    assert len(result.records) == 1
    assert "0010.json" in result.errors[0] and "0011.json" in result.errors[1]


def test_record_listing_denied_refuses(check_env, monkeypatch, capsys):
    repo, _ = check_env
    assert run("0014") == 0
    saved = record(repo, "0014").read_bytes()
    capsys.readouterr()
    folder = record(repo).parent
    scandir = os.scandir

    def deny_listing(path):
        if Path(path) == folder:
            raise PermissionError("directory listing denied")
        return scandir(path)

    monkeypatch.setattr(os, "scandir", deny_listing)
    result = startcheck.read_records(repo)
    assert result.records == []
    assert len(result.errors) == 1
    assert ".sousbot/start-checks" in result.errors[0]
    assert "directory listing denied" in result.errors[0]
    assert run() == 1
    error = capsys.readouterr().err
    assert ".sousbot/start-checks" in error
    assert "directory listing denied" in error
    assert not record(repo).exists()
    assert record(repo, "0014").read_bytes() == saved

