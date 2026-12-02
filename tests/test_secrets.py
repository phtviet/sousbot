"""Secret samples are built from pieces so that this file holds no secret itself."""

import pytest

from sousbot.secrets import SecretHit, scan_diff, scan_line

SAMPLES = {
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "AWS access key id": "AKIA" + "ABCDEFGHIJKLMNOP",
    "GitHub token": "ghp_" + "a1" * 18,
    "GitHub fine-grained token": "github_pat_" + "A1_" * 20,
    "Anthropic API key": "sk-" + "ant-" + "api03-" + "x9" * 12,
    "OpenAI API key": "sk-" + "proj-" + "Ab3" * 12,
    "Slack token": "xox" + "b-1234567890-abcdef",
    "Google API key": "AIza" + "B" * 35,
    "Stripe live key": "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "secret assigned in code": 'API_KEY = "' + "abc123" * 4 + '"',
}


@pytest.mark.parametrize("rule", sorted(SAMPLES))
def test_each_rule_matches_its_sample(rule: str) -> None:
    assert scan_line(f"value: {SAMPLES[rule]}") == rule


@pytest.mark.parametrize(
    "text",
    [
        "token = os.environ['GITHUB_TOKEN']",
        'password = "changeme"',
        'api_key = "' + "x" * 30 + '"',
        "AKIA" + "lowercase1234567",
        "ghp_" + "short",
        "sk-" + "ant",
        "a skeleton key",
    ],
)
def test_near_misses_do_not_match(text: str) -> None:
    assert scan_line(text) is None


def test_scan_diff_reports_added_lines_only() -> None:
    secret = SAMPLES["AWS access key id"]
    diff = "\n".join([
        "diff --git a/config.py b/config.py",
        "--- a/config.py",
        "+++ b/config.py",
        "@@ -3,1 +3,2 @@",
        f"-old = '{secret}'",
        "+fine = 1",
        f"+key = '{secret}'",
        "diff --git a/new.txt b/new.txt",
        "--- /dev/null",
        "+++ b/new.txt",
        "@@ -0,0 +1 @@",
        "+" + SAMPLES["private key"],
    ])
    hits = scan_diff(diff)
    assert hits == [
        SecretHit("config.py", 4, "AWS access key id"),
        SecretHit("new.txt", 1, "private key"),
    ]
    assert hits[0].describe() == "config.py:4 (AWS access key id)"
    assert secret not in hits[0].describe()


def test_added_line_starting_with_plus_plus_is_content(repo) -> None:
    from sousbot import gitops

    key = SAMPLES["AWS access key id"]
    base = gitops.head_sha(repo)
    (repo / "notes.txt").write_text(f"++ {key}\nkey={key}\n", encoding="utf-8")
    gitops.commit_all(repo, "notes")
    hits = scan_diff(gitops.diff_text(repo, base))
    assert [h.describe() for h in hits] == [
        "notes.txt:1 (AWS access key id)",
        "notes.txt:2 (AWS access key id)",
    ]
    assert all(key not in h.describe() for h in hits)


def test_form_feed_cannot_hide_a_secret(repo) -> None:
    from sousbot import gitops

    key = SAMPLES["AWS access key id"]
    base = gitops.head_sha(repo)
    (repo / "conf.py").write_text(f'X = 1 \f API_KEY = "{key}"\nY = "a\u2028b {key}"\n', encoding="utf-8")
    gitops.commit_all(repo, "conf")
    hits = scan_diff(gitops.diff_text(repo, base))
    assert [h.describe() for h in hits] == [
        "conf.py:1 (AWS access key id)",
        "conf.py:2 (AWS access key id)",
    ]


def test_carriage_return_cannot_hide_a_secret(repo) -> None:
    from sousbot import gitops

    key = SAMPLES["AWS access key id"]
    base = gitops.head_sha(repo)
    (repo / "conf.py").write_bytes(f'X = 1\rAPI_KEY = "{key}"\n'.encode())
    gitops.commit_all(repo, "conf")
    hits = scan_diff(gitops.diff_text(repo, base))
    assert [h.describe() for h in hits] == ["conf.py:1 (AWS access key id)"]


def test_gitattributes_cannot_hide_a_file_from_the_scan(repo) -> None:
    from sousbot import gitops

    key = SAMPLES["AWS access key id"]
    (repo / ".gitattributes").write_text("config.py -diff\n", encoding="utf-8")
    gitops.commit_all(repo, "attributes")
    base = gitops.head_sha(repo)
    (repo / "config.py").write_text(f'KEY = "{key}"\n', encoding="utf-8")
    gitops.commit_all(repo, "config")
    hits = scan_diff(gitops.diff_text(repo, base))
    assert [h.describe() for h in hits] == ["config.py:1 (AWS access key id)"]
