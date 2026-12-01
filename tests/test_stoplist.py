from pathlib import Path

import pytest

from sousbot.stoplist import matching_globs, parse_config, read_config, stop_file_matches

SECTION = """# Working on app

## Rules

- stop-files: this line is not in the sousbot section

## sousbot

map-issue: #7

stop-files:
- `hooks/**`
- `docs/briefs/**`
- `AGENTS.md`
- `src/*.cfg`
- `**/secrets.py`

stop-commands:
- `gh release create`
- terraform apply

## Later

- `not/a/stop/file`
"""


def test_parse_config_reads_the_section_only() -> None:
    config = parse_config(SECTION)
    assert config.present
    assert config.map_issue == 7
    assert config.stop_files == [
        "hooks/**",
        "docs/briefs/**",
        "AGENTS.md",
        "src/*.cfg",
        "**/secrets.py",
    ]
    assert config.stop_commands == ["gh release create", "terraform apply"]


def test_empty_lists_and_no_section() -> None:
    config = parse_config("## sousbot\n\nstop-files:\n\nstop-commands:\n")
    assert config.present
    assert config.stop_files == [] and config.stop_commands == []
    assert not parse_config("# Nothing here\n").present


def test_read_config_without_agents_md(tmp_path: Path) -> None:
    assert not read_config(tmp_path).present


def test_read_config_of_this_repo() -> None:
    config = read_config(Path(__file__).resolve().parents[1])
    assert config.present
    assert config.map_issue == 1
    assert "hooks/**" in config.stop_files


GLOBS = ["hooks/**", "docs/briefs/**", "AGENTS.md", "src/*.cfg", "**/secrets.py"]


@pytest.mark.parametrize(
    "path",
    [
        "hooks/hooks.json",
        "hooks/deep/inner/guard.py",
        "docs/briefs/0001-tasks.json",
        "AGENTS.md",
        "./AGENTS.md",
        "src/app.cfg",
        "secrets.py",
        "src/sousbot/secrets.py",
        "hooks\\windows\\path.py",
        "src/../AGENTS.md",
        "src/sousbot/./secrets.py",
        "hooks/x/../guard.py",
        "docs//briefs/0001-tasks.json",
        "agents.md",
        "HOOKS/Guard.py",
        "src/sousbot/SECRETS.py",
    ],
)
def test_globs_match(path: str) -> None:
    assert matching_globs(path, GLOBS)


@pytest.mark.parametrize(
    "path",
    [
        "src/hooks/x.py",
        "docs/brief.md",
        "docs/AGENTS.md",
        "AGENTS.md.bak",
        "src/sub/app.cfg",
        "src/sousbot/secrets_test.py",
        "hooksx/file",
    ],
)
def test_globs_miss(path: str) -> None:
    assert not matching_globs(path, GLOBS)


def test_stop_file_matches_lists_each_path() -> None:
    result = stop_file_matches(["README.md", "hooks/a.py", "AGENTS.md"], GLOBS)
    assert result == {"hooks/a.py": ["hooks/**"], "AGENTS.md": ["AGENTS.md"]}
