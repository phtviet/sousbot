"""Read-only prerequisite checks, except for a consented plugin install (R2)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from sousbot.init import confirm

FIX = {
    "uv": "winget install --id astral-sh.uv -e" if os.name == "nt" else "pip install uv",
    "gh": "winget install --id GitHub.cli -e" if os.name == "nt" else "brew install gh",
    "codex": "npm install -g @openai/codex",
    "claude": "npm install -g @anthropic-ai/claude-code",
    "sousbot": "uv tool install git+https://github.com/phtviet/sousbot",
}


def command(*args: str) -> subprocess.CompletedProcess:
    try:
        # Resolve npm's .cmd launchers too; CreateProcess does not search PATHEXT.
        executable = shutil.which(args[0])
        if not executable:
            return subprocess.CompletedProcess(args, 1, "", f"{args[0]} not found on PATH")
        return subprocess.run([executable, *args[1:]], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(args, 1, "", str(exc))


def payload(result: subprocess.CompletedProcess):
    if result.returncode:
        return None
    try:
        return json.loads(result.stdout)
    except ValueError:
        return None


def plugin_present() -> bool:
    data = payload(command("claude", "plugin", "list", "--json"))
    return isinstance(data, list) and any(isinstance(p, dict)
        and p.get("id") == "sousbot@phtviet" and p.get("enabled") is True for p in data)


def installed_cli(skip_running: bool = False) -> str | None:
    """The sousbot command on PATH.

    With skip_running (the plugin's uvx command, which passes --plugin-root), ignore
    the running interpreter's own scripts: uvx puts its temporary copy first on PATH,
    and that copy is not an installed CLI. Without it, any sousbot on PATH counts,
    including one installed with pip or in a virtual environment.
    """
    if not skip_running:
        return shutil.which("sousbot")

    def normalized(directory: str) -> str:
        return os.path.normcase(os.path.abspath(directory))

    excluded = {normalized(str(Path(sys.executable).parent)),
                normalized(sysconfig.get_path("scripts"))}
    search_path = os.pathsep.join(directory for directory in os.environ.get("PATH", os.defpath).split(os.pathsep)
                                  if normalized(directory) not in excluded)
    return shutil.which("sousbot", path=search_path)


def version_warnings(plugin_root: Path, cli_executable: str | None) -> int:
    """Compare the PATH command with the plugin manifest, never the running uvx CLI."""
    warnings = 0
    cli_version = None
    if cli_executable:
        result = command(cli_executable, "--version")
        match = re.fullmatch(r"sousbot (\S+)", result.stdout.strip())
        if result.returncode == 0 and match:
            cli_version = match[1]
        else:
            print("Warning: could not read sousbot CLI version (sousbot --version).")
            warnings += 1
    try:
        manifest = json.loads((plugin_root / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        plugin_version = manifest.get("version") if isinstance(manifest, dict) else None
    except (OSError, ValueError):
        plugin_version = None
    if not isinstance(plugin_version, str) or not plugin_version.strip():
        print(f"Warning: could not read sousbot plugin version from {plugin_root / '.claude-plugin/plugin.json'}.")
        warnings += 1
    elif cli_version is not None and cli_version != plugin_version:
        print(f"Warning: sousbot CLI version {cli_version} differs from plugin version {plugin_version}; "
              f'fix: uv tool install --force "{plugin_root}"')
        warnings += 1
    return warnings


def check_setup(plugin_root: Path | None = None) -> int:
    """Exit 1 for missing tools, logins or plugin; versions, auto mode and protection warn."""
    ok = True
    warnings = 0
    cli_executable = installed_cli(skip_running=plugin_root is not None)
    present = {tool: bool(cli_executable if tool == "sousbot" else shutil.which(tool)) for tool in FIX}
    for tool, found in present.items():
        fix = f'uv tool install "{plugin_root}"' if tool == "sousbot" and plugin_root is not None else FIX[tool]
        print(f"{tool}: OK" if found else f"{tool}: missing; fix: {fix}")
        ok = ok and found
    if not present["codex"]:
        print("Do not put the Codex desktop app's own codex.exe folder on PATH; "
              "that folder's name changes with every app update.")
    if plugin_root is not None:
        warnings += version_warnings(plugin_root, cli_executable)
    gh_authenticated = False
    for tool, args, fix in (("gh", ("auth", "status"), "gh auth login"),
                            ("codex", ("login", "status"), "codex login")):
        if present[tool]:
            authenticated = command(tool, *args).returncode == 0
            print(f"{tool} login: OK" if authenticated else f"{tool} login: missing; fix: {fix}")
            ok = ok and authenticated
            if tool == "gh":
                gh_authenticated = authenticated
    if present["claude"]:
        if not plugin_present():
            print("Plugin missing or disabled. Fix: claude plugin marketplace add phtviet/sousbot; claude plugin install sousbot@phtviet")
            if confirm("Install the sousbot Claude Code plugin?"):
                for args in (("marketplace", "add", "phtviet/sousbot"), ("install", "sousbot@phtviet")):
                    result = command("claude", "plugin", *args)
                    if result.returncode:
                        print(f"Plugin install failed: {result.stderr or result.stdout}")
                        break
                ok = plugin_present() and ok
            else:
                ok = False
        help_result = command("claude", "--help")
        auto = help_result.returncode == 0 and re.search(r"\bauto\b", help_result.stdout) is not None
        if auto:
            print("Claude auto mode available; turn on with: claude --permission-mode auto")
        else:
            print("Warning: Claude auto mode unavailable; fix: claude update; then claude --permission-mode auto (requires an eligible account and model)")
            warnings += 1
    protected = None
    if gh_authenticated:
        repo = payload(command("gh", "repo", "view", "--json", "nameWithOwner"))
        slug = repo.get("nameWithOwner") if isinstance(repo, dict) else None
        if isinstance(slug, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
            branch = payload(command("gh", "api", f"repos/{slug}/branches/main"))
            if isinstance(branch, dict) and isinstance(branch.get("protected"), bool):
                # GitHub's branch protected flag covers branch protection and rulesets.
                protected = branch["protected"]
    print("GitHub protects main: " + ("unknown" if protected is None else "yes" if protected else "no"))
    if protected is not True:
        warnings += 1
        if protected is False:
            print("Warning: add an active GitHub ruleset protecting main, or use GitHub Pro for a private repo.")
        else:
            print("Warning: could not check main protection; run in the target GitHub repo with gh authenticated and repository read access.")
    if ok:
        print("sousbot setup: OK" + (f" ({warnings} warning{'s' * (warnings > 1)} above)" if warnings else ""))
    return 0 if ok else 1
