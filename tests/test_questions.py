"""Saved question command contract, version 1."""

import copy
import io
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from sousbot import cli


def deny_question_listing(monkeypatch, folder):
    original = os.scandir

    def scandir(path):
        if Path(path) == folder:
            raise PermissionError("questions listing denied")
        return original(path)

    monkeypatch.setattr(os, "scandir", scandir)


def test_reader_missing_folder_is_empty(workspace):
    from sousbot.questions import read_questions

    assert read_questions(workspace) == ([], 0, [], [])


def test_reader_denied_question_listing(workspace, monkeypatch):
    from sousbot.questions import read_questions

    folder = workspace / ".sousbot/questions"
    folder.mkdir(parents=True)
    deny_question_listing(monkeypatch, folder)
    warnings = []
    assert read_questions(workspace, warn=warnings.append) == (
        [], 0, [], [(folder, "questions listing denied")])
    assert len(warnings) == 1
    assert str(folder) in warnings[0] and "questions listing denied" in warnings[0]


@pytest.mark.parametrize("earlier_open", [False, True])
def test_save_denied_question_listing_writes_nothing(workspace, capsys, monkeypatch, earlier_open):
    source(workspace)
    folder = workspace / ".sousbot/questions"
    folder.mkdir(parents=True)
    if earlier_open:
        assert invoke(capsys, "save", "round.json")[0] == 0
        source(workspace, brief="0014")
    (folder / "keep.txt").write_text("Keep this file", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    with monkeypatch.context() as denial:
        deny_question_listing(denial, folder)
        code, out, err = invoke(capsys, "save", "round.json")
        assert code == 1 and out == ""
        assert str(folder) in err and "questions listing denied" in err
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


@pytest.mark.parametrize("args,expected", [
    (("show", "0013-01"), 1),
    (("close", "0013-01#1", "--as", "answered"), 1),
    (("none", "02-review", "--reason", "No question"), 0),
])
def test_commands_name_denied_question_folder(workspace, capsys, monkeypatch, args, expected):
    source(workspace)
    assert invoke(capsys, "save", "round.json")[0] == 0
    folder = workspace / ".sousbot/questions"
    saved = (folder / "0013-01.json").read_bytes()
    deny_question_listing(monkeypatch, folder)
    code, out, err = invoke(capsys, *args)
    assert code == expected and out == ""
    assert str(folder) in err and "questions listing denied" in err
    assert (folder / "0013-01.json").read_bytes() == saved
    if args[0] == "none":
        record = json.loads((folder / "no-question.json").read_text(encoding="utf-8"))
        assert record["checkpoints"][0]["checkpoint"] == "02-review"
        assert record["checkpoints"][0]["reason"] == "No question"


@pytest.fixture
def workspace(tmp_path, monkeypatch, fake_gh):
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SOUSBOT_REPO", "example/project")
    yield tmp_path
    assert fake_gh.calls() == []


def invoke(capsys, *args):
    with pytest.raises(SystemExit) as exc:
        cli.main(["question", *map(str, args)])
    out = capsys.readouterr()
    return exc.value.code, out.out, out.err


def source(root, **changes):
    text = "Café\r\n| Pick | Choice |\r\n| A | B |\r\nSecond\rSolo"
    (root / "text.md").write_bytes(text.encode("utf-8"))
    data = dict(brief="0013", title="Round", text_file="text.md",
                decisions=[dict(number=1, title="Café", options_first=True),
                           dict(number=2, title="Second", options_first=False)],
                answer_in="planner chat", still_open=[], checkpoint="01-round", task="task-a")
    data.update(changes)
    (root / "round.json").write_text(json.dumps(data), encoding="utf-8")
    return data, text.replace("\r\n", "\n")


def records(root):
    return sorted((root / ".sousbot/questions").glob("*.json"))


def test_save_show_exact(workspace, capsys):
    data, text = source(workspace)
    assert invoke(capsys, "save", "round.json") == (0, text, "0013-01\n")
    saved = json.loads(records(workspace)[0].read_text(encoding="utf-8"))
    assert saved["text"] == text
    assert saved["task"] == data["task"]
    assert saved["decisions"][0]["state"] == "open"
    assert saved["project"] == "example/project"
    assert saved["format"] == 1
    assert invoke(capsys, "show", "0013-01") == (0, text, "")
    assert invoke(capsys, "show", "0013-99")[0] == 1


@pytest.mark.parametrize("case,key", [
    ("missing", "title"), ("extra", "surplus"), ("type", "brief"),
    ("repeat", "number"), ("bool-number", "number"), ("title", "title"),
    ("utf8", "UTF-8"), ("empty", "empty"), ("verdict", "Planner verdict"),
    ("slash", "checkpoint"), ("backslash", "checkpoint"),
    ("decisions-type", "decisions"), ("options-type", "options_first"),
    ("still-type", "still_open"), ("brief-form", "brief"),
])
def test_invalid_save_writes_nothing(workspace, capsys, case, key):
    data, _ = source(workspace)
    if case == "missing":
        del data["title"]
    elif case == "extra":
        data["surplus"] = 1
    elif case == "type":
        data["brief"] = 13
    elif case == "repeat":
        data["decisions"][1]["number"] = 1
    elif case == "bool-number":
        data["decisions"][0]["number"] = True
    elif case == "title":
        data["decisions"][0]["title"] = "Absent"
    elif case in ("utf8", "empty", "verdict"):
        (workspace / "text.md").write_bytes({"utf8": b"\xff", "empty": b"",
            "verdict": b"Caf\xc3\xa9\nSecond\n## Planner verdict private"}[case])
    elif case in ("slash", "backslash"):
        data["checkpoint"] = "a/b" if case == "slash" else "a\\b"
    elif case == "decisions-type":
        data["decisions"] = {}
    elif case == "options-type":
        data["decisions"][0]["options_first"] = 1
    elif case == "still-type":
        data["still_open"] = [1]
    elif case == "brief-form":
        data["brief"] = "sample"
    (workspace / "round.json").write_text(json.dumps(data), encoding="utf-8")
    code, out, err = invoke(capsys, "save", "round.json")
    assert code == 1 and out == "" and key in err
    assert records(workspace) == []


def test_open_across_briefs_and_invalid_references(workspace, capsys):
    source(workspace)
    invoke(capsys, "save", "round.json")
    source(workspace, brief="0014")
    code, _, err = invoke(capsys, "save", "round.json")
    assert code == 1
    assert "0013-01#1" in err and "Café" in err and "0013-01#2" in err
    source(workspace, brief="0014", still_open=["0013-01#1", "0013-01#2"])
    assert invoke(capsys, "save", "round.json")[0] == 0
    source(workspace, still_open=["0013-99#1"])
    assert invoke(capsys, "save", "round.json")[0] == 1


@pytest.mark.parametrize("state,options,stored", [
    ("answered", [], "answered"),
    ("put-off", ["--to", "0014"], "put_off"),
    ("withdrawn", ["--reason", "Revised", "--replaced-by", "none"], "withdrawn"),
])
def test_close_preserves_text_and_other_decision(workspace, capsys, state, options, stored):
    source(workspace)
    invoke(capsys, "save", "round.json")
    path = records(workspace)[0]
    before = json.loads(path.read_text(encoding="utf-8"))
    assert invoke(capsys, "close", "0013-01#1", "--as", state, *options, "--note", "Recorded")[0] == 0
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["text"] == before["text"]
    assert after["decisions"][1] == before["decisions"][1]
    assert after["decisions"][0]["state"] == stored
    assert after["decisions"][0]["closed_by"] == "planner"
    assert after["decisions"][0]["note"] == "Recorded"
    assert invoke(capsys, "close", "0013-01#1", "--as", "answered")[0] == (0 if state == "put-off" else 1)
    source(workspace, still_open=["0013-01#1", "0013-01#2"])
    assert invoke(capsys, "save", "round.json")[0] == 1


@pytest.mark.parametrize("state,options", [
    ("answered", ["--to", "0014"]), ("answered", ["--reason", "Unused"]),
    ("answered", ["--replaced-by", "none"]), ("put-off", []),
    ("put-off", ["--to", "sample"]), ("put-off", ["--to", "0014", "--reason", "Unused"]),
    ("withdrawn", []), ("withdrawn", ["--reason", "Why"]),
    ("withdrawn", ["--replaced-by", "none"]),
    ("withdrawn", ["--reason", "Why", "--replaced-by", "sample"]),
    ("withdrawn", ["--reason", "Why", "--replaced-by", "none", "--to", "0014"]),
])
def test_close_options_refused_without_changes(workspace, capsys, state, options):
    source(workspace)
    invoke(capsys, "save", "round.json")
    before = records(workspace)[0].read_bytes()
    assert invoke(capsys, "close", "0013-01#1", "--as", state, *options)[0] == 1
    assert records(workspace)[0].read_bytes() == before


@pytest.mark.parametrize("args", [
    ["show", "sample"], ["close", "sample", "--as", "answered"],
    ["none", "sample", "--reason", "sample"],
])
def test_sample_parses_but_execution_refuses(workspace, capsys, args):
    cli.build_parser().parse_args(["question", *args])
    assert invoke(capsys, *args)[0] == 1


def test_none_reader_and_foreign_damaged_warnings(workspace, capsys):
    from sousbot.questions import read_questions

    source(workspace)
    invoke(capsys, "save", "round.json")
    folder = workspace / ".sousbot/questions"
    foreign = json.loads((folder / "0013-01.json").read_text(encoding="utf-8"))
    foreign.update(id="0014-01", brief="0014", project="example/other")
    foreign_path = folder / "0014-01.json"
    foreign_path.write_text(json.dumps(foreign), encoding="utf-8")
    damaged = folder / "0015-01.json"
    damaged.write_text("{", encoding="utf-8")
    before = foreign_path.read_bytes(), damaged.read_bytes()
    assert invoke(capsys, "none", "02-review", "--reason", "No decision")[0] == 0
    none = json.loads((folder / "no-question.json").read_text(encoding="utf-8"))
    assert none["checkpoints"][0]["checkpoint"] == "02-review"
    assert none["checkpoints"][0]["reason"] == "No decision"
    assert none["checkpoints"][0]["at"].endswith("Z")
    rounds, others, checkpoints, errors = read_questions(workspace)
    assert len(rounds) == 1 and others == 1 and checkpoints == ["02-review"]
    assert any(str(path).endswith("0015-01.json") and reason for path, reason in errors)
    for args in [("show", "0014-01"), ("close", "0014-01#1", "--as", "answered"),
                 ("save", "round.json"), ("none", "03-review", "--reason", "No decision")]:
        _, _, err = invoke(capsys, *args)
        assert "0014-01.json" in err and "0015-01.json" in err
    assert before == (foreign_path.read_bytes(), damaged.read_bytes())
    (folder / "no-question.json").write_text("[]", encoding="utf-8")
    assert invoke(capsys, "none", "04-review", "--reason", "No decision")[0] == 1
    assert (folder / "no-question.json").read_text(encoding="utf-8") == "[]"


def test_concurrent_save_stale_lock_and_atomic_visibility(workspace):
    source(workspace)
    folder = workspace / ".sousbot/questions"
    folder.mkdir(parents=True)
    lock = folder / "questions.lock"
    lock.write_text("crashed", encoding="utf-8")
    os.utime(lock, (time.time() - 120, time.time() - 120))

    def save():
        return subprocess.run([sys.executable, "-m", "sousbot", "question", "save", "round.json"],
                              capture_output=True, encoding="utf-8", cwd=workspace)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(save), pool.submit(save)]
        while not all(f.done() for f in pending):
            for path in records(workspace):
                assert json.loads(path.read_text(encoding="utf-8"))["text"]
            time.sleep(0.005)
        results = [f.result() for f in pending]
    assert sorted(r.returncode for r in results) == [0, 1]
    refused = next(r for r in results if r.returncode)
    assert "0013-01#1" in refused.stderr and "Café" in refused.stderr
    source(workspace, still_open=["0013-01#1", "0013-01#2"])
    result = save()
    assert result.returncode == 0 and result.stderr == "0013-02\n"
    assert len(records(workspace)) == 2 and not lock.exists()


def test_damaged_file_reserves_number(workspace, capsys):
    source(workspace)
    folder = workspace / ".sousbot/questions"
    folder.mkdir(parents=True)
    (folder / "0013-01.json").write_text("broken", encoding="utf-8")
    assert invoke(capsys, "save", "round.json")[0] == 0
    assert (folder / "0013-01.json").read_text(encoding="utf-8") == "broken"
    assert (folder / "0013-02.json").exists()


def test_optional_keys(workspace, capsys):
    data, _ = source(workspace)
    minimal = copy.deepcopy(data)
    del minimal["task"], minimal["checkpoint"]
    (workspace / "round.json").write_text(json.dumps(minimal), encoding="utf-8")
    assert invoke(capsys, "save", "round.json")[0] == 0


def test_output_bytes_do_not_translate_newlines(workspace, monkeypatch):
    _, text = source(workspace)
    with io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\r\n") as stdout:
        with io.TextIOWrapper(io.BytesIO(), encoding="utf-8") as stderr:
            monkeypatch.setattr(sys, "stdout", stdout)
            monkeypatch.setattr(sys, "stderr", stderr)
            for args in (["save", "round.json"], ["show", "0013-01"]):
                stdout.seek(0)
                stdout.truncate(0)
                with pytest.raises(SystemExit) as exc:
                    cli.main(["question", *args])
                assert exc.value.code == 0
                stdout.flush()
                assert stdout.buffer.getvalue() == text.encode("utf-8")


def test_readback_failure_removes_new_round(workspace, capsys, monkeypatch):
    from sousbot import state

    source(workspace)
    write = state.atomic_write_json

    def corrupt(path, data):
        write(path, dict(data, text="Changed"))

    monkeypatch.setattr(state, "atomic_write_json", corrupt)
    code, out, err = invoke(capsys, "save", "round.json")
    assert code == 1 and out == "" and "read-back" in err
    assert records(workspace) == []


def test_all_mutations_hold_existing_lock_from_first_read(workspace, capsys, monkeypatch):
    from contextlib import contextmanager

    from sousbot import questions, state

    source(workspace)
    active = False
    locks = []
    lock = state.RunStore._lock
    read = questions._json
    write = state.atomic_write_json

    @contextmanager
    def checked_lock(self, lock_path=None, timeout_s=30):
        nonlocal active
        assert lock_path.parent == workspace / ".sousbot/questions"
        with lock(self, lock_path=lock_path, timeout_s=timeout_s):
            active = True
            locks.append(lock_path)
            try:
                yield
            finally:
                active = False

    def checked_read(path):
        assert active
        return read(path)

    def checked_write(path, data):
        assert active
        return write(path, data)

    monkeypatch.setattr(state.RunStore, "_lock", checked_lock)
    monkeypatch.setattr(questions, "_json", checked_read)
    monkeypatch.setattr(state, "atomic_write_json", checked_write)
    for args in [("save", "round.json"), ("close", "0013-01#1", "--as", "answered"),
                 ("none", "02-review", "--reason", "No question")]:
        assert invoke(capsys, *args)[0] == 0
    assert len(locks) == 3 and len(set(locks)) == 1


def test_none_foreign_file_is_not_changed(workspace, capsys):
    source(workspace)
    invoke(capsys, "none", "01-review", "--reason", "No question")
    path = workspace / ".sousbot/questions/no-question.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["project"] = "example/other"
    path.write_text(json.dumps(data), encoding="utf-8")
    before = path.read_bytes()
    code, out, err = invoke(capsys, "none", "02-review", "--reason", "No question")
    assert code == 1 and not out and "no-question.json" in err and "another project" in err
    assert path.read_bytes() == before


def test_question_commands_write_only_questions_folder(workspace, capsys):
    from sousbot.questions import read_questions

    source(workspace)

    def outside():
        return {p.relative_to(workspace): p.read_bytes() for p in workspace.rglob("*")
                if p.is_file() and ".sousbot/questions" not in p.relative_to(workspace).as_posix()}

    before = outside()
    for args in [("save", "round.json"), ("show", "0013-01"),
                 ("close", "0013-01#1", "--as", "answered"),
                 ("none", "02-review", "--reason", "No question")]:
        assert invoke(capsys, *args)[0] == 0
        assert outside() == before
    saved = {p.name: p.read_bytes() for p in records(workspace)}
    read_questions(workspace)
    assert saved == {p.name: p.read_bytes() for p in records(workspace)}


def test_project_lookup_error_is_a_refusal(workspace, capsys, monkeypatch):
    from sousbot import github

    def fail(root):
        raise github.GitHubError("origin is not a GitHub repository")

    monkeypatch.setattr(github, "repo_slug", fail)
    code, out, err = invoke(capsys, "show", "0013-01")
    assert code == 1 and not out and "origin" in err


@pytest.mark.parametrize("separator", ["\r", "\u2028"])
def test_verdict_after_other_line_separator_is_refused(workspace, capsys, separator):
    source(workspace)
    (workspace / "text.md").write_text(
        f"Café\nSecond{separator}## Planner verdict private", encoding="utf-8")
    code, out, err = invoke(capsys, "save", "round.json")
    assert code == 1 and not out and "Planner verdict" in err
    assert records(workspace) == []
