import json
import subprocess
from pathlib import Path

import pytest

from conftest import git
from sousbot import github
from sousbot.github import GitHubError


def test_main_content_reads(fake_gh):
    fake_gh.set({"contents": {"docs/briefs/0001-test.md": "Status: Done\nCaf\u00e9\n"},
                 "main_sha": "current-head"})
    assert github.main_file("acme/app", "docs/briefs/0001-test.md") == "Status: Done\nCaf\u00e9\n"
    assert github.main_folder("acme/app", "docs/briefs") == [
        {"name": "0001-test.md", "path": "docs/briefs/0001-test.md", "type": "file"}]
    assert github.main_commit("acme/app") == "current-head"
    assert all(c["method"] == "GET" for c in fake_gh.calls())
    assert all(c["fields"] == {"ref": "main"} for c in fake_gh.calls()[:2])


@pytest.mark.parametrize("helper", [github.main_file, github.main_folder])
def test_main_content_only_404_is_absent(monkeypatch, helper):
    def missing(*args, **kwargs):
        raise GitHubError("HTTP 404")
    monkeypatch.setattr(github, "gh_api", missing)
    assert helper("acme/app", "missing") is None

    def forbidden(*args, **kwargs):
        raise GitHubError("HTTP 403")
    monkeypatch.setattr(github, "gh_api", forbidden)
    with pytest.raises(GitHubError, match="403"):
        helper("acme/app", "missing")


@pytest.mark.parametrize("helper,data", [(github.main_file, {}),
    (github.main_file, None), (github.main_folder, None),
    (github.main_file, {"encoding": "base64", "content": None}),
    (github.main_file, {"encoding": "base64", "content": "%%%"}),
    (github.main_file, {"encoding": "base64", "content": "/w=="}),
    (github.main_folder, {}), (github.main_folder, [{}]), (github.main_commit, {})])
def test_main_helpers_reject_unreadable_answers(monkeypatch, helper, data):
    monkeypatch.setattr(github, "gh_api", lambda *args, **kwargs: data)
    with pytest.raises(GitHubError):
        helper("acme/app", "path") if helper != github.main_commit else helper("acme/app")


@pytest.mark.parametrize("home", [r"C:\Users\worker.test", "/home/worker.test"])
def test_gh_api_removes_home_from_json_payload(monkeypatch, home) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path(home)))
    monkeypatch.setattr(github, "_gh", lambda: "gh")
    forward = home.replace("\\", "/")
    backward = forward.replace("/", "\\")
    doubled = backward.replace("\\", "\\\\")
    payload = {
        "body": f"Files: {backward}\\repo and {forward}/repo",
        "nested": [{"text": f"{forward.upper()}/repo {doubled}\\\\repo"}],
        "boundaries": [home, f'"{home}"', f"'{home}'", f"{home} \t{home}\n"],
        "unchanged": [f"{home}extra/repo", f"{home}.backup", "ordinary text", 7, False, None],
        home: "path in a key",
    }
    written = []

    def run(command, **kwargs):
        input_path = Path(command[command.index("--input") + 1])
        written.append(json.loads(input_path.read_text(encoding="utf-8")))
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    monkeypatch.setattr(github.subprocess, "run", run)
    github.gh_api("repos/example/app/issues/1/comments", method="POST", payload=payload)
    assert written == [{
        "body": "Files: ~\\repo and ~/repo",
        "nested": [{"text": "~/repo ~\\\\repo"}],
        "boundaries": ["~", '"~"', "'~'", "~ \t~\n"],
        "unchanged": payload["unchanged"],
        "~": "path in a key",
    }]
    assert payload["boundaries"][0] == home, "the caller's payload is not changed"


def test_task_pr_state(fake_gh) -> None:
    assert github.task_pr_state("acme/app", "task/0001-a") == ("none", None)
    fake_gh.add_pr("task/0001-a", state="closed")
    assert github.task_pr_state("acme/app", "task/0001-a")[0] == "none"
    number = fake_gh.add_pr("task/0001-a")
    state, pr = github.task_pr_state("acme/app", "task/0001-a")
    assert state == "open" and pr.number == number
    fake_gh.add_pr("task/0001-a", state="closed", merged=True)
    assert github.task_pr_state("acme/app", "task/0001-a")[0] == "merged"
    assert github.task_pr_state("acme/app", "task/0001-b") == ("none", None)
    call = fake_gh.calls()[0]
    assert call["method"] == "GET" and call["path"] == "repos/acme/app/pulls"
    assert call["fields"] == {"head": "acme:task/0001-a", "state": "all", "per_page": "100"}


@pytest.mark.parametrize("base, expected", [("other", "none"), ("main", "merged")])
def test_task_pr_state_merged_base(fake_gh, base, expected) -> None:
    number = fake_gh.add_pr("task/0001-a", state="closed", merged=True, base=base)
    state, pr = github.task_pr_state("acme/app", "task/0001-a")
    assert state == expected
    if expected == "merged":
        assert pr.number == number and pr.base == "main"
    else:
        assert pr is None


def test_task_pr_state_ignores_other_merge_with_open_main_pr(fake_gh) -> None:
    fake_gh.add_pr("task/0001-a", state="closed", merged=True, base="other")
    number = fake_gh.add_pr("task/0001-a", base="main")
    state, pr = github.task_pr_state("acme/app", "task/0001-a")
    assert state == "open" and pr.number == number
    merged_number = fake_gh.add_pr("task/0001-a", state="closed", merged=True, base="main")
    state, pr = github.task_pr_state("acme/app", "task/0001-a")
    assert state == "merged" and pr.number == merged_number


def test_create_pr_and_comment(fake_gh) -> None:
    body = 'Line with "quotes", & ampersand | pipe ^ caret %PATH% and <angle>.\nSecond line.'
    pr = github.create_pr("acme/app", head="task/0001-a", base="main", title="t: a & b", body=body)
    assert pr.number == 1 and pr.state == "open" and not pr.merged
    assert pr.url == "https://github.com/acme/app/pull/1"
    stored = fake_gh.state()["pulls"][0]
    assert stored["body"] == body and stored["title"] == "t: a & b"
    comment_id = github.comment("acme/app", 1, body)
    assert comment_id >= 1000
    assert fake_gh.state()["comments"]["1"][0]["body"] == body
    assert github.get_pr("acme/app", 1).head == "task/0001-a"
    assert [call["include"] for call in fake_gh.calls()] == [True, False, False]


def test_transient_failures_are_retried(fake_gh) -> None:
    state = fake_gh.state()
    state["fail"] = [{"method": "GET", "path": "pulls", "times": 2, "message": "HTTP 502: Bad Gateway"}]
    fake_gh.set(state)
    assert github.task_pr_state("acme/app", "task/0001-a") == ("none", None)
    assert len(fake_gh.calls()) == 3


def test_update_pr_body_uses_patch_with_json_input(fake_gh, monkeypatch) -> None:
    from pathlib import Path
    import json

    number = fake_gh.add_pr("task/0001-a")
    body = 'Fix "quotes", & pipes | and Unicode: café.\nSecond line.'
    original = github.subprocess.run
    commands = []

    def capture(command, **kwargs):
        commands.append(command)
        assert command[1:5] == ["api", "-X", "PATCH", f"repos/acme/app/pulls/{number}"]
        assert len(command) == 7 and command[5] == "--input"
        assert json.loads(Path(command[6]).read_text(encoding="utf-8")) == {"body": body}
        return original(command, **kwargs)

    monkeypatch.setattr(github.subprocess, "run", capture)
    github.update_pr_body("acme/app", number, body)
    assert len(commands) == 1
    assert fake_gh.state()["pulls"][0]["body"] == body
    assert fake_gh.state()["pulls"][0]["title"] == "task/0001-a"


def test_persistent_failure_raises(fake_gh) -> None:
    state = fake_gh.state()
    state["fail"] = [{"path": "pulls", "times": 9, "message": "connection reset"}]
    fake_gh.set(state)
    with pytest.raises(GitHubError, match="connection reset"):
        github.prs_for_branch("acme/app", "task/0001-a")
    assert len(fake_gh.calls()) == github.RETRIES


def test_client_errors_are_not_retried(fake_gh) -> None:
    with pytest.raises(GitHubError, match="HTTP 404"):
        github.get_pr("acme/app", 99)
    assert len(fake_gh.calls()) == 1


@pytest.mark.parametrize("message, expected", [
    ("HTTP 404: Not Found", True),
    ("HTTP 401: Bad credentials", True),
    ("HTTP 403: Forbidden", True),
    ("HTTP 422: Validation Failed", True),
    ("HTTP 429: Too Many Requests", False),
    ("HTTP 403: API rate limit exceeded", False),
    ("HTTP 403: Secondary RATE LIMIT exceeded", False),
    ("HTTP 502: Bad Gateway", False),
    ("connection reset", False),
])
def test_client_error_classification(message, expected):
    assert github._is_client_error(message) is expected


@pytest.mark.parametrize("message", [
    "HTTP 429: Too Many Requests",
    "HTTP 403: API rate limit exceeded",
])
def test_rate_limited_reads_are_retried(fake_gh, message):
    state = fake_gh.state()
    state["fail"] = [{"method": "GET", "path": "pulls", "times": 1, "message": message}]
    fake_gh.set(state)
    assert github.task_pr_state("owner/repo", "task/0001-a") == ("none", None)
    assert len(fake_gh.calls()) == 2


def test_missing_gh(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(GitHubError, match="gh not found"):
        github.get_pr("acme/app", 1)


@pytest.mark.parametrize(
    ("url", "slug"),
    [
        ("https://github.com/phtviet/sousbot.git", "phtviet/sousbot"),
        ("https://github.com/phtviet/sousbot", "phtviet/sousbot"),
        ("git@github.com:phtviet/sousbot.git", "phtviet/sousbot"),
        ("ssh://git@github.com/phtviet/sousbot.git\n", "phtviet/sousbot"),
        ("/tmp/local/remote.git", None),
    ],
)
def test_parse_slug(url: str, slug) -> None:
    assert github.parse_slug(url) == slug


def test_repo_slug_from_origin(repo, monkeypatch) -> None:
    monkeypatch.delenv("SOUSBOT_REPO", raising=False)
    git(repo, "remote", "add", "origin", "https://github.com/acme/widget.git")
    assert github.repo_slug(repo) == "acme/widget"
    monkeypatch.setenv("SOUSBOT_REPO", "other/name")
    assert github.repo_slug(repo) == "other/name"


def test_writes_are_not_resent(fake_gh) -> None:
    state = fake_gh.state()
    state["fail"] = [{"method": "POST", "path": "comments", "times": 1, "message": "connection reset"}]
    fake_gh.set(state)
    with pytest.raises(GitHubError, match="connection reset"):
        github.comment("acme/app", 1, "hello")
    assert len([c for c in fake_gh.calls() if c["method"] == "POST"]) == 1


def test_create_pr_whose_answer_was_lost_is_found(fake_gh) -> None:
    number = fake_gh.add_pr("task/0001-a")  # GitHub created it...
    state = fake_gh.state()
    state["fail"] = [{"method": "POST", "path": "pulls", "times": 1, "message": "connection reset"}]
    fake_gh.set(state)  # ...but the answer never arrived
    pr = github.create_pr("acme/app", head="task/0001-a", base="main", title="t", body="b")
    assert pr.number == number and pr.state == "open"


def test_create_pr_failure_without_a_pr_raises(fake_gh, monkeypatch) -> None:
    state = fake_gh.state()
    state["fail"] = [{"method": "POST", "path": "pulls", "times": 2, "message": "connection reset"}]
    fake_gh.set(state)
    pauses = []
    monkeypatch.setattr(github, "sleep", pauses.append)
    with pytest.raises(GitHubError):
        github.create_pr("acme/app", head="task/0001-a", base="main", title="t", body="b")
    assert pauses == [60]


def test_gh_api_ends_by_its_deadline(monkeypatch) -> None:
    import subprocess
    import time

    monkeypatch.setattr(github, "_gh", lambda: "gh")
    timeouts = []

    def hang(command, **kwargs):
        timeouts.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(github.subprocess, "run", hang)
    with pytest.raises(GitHubError, match="timed out"):
        github.gh_api("repos/acme/app/issues/1/comments", deadline=time.monotonic() + 5)
    assert len(timeouts) == 1 and 0 < timeouts[0] <= 5, "a read that timed out is not retried"
    with pytest.raises(GitHubError, match="no time left"):
        github.gh_api("repos/acme/app/issues/1/comments", deadline=time.monotonic() - 1)
    assert len(timeouts) == 1, "gh is not started once the deadline has passed"


@pytest.mark.parametrize("message", ["HTTP 404: Not Found", "HTTP 422: Reference does not exist"])
def test_delete_branch_treats_a_missing_branch_as_deleted(fake_gh, message):
    state = fake_gh.state()
    state["fail"] = [{"method": "DELETE", "path": "git/refs", "times": 1, "message": message}]
    fake_gh.set(state)
    github.delete_branch("acme/app", "task/0001-a")


def test_delete_branch_raises_on_other_422(fake_gh):
    state = fake_gh.state()
    state["fail"] = [{"method": "DELETE", "path": "git/refs", "times": 1, "message": "HTTP 422: Validation Failed"}]
    fake_gh.set(state)
    with pytest.raises(GitHubError, match="Validation Failed"):
        github.delete_branch("acme/app", "task/0001-a")


# Brief 0012 comment metadata regression, version 1.
def test_post_comment_returns_github_metadata(fake_gh):
    data = fake_gh.state()
    data.update(comment_created_at="2026-12-21T01:00:00Z", comment_author="runner")
    fake_gh.set(data)
    answer = github.post_comment("acme/app", 1, "@codex review")
    assert answer == fake_gh.state()["comments"]["1"][0]
    assert answer["created_at"] == "2026-12-21T01:00:00Z"
    assert answer["user"]["login"] == "runner"


# Brief 0012 PR retry regression tests, version 1.
@pytest.mark.parametrize("output,status,exit_code,error", [
    ("HTTP/2.0 502 Bad Gateway\n\n", 502, 1, "gateway broke"),
    ("unexpected end of JSON input", "unknown", 1, "unexpected end of JSON input"),
    ("HTTP/2.0 201 Created\nContent-Type: application/json\n{}", 201, 0, "headers"),
    ("HTTP/2.0 201 Created\n\nnot JSON", 201, 0, "JSON"),
    ("no status\n\nnot JSON", "unknown", 0, "JSON"),
])
def test_pr_retry_records_failure_before_lookup(fake_gh, monkeypatch, output, status, exit_code, error):
    data = fake_gh.state()
    data["fail"] = [{"method": "POST", "path": "pulls", "times": 1,
                     "stdout": output, "exit_code": exit_code, "message": error}]
    if status == "unknown" and exit_code == 1:
        data["fail"][0]["stderr"] = ""
    fake_gh.set(data)
    failures, pauses = [], []

    def failed(attempt, status, error):
        assert [c["method"] for c in fake_gh.calls()] == ["POST"]
        failures.append((attempt, status, error))

    monkeypatch.setattr(github, "sleep", pauses.append)
    pr = github.create_pr("acme/app", head="task/a", base="main", title="test", body="",
                          on_failure=failed)
    assert pr.number == 1 and len(fake_gh.state()["pulls"]) == 1
    assert pauses == [60]
    assert len(failures) == 1 and failures[0][:2] == (1, status)
    assert error in failures[0][2]
    assert [c["method"] for c in fake_gh.calls()] == ["POST", "GET", "POST"]
    assert [c["include"] for c in fake_gh.calls()] == [True, False, True]


def test_pr_lost_answer_is_adopted_without_retry(fake_gh, monkeypatch):
    data = fake_gh.state()
    data["pr_answer_lost"] = True
    fake_gh.set(data)
    failures, pauses = [], []
    monkeypatch.setattr(github, "sleep", pauses.append)
    pr = github.create_pr("acme/app", head="task/a", base="main", title="test", body="",
                          on_failure=lambda *args: failures.append(args))
    assert pr.number == 1 and len(fake_gh.state()["pulls"]) == 1
    assert len(failures) == 1 and "connection reset after creation" in failures[0][2]
    assert [c["method"] for c in fake_gh.calls()] == ["POST", "GET"]
    assert pauses == []


@pytest.mark.parametrize("malformed", [False, "body", "headers"])
def test_pr_two_failures_raise_both_errors(fake_gh, monkeypatch, malformed):
    rules = []
    for message in ("first failure", "second failure"):
        output = "HTTP/2.0 201 Created" + ("\n\n" if malformed == "body" else "\n") + message
        rules.append({"method": "POST", "path": "pulls", "times": 1, "message": message,
                      "stdout": output if malformed else "",
                      "exit_code": 0 if malformed else 1})
    data = fake_gh.state()
    data["fail"] = rules
    fake_gh.set(data)
    failures, pauses = [], []
    monkeypatch.setattr(github, "sleep", pauses.append)
    with pytest.raises(GitHubError) as raised:
        github.create_pr("acme/app", head="task/a", base="main", title="test", body="",
                         on_failure=lambda *args: failures.append(args))
    assert len(failures) == 2 and [f[0] for f in failures] == [1, 2]
    for _, _, error in failures:
        assert error in str(raised.value)
    if not malformed:
        assert "first failure" in str(raised.value) and "second failure" in str(raised.value)
    assert [c["method"] for c in fake_gh.calls()] == ["POST", "GET", "POST", "GET"]
    assert pauses == [60]


def test_pr_lookup_failure_records_post_and_never_reposts(fake_gh, monkeypatch):
    data = fake_gh.state()
    data["fail"] = [
        {"method": "POST", "path": "pulls", "times": 1, "message": "POST failed"},
        {"method": "GET", "path": "pulls", "times": 1, "message": "HTTP 403: lookup failed"},
    ]
    fake_gh.set(data)
    failures, pauses = [], []
    monkeypatch.setattr(github, "sleep", pauses.append)
    with pytest.raises(GitHubError, match="lookup failed"):
        github.create_pr("acme/app", head="task/a", base="main", title="test", body="",
                         on_failure=lambda *args: failures.append(args))
    assert len(failures) == 1 and "POST failed" in failures[0][2]
    assert [c["method"] for c in fake_gh.calls()] == ["POST", "GET"]
    assert pauses == []


def test_open_main_prs_all_pages_and_head_repo(fake_gh):
    """Open PR reader contract, version 1."""
    pulls = [dict(number=n, state="open", head={"ref": "plan", "repo": {"full_name": "fork/app"}},
                  base={"ref": "main"}) for n in range(1, 103)]
    pulls.extend([dict(number=103, state="closed", head={"ref": "closed"}, base={"ref": "main"}),
                  dict(number=104, state="open", head={"ref": "other"}, base={"ref": "develop"})])
    fake_gh.set({"pulls": pulls})
    before = fake_gh.state_path.read_bytes()
    found = github.open_main_prs("acme/app")
    assert len(found) == 102
    assert found[-1]["head"]["repo"]["full_name"] == "fork/app"
    assert fake_gh.state_path.read_bytes() == before
    calls = fake_gh.calls()
    assert all(c["method"] == "GET" for c in calls)
    assert [c["fields"]["page"] for c in calls] == ["1", "2"]


@pytest.mark.parametrize("payload", [None, {}, [None]])
def test_open_main_prs_refuses_bad_response(monkeypatch, payload):
    monkeypatch.setattr(github, "gh_api", lambda *a, **k: payload)
    with pytest.raises(GitHubError, match="expected a list"):
        github.open_main_prs("acme/app")
