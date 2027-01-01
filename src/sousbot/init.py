"""Conservative, repeatable repository setup (R3)."""

from __future__ import annotations

import difflib
import os
import re
from pathlib import Path

from sousbot.gitops import git
from sousbot.stoplist import parse_config

DEFAULT_STOP_FILES = (
    "AGENTS.md", "VISION.md", ".claude/settings.json", ".githooks/**",
    "docs/briefs/**", "docs/decisions/**", "CONTEXT.md",
)
SECTION = ("## sousbot\n\nstop-files:\n"
           + "".join(f"- `{name}`\n" for name in DEFAULT_STOP_FILES)
           + "\nstop-commands:\n")
# Kept here so installed wheels can initialize other repositories too.
PRE_PUSH = '''#!/bin/sh
# Blocks pushes to main or master from this clone. Enabled with:
#   git config core.hooksPath .githooks
while read local_ref local_sha remote_ref remote_sha; do
  case "$remote_ref" in
    refs/heads/main|refs/heads/master)
      echo "Direct push to ${remote_ref#refs/heads/} blocked. Use a branch and a PR." >&2
      exit 1
      ;;
  esac
done
exit 0
'''
_TOOLS = ("Bash", "PowerShell")
_ALLOW_BARE = (
    "git status", "git diff", "git log", "git show", "git fetch", "git worktree list",
    "gh pr view", "gh pr list", "gh pr checks", "gh pr diff", "gh pr create",
    "gh pr comment", "gh run view", "gh run list",
    "gh issue view", "gh issue list", "gh issue comment", "gh issue create", "gh issue edit",
    "gh issue close",
)
ALLOW = [
    f"{tool}({command})" for tool in _TOOLS for command in (
        "sousbot *", "git rev-parse *", "git branch --show-current", "git switch -c *",
        "git checkout -b *", "git add *", "git commit *",
        *(f"git push{upstream} origin {prefix}/*" for upstream in ("", " -u")
          for prefix in ("task", "plan", "closeout")),
        "git worktree add *",
        "git switch main", "git merge --ff-only origin/main", "git pull --ff-only",
        *(rule for command in _ALLOW_BARE for rule in (command, f"{command} *")),
    )
]
# Both tools get explicit rules, with * matching spaces as well as other characters.
# A protected branch is blocked only as a whole push target ("origin main", "HEAD:main",
# "refs/heads/main"), ending the command or followed by a space, so names such as
# task/0001-t03-domain pass. --force, -f and a "+" refspec are blocked only as
# whole arguments, so --force-with-lease passes. "git * push" covers git options
# before push, such as "git -C ../app push".
# No rule ends in :*: Claude Code reads that suffix as a trailing wildcard,
# not a literal colon. Use fixed prefixes after the colon, plus :** for other
# branch names; the R8 real-matcher recheck on #62 confirmed both in Bash and
# PowerShell (a colon not at the end is matched literally).
_PUSH = ("git push", "git * push")
_PUSH_DENY = [
    *(f"{push}{target}{end}" for push in _PUSH for branch in ("main", "master")
      for target in (f" * {branch}", f" *:{branch}", f" *refs/heads/{branch}")
      for end in ("", " *")),
    *(f"{push}*{flag}{end}" for push in _PUSH for flag in (" --force", " -f")
      for end in ("", " *")),
    *(f"{push}* +*" for push in _PUSH),
    *(f"{push}*{suffix}" for push in _PUSH for suffix in (
        " --delete*", " -d *", " :task/*", " :plan/*", " :closeout/*", " :refs/heads/*", " :**",
    )),
]
DENY = [
    "Read(.env)", "Read(.env.*)", "Read(**/.env)", "Read(**/.env.*)",
    "Read(~/.ssh/**)", "Read(**/.ssh/**)",
    *(f"{tool}({command})" for tool in _TOOLS for command in _PUSH_DENY),
    *(f"{tool}(gh repo delete{end})" for tool in _TOOLS for end in ("", " *")),
]


def confirm(prompt: str) -> bool:
    try:
        return input(prompt + " [y/N] ").strip().lower() in ("y", "yes")
    except (EOFError, OSError):
        return False


def difference(path: Path, old: str, proposed: str) -> None:
    print(f"{path}: different content; kept existing file")
    print("".join(difflib.unified_diff(old.splitlines(keepends=True),
        proposed.splitlines(keepends=True), fromfile=str(path), tofile=str(path) + " (proposed)")))


def write_changed(path: Path, content: str) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"updated {path}")


def hook_active(root: Path) -> bool:
    """Require the known guard in Git's effective hooks directory."""
    result = git(root, "rev-parse", "--git-path", "hooks/pre-push", check=False)
    if result.returncode:
        return False
    hook = Path(result.stdout.strip())
    if not hook.is_absolute():
        hook = root / hook
    try:
        return (hook.read_text(encoding="utf-8") == PRE_PUSH
                and (os.name == "nt" or os.access(hook, os.X_OK)))
    except (OSError, UnicodeError):
        return False


COMMIT_FIRST = ("commit the files sousbot init created (AGENTS.md, .gitignore, "
                ".claude/settings.json, .githooks/pre-push) and merge them to main")


def origin_hook_problem(root: Path) -> str | None:
    """Why origin/main lacks sousbot's pre-push hook, or None when it has it.

    Task worktrees are created from origin/main, and Git resolves the relative
    core.hooksPath (.githooks) inside each worktree, so a hook that exists only
    in this checkout does not guard the runner's pushes.
    """
    fetched = git(root, "fetch", "-q", "origin", "main", check=False)
    if fetched.returncode:
        return f"could not fetch origin main to check its pre-push hook: {fetched.stderr.strip()}"
    shown = git(root, "show", "origin/main:.githooks/pre-push", check=False)
    if shown.returncode:
        return "origin/main has no .githooks/pre-push"
    if shown.stdout != PRE_PUSH:
        return "origin/main's .githooks/pre-push differs from sousbot's guard"
    return None


def _hook_files(directory: Path) -> list[Path]:
    """List hooks without hiding a denied directory."""
    try:
        with os.scandir(directory) as entries:
            paths = [Path(entry.path) for entry in entries]
    except FileNotFoundError:
        return []
    return [p for p in paths if p.is_file() and not p.name.endswith(".sample")]


def enable_hook(root: Path) -> bool:
    if hook_active(root):
        return True
    target = root / ".githooks/pre-push"
    if target.exists() and target.read_text(encoding="utf-8") != PRE_PUSH:
        difference(target, target.read_text(encoding="utf-8"), PRE_PUSH)
        return False
    configured = git(root, "config", "--get", "core.hooksPath", check=False)
    hooks_dir = Path(git(root, "rev-parse", "--git-path", "hooks").stdout.strip())
    if not hooks_dir.is_absolute():
        hooks_dir = root / hooks_dir
    existing = sorted({str(p) for directory in (hooks_dir, target.parent)
                       for p in _hook_files(directory)})
    if configured.returncode == 0 or existing:
        print(f"Existing core.hooksPath: {configured.stdout.strip() or '(unset)'}; hooks: {existing}")
        print(f"Would install {target} and set core.hooksPath to .githooks; other hook folders would be disabled.")
        if not confirm("Change core.hooksPath and install the pre-push hook?"):
            print("kept existing hooks")
            return True
    write_changed(target, PRE_PUSH)
    target.chmod(target.stat().st_mode | 0o111)
    git(root, "config", "core.hooksPath", ".githooks")
    return True


def initialize(root: Path) -> int:
    import json

    ok = True
    agents = root / "AGENTS.md"
    old = agents.read_text(encoding="utf-8") if agents.exists() else ""
    section = re.search(r"^## sousbot[ \t]*(?:\n|\Z).*?(?=^## |\Z)", old, re.M | re.S)
    if section:
        existing = parse_config(section.group()).stop_files
        missing = [name for name in DEFAULT_STOP_FILES if name not in existing]
        if missing:
            print("note: AGENTS.md: existing sousbot section lacks default stop-files: "
                  + ", ".join(missing) + "; kept existing section")
    else:
        write_changed(agents, old + ("\n\n" if old and not old.endswith("\n\n") else "") + SECTION)
    ignore = root / ".gitignore"
    old = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    if ".sousbot/" not in old.splitlines():
        write_changed(ignore, old + ("\n" if old and not old.endswith("\n") else "") + ".sousbot/\n")
    settings = root / ".claude/settings.json"
    old = settings.read_text(encoding="utf-8") if settings.exists() else ""
    default = json.dumps({"permissions": {"deny": DENY, "allow": ALLOW}}, indent=2) + "\n"
    try:
        data = json.loads(old) if old else {}
        if not isinstance(data, dict):
            raise ValueError("settings must be an object")
        permissions = data.setdefault("permissions", {})
        if not isinstance(permissions, dict):
            raise ValueError("permissions must be an object")
        for key in ("deny", "allow"):
            if key in permissions and (not isinstance(permissions[key], list)
                    or not all(isinstance(rule, str) for rule in permissions[key])):
                raise ValueError("rules must be lists of strings")
        changed = not old
        for key, required in (("deny", DENY), ("allow", ALLOW)):
            rules = permissions.setdefault(key, [])
            for rule in required:
                if rule not in rules:
                    rules.append(rule)
                    changed = True
        if changed:
            write_changed(settings, json.dumps(data, indent=2) + "\n")
    except ValueError:
        difference(settings, old, default)
        ok = False
    if not enable_hook(root):
        ok = False
    print(f"Next: {COMMIT_FIRST} before starting tasks. Task worktrees are created "
          "from origin/main, so the pre-push hook must be there too.")
    return 0 if ok else 1
