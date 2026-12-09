"""Offline checks for the installable plugin and its planning contracts."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def frontmatter(text):
    assert text.startswith("---\n")
    header, body = text[4:].split("\n---\n", 1)
    return dict(line.split(": ", 1) for line in header.splitlines()), body


def test_marketplace_resolves_local_plugin():
    marketplace = json.loads(read(".claude-plugin/marketplace.json"))
    assert marketplace["name"] == "phtviet"
    assert marketplace["owner"]["name"]
    assert len(marketplace["plugins"]) == 1
    entry = marketplace["plugins"][0]
    assert entry["name"] == "sousbot"
    assert entry["source"] == "./"
    assert (ROOT / entry["source"] / ".claude-plugin/plugin.json").is_file()


def test_manifest_paths_version_and_default_hooks():
    plugin = json.loads(read(".claude-plugin/plugin.json"))
    assert plugin["name"] == "sousbot"
    assert plugin["description"]
    project = tomllib.loads(read("pyproject.toml"))["project"]
    assert plugin["version"] == project["version"]
    locked = tomllib.loads(read("uv.lock"))["package"]
    assert next(p for p in locked if p["name"] == "sousbot")["version"] == project["version"]
    for key, expected in [("commands", "commands"), ("skills", "skills")]:
        assert plugin[key].startswith("./")
        assert (ROOT / plugin[key]).resolve() == ROOT / expected
        assert (ROOT / plugin[key]).is_dir()
    # Claude loads this conventional location automatically. Declaring it again
    # in plugin.json would register the same guards twice.
    assert "hooks" not in plugin
    hooks = json.loads(read("hooks/hooks.json"))["hooks"]["PreToolUse"]
    assert len(hooks) == 1
    assert hooks[0]["matcher"] == "Bash|PowerShell"
    assert len(hooks[0]["hooks"]) == 3
    assert {h["command"] for h in hooks[0]["hooks"]} == {
        f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" sousbot hook {name}'
        for name in ("protected-push", "secrets", "stop-commands")
    }


def test_setup_delegates_to_cli_without_installing():
    metadata, body = frontmatter(read("commands/setup.md"))
    assert metadata["description"]
    assert "sousbot setup" in body
    assert 'uvx --from "${CLAUDE_PLUGIN_ROOT}" sousbot setup --plugin-root "${CLAUDE_PLUGIN_ROOT}"' in body
    assert "exit code" in body.lower()
    assert "ask" in body.lower()
    assert "sousbot init" not in body
    assert "permission-mode" not in body


@pytest.mark.parametrize("name", ["interview", "to-brief", "to-tasks"])
def test_skills_are_discoverable_and_short(name):
    text = read(f"skills/{name}/SKILL.md")
    metadata, body = frontmatter(text)
    assert metadata["name"] == name
    assert metadata["description"]
    assert len(text.splitlines()) < 150
    assert body.strip()


def test_interview_decisions_and_real_use():
    _, body = frontmatter(read("skills/interview/SKILL.md"))
    for requirement in ["request", "existing files", "round", "BUSINESS", "TECHNICAL",
                        "recommended answer", "no decision", "Real-use check"]:
        assert requirement in body
    assert "BUSINESS" in next(line for line in body.splitlines() if "Real-use check" in line)


def test_brief_template_matches_contract_sections():
    body = read("skills/to-brief/SKILL.md")
    for heading in ["## Owner summary", "### Problem", "### Outcome", "### Real-use check",
                    "### Serious harm", "### Owner decisions", "### Not in scope",
                    "### Open questions for the owner", "## Contract", "### Required behavior",
                    "### Chosen design", "### Constraints for the future", "### Tests", "### Tasks"]:
        assert heading in body
    assert "Status: Planned | Target version:" in body
    assert "approve" in body.lower()


def test_tasks_example_passes_real_checker_and_instructions_require_it(tmp_path):
    body = read("skills/to-tasks/SKILL.md")
    assert "approved brief" in body
    assert "sousbot tasks check docs/briefs/NNNN-tasks.json" in body
    for requirement in ["stop-files", "stop-commands", "wide_reason", "approval", "exit 0"]:
        assert requirement in body
    example = json.loads(re.search(r"```json\n(.*?)\n```", body, re.S).group(1))
    assert example["brief"] == "docs/briefs/NNNN-name.md"
    assert example["worker_run_budget"] == 4 * len(example["tasks"])
    tasks_file = tmp_path / "0002-tasks.json"
    tasks_file.write_text(json.dumps(example), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("## sousbot\nstop-files:\nstop-commands:\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "sousbot", "tasks", "check", str(tasks_file)],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 tasks OK" in result.stdout


def test_run_loads_planner_with_brief_argument():
    metadata, body = frontmatter(read("commands/run.md"))
    assert metadata["description"]
    assert "$ARGUMENTS" in body
    assert "planner" in body and "high effort" in body and "auto mode" in body


def test_to_tasks_shows_size_warning_and_suggests_a_cut_point():
    body = read("skills/to-tasks/SKILL.md")
    assert "warning: N tasks (more than 6); consider splitting into two briefs with real use in between" in body
    for requirement in ["Show the warning", "suggest a cut point", "two briefs", "real use in between"]:
        assert requirement in body


def test_planner_loop_and_closeout_contract():
    text = read("skills/planner/SKILL.md")
    metadata, body = frontmatter(text)
    assert metadata["name"] == "planner"
    assert len(text.splitlines()) < 150
    assert "one-task" not in body and "runner list" not in body
    for requirement in ["to-tasks", "explicit approval", "PR", "merged",
                        "sousbot task start", "sousbot task wait", "--timeout 540 --json",
                        "running", "never end your turn", "needs_planner",
                        "sousbot task decide", "stopped", "failed", "high effort", "auto mode",
                        "never edits code", "sousbot closeout", "duplicates",
                        "hands-on minutes", "VISION", "AGENTS.md", "owner approval",
                        "in real use?", "skip reason"]:
        assert requirement in body
