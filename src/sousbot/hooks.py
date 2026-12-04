"""Claude PreToolUse guards. Requested shell commands are never executed."""

from __future__ import annotations

import fnmatch
import json
import re
import shlex
import sys
from pathlib import Path

from sousbot.gitops import GitError, git
from sousbot.secrets import scan_diff
from sousbot.stoplist import read_config


def shell_commands(command: str) -> list[list[str]]:
    """Split ordinary shell lists while keeping quoted arguments together."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = "#"
    result: list[list[str]] = [[]]
    for token in lexer:
        if token and all(c in ";&|()\n" for c in token):
            result.append([])
        else:
            result[-1].append(token)
    return [args for args in result if args]


def repo_root(cwd: Path) -> Path | None:
    for folder in (cwd, *cwd.parents):
        if (folder / ".git").exists():
            return folder
    return None


def git_command(args: list[str], cwd: Path) -> tuple[list[str], Path, list[str]]:
    """Locate the subcommand and preserve read-affecting Git global options."""
    if not args or Path(args[0]).name.lower() not in {"git", "git.exe"}:
        return [], cwd, []
    options: list[str] = []
    i = 1
    while i < len(args) and args[i].startswith("-"):
        option = args[i]
        if option in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}:
            if i + 1 >= len(args):
                return [], cwd, []
            value = args[i + 1]
            if option == "-C":
                cwd = (cwd / value).resolve()
            else:
                options.extend([option, value])
            i += 2
        else:
            if option.startswith("-C"):
                cwd = (cwd / option[2:]).resolve()
            else:
                options.append(option)
            i += 1
    return args[i:], cwd, options


def protected_ref(ref: str) -> bool:
    if ref.lstrip("+") == ":":
        return True  # Matching branches can include both protected branches.
    target = ref.lstrip("+").rsplit(":", 1)[-1]
    return target in {"main", "master", "refs/heads/main", "refs/heads/master"} or (
        "*" in target and any(fnmatch.fnmatchcase(branch, target)
                              for branch in ("main", "master", "refs/heads/main", "refs/heads/master"))
    )


def push_blocked(cwd: Path, options: list[str], args: list[str]) -> bool:
    if any(a in {"--all", "--mirror", "--branches"} for a in args):
        return True
    positional: list[str] = []
    remote_option: str | None = None
    skip = False
    read_remote = False
    for arg in args:
        if skip:
            if read_remote:
                remote_option = arg
                read_remote = False
            skip = False
        elif arg in {"--repo", "--receive-pack", "--exec", "-o", "--push-option"}:
            skip = True
            read_remote = arg == "--repo"
        elif arg.startswith("--repo="):
            remote_option = arg.partition("=")[2]
        elif not arg.startswith("-"):
            positional.append(arg)
    if remote_option is not None:
        positional.insert(0, remote_option)

    def read(*parts: str) -> str:
        return git(cwd, *options, *parts, check=False).stdout.strip()

    if len(positional) > 1:
        for ref in positional[1:]:
            if ref.lstrip("+") == "HEAD":
                ref = read("symbolic-ref", "--quiet", "--short", "HEAD")
            if protected_ref(ref):
                return True
        return False
    if "--tags" in args:
        return False

    branch = read("symbolic-ref", "--quiet", "--short", "HEAD")
    remote = positional[0] if positional else (
        read("config", f"branch.{branch}.pushRemote") or read("config", "remote.pushDefault")
        or read("config", f"branch.{branch}.remote") or "origin"
    )
    refs = read("config", "--get-all", f"remote.{remote}.push")
    if refs:
        return any(protected_ref(ref) or ref == ":" for ref in refs.splitlines())
    mode = read("config", "push.default") or "simple"
    if mode == "nothing":
        return False
    if mode == "matching":
        return True
    if mode in {"upstream", "simple"}:
        upstream = read("config", f"branch.{branch}.merge")
        if upstream and protected_ref(upstream):
            return True
    return protected_ref(branch)


def matches_stop(args: list[str], rule: str) -> bool:
    pattern = shlex.split(rule)
    # Literal rules match a command and its arguments, never a longer command name.
    # Globs match the whole normalized command, including its arguments.
    if any(c in rule for c in "*?["):
        return fnmatch.fnmatchcase(" ".join(args), " ".join(pattern))
    return args[:len(pattern)] == pattern if pattern else False


def check_request(rule: str, payload: dict) -> str | None:
    if payload.get("tool_name", "Bash") != "Bash":
        return None
    cwd = Path(payload.get("cwd") or Path.cwd()).resolve()
    command = payload.get("tool_input", {}).get("command", "")
    for original in shell_commands(command):
        args = list(original)
        while args and re.match(r"^[A-Za-z_][A-Za-z_0-9]*=", args[0]):
            args.pop(0)
        if not args:
            continue
        if args[0] == "cd" and len(args) == 2:
            cwd = (cwd / args[1]).resolve()
            continue
        subcommand, effective_cwd, options = git_command(args, cwd)
        root = repo_root(effective_cwd)
        if root is None:
            continue
        config = read_config(root)
        if not config.present:
            continue
        if rule == "stop-commands":
            for pattern in config.stop_commands:
                if matches_stop(args, pattern):
                    return f"stop-commands: {pattern}"
        elif subcommand and rule == "protected-push" and subcommand[0] == "push":
            if push_blocked(effective_cwd, options, subcommand[1:]):
                return "protected-push: pushing to main or master requires a person"
        elif subcommand and rule == "secrets" and subcommand[0] == "commit":
            diff = git(effective_cwd, *options, "diff", "--cached", "--no-color",
                       "--no-ext-diff", "--no-textconv", "--text", "--unified=0").stdout
            hits = scan_diff(diff)
            if hits:
                return "secrets: " + ", ".join(hit.describe() for hit in hits)
    return None


def run_hook(rule: str) -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("expected a tool request object")
        blocked = check_request(rule, payload)
    except (ValueError, TypeError, AttributeError, OSError, GitError):
        # Exit 1 would let Claude proceed. Do not echo input or a diff containing secrets.
        print(f"sousbot {rule}: cannot check tool request", file=sys.stderr)
        return 2
    if blocked:
        print(f"sousbot {blocked}", file=sys.stderr)
        return 2
    return 0
