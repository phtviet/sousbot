"""Conservative, repeatable repository setup (R3)."""

from __future__ import annotations

import difflib
import os
import re
from pathlib import Path

from sousbot.gitops import git

SECTION = "## sousbot\n\nstop-files:\n\nstop-commands:\n"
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
ALLOW = [f"Bash({tool} *)" for tool in ("sousbot", "git", "gh")]
DENY = [
    "Read(.env)", "Read(.env.*)", "Read(**/.env)", "Read(**/.env.*)",
    "Read(~/.ssh/**)", "Read(**/.ssh/**)",
    "Bash(git push *main*)", "Bash(git push *master*)",
    "Bash(git push *--force*)", "Bash(git push *-f*)",
    "Bash(git push *+*)",
    "Bash(git * push *main*)", "Bash(git * push *master*)",
    "Bash(git * push *--force*)", "Bash(git * push *-f*)",
    "Bash(git * push *+*)",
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
                       for p in directory.glob("*")
                       if p.is_file() and not p.name.endswith(".sample")})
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
    if section and section.group().strip() != SECTION.strip():
        difference(agents, old, old[:section.start()] + SECTION + old[section.end():])
        ok = False
    elif not section:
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
    return 0 if ok else 1
