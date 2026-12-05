"""Check ordinary commands of a cooperative agent to prevent accidental stop actions.

These hooks are not a sandbox against deliberate evasion. The git pre-push hook
and GitHub's ruleset remain the hard guard for main. Requests are never executed.
"""

from __future__ import annotations

import fnmatch
import json
import re
import shlex
import sys
from pathlib import Path

from sousbot.gitops import git
from sousbot.secrets import scan_diff
from sousbot.stoplist import read_config


SHELL_TOKENS = (r'''(?P<space>[ \t\r]+)|(?P<comment>\#[^\n]*)'''
                r'''|(?P<redirect>(?:\d+|&)?(?:>>?|<<?)(?:&(?:\d+|-))?)'''
                r'''|(?P<operator>[;&|()\n]+)''')
# POSIX shells escape with backslash. PowerShell escapes with backtick, keeps
# backslashes in paths such as C:\repo, and doubles a quote inside quotes.
BASH_WORD = re.compile(
    SHELL_TOKENS + r'''|(?P<word>(?:[^\s;&|()<>'"\\]+|'[^']*'|"(?:\\.|[^"\\])*"|\\.)+)''')
POWERSHELL_WORD = re.compile(
    SHELL_TOKENS + r'''|(?P<word>(?:[^\s;&|()<>'"`]+|'(?:[^']|'')*'|"(?:`.|""|[^"`])*"|`.)+)''',
    re.S)
POWERSHELL_PARTS = re.compile(r'''([^'"`]+)|'((?:[^']|'')*)'|"((?:`.|""|[^"`])*)"|`(.)''', re.S)


def powershell_word(token: str) -> str:
    """Remove PowerShell quoting from one word; backslashes stay literal."""
    word = []
    for bare, single, double, escaped in POWERSHELL_PARTS.findall(token):
        if single:
            word.append(single.replace("''", "'"))
        elif double:
            word.append(re.sub(r'`(.)|""', lambda m: m.group(1) or '"', double, flags=re.S))
        else:
            word.append(bare or escaped)
    return "".join(word)


def shell_commands(command: str, powershell: bool = False) -> list[list[str]]:
    """Split ordinary shell lists while keeping quoted arguments together."""
    # Recognize operators before removing quotes, so quoted punctuation stays data.
    token_pattern = POWERSHELL_WORD if powershell else BASH_WORD
    result: list[list[str]] = [[]]
    offset = 0
    redirect_target = False
    while offset < len(command):
        match = token_pattern.match(command, offset)
        if match is None:
            raise ValueError("unsupported shell syntax")
        offset = match.end()
        kind, token = match.lastgroup, match.group()
        if kind in {"space", "comment"}:
            continue
        if kind == "redirect":
            redirect_target = "&" not in token.lstrip("&")
        elif kind == "operator":
            result.append([])
            redirect_target = False
        elif redirect_target:
            redirect_target = False
        elif powershell:
            result[-1].append(powershell_word(token))
        else:
            result[-1].extend(shlex.split(token))
    return [args for args in result if args]


def unwrap(args: list[str], cwd: Path) -> tuple[list[str], Path]:
    """Remove supported execution prefixes without executing them."""
    args = list(args)
    while args:
        if args[0] in {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "}"}:
            args.pop(0)
            continue
        if re.match(r"^[A-Za-z_][A-Za-z_0-9]*=", args[0]):
            args.pop(0)
            continue
        name = Path(args[0]).stem.lower()
        if name == "env":
            args.pop(0)
            while args and args[0].startswith("-"):
                option = args.pop(0)
                if option == "--":
                    break
                if option in {"-u", "-C"}:
                    value = args.pop(0)
                    if option == "-C":
                        cwd = (cwd / value).resolve()
                elif option != "-i" and not option.startswith("--unset="):
                    raise ValueError("unsupported env option")
            continue
        if name in {"command", "exec", "nohup", "time", "builtin"}:
            args.pop(0)
            if name in {"command", "time"} and args and args[0] == "-p":
                args.pop(0)
            continue
        break
    return args, cwd


def effective_commands(command: str, cwd: Path, directories: set[Path],
                       powershell: bool = False):
    """Collect commands and named directories without modelling shell state."""
    for original in shell_commands(command, powershell):
        args, effective_cwd = unwrap(original, cwd)
        directories.add(effective_cwd)
        if not args:
            continue
        name = Path(args[0]).stem.lower()
        if name == "eval":
            yield from effective_commands(" ".join(args[1:]), effective_cwd, directories,
                                          powershell)
        elif (name in {"sh", "bash", "zsh", "dash", "pwsh", "powershell"}
              and len(args) >= 3 and args[1].lower() in {"-c", "-command"}):
            # A child shell's command follows that shell's quoting rules.
            yield from effective_commands(args[2], effective_cwd, directories,
                                          name in {"pwsh", "powershell"})
        elif name in {"cd", "pushd", "chdir", "set-location", "sl", "push-location"}:
            values = []
            for i, arg in enumerate(args[1:], 1):
                option, separator, value = arg.partition(":")
                if option.lower() in {"-path", "-literalpath"}:
                    values = [value] if separator else args[i + 1:i + 2]
                    break
                if arg == "--":
                    if not values:
                        values = args[i + 1:i + 2]
                    break
                if arg.lower() == "/d" or re.fullmatch(r"-[PLe@]+", arg):
                    continue
                if not values:
                    values = [arg]
            if values:
                # Include relative paths from every directory already named.
                directories.update((base / values[0]).resolve()
                                   for base in tuple(directories))
        else:
            for base in tuple(directories):
                git_command(args, base, directories)
            yield args, effective_cwd


def changes_index(args: list[str]) -> bool:
    return args[0] in {"add", "stage", "rm", "mv", "update-index", "reset",
                       "checkout", "read-tree", "commit"} or (
        args[0] == "apply" and any(a in {"--cached", "--index"} for a in args[1:])
    ) or (args[0] == "restore" and "--staged" in args[1:])


def commits_worktree(args: list[str]) -> bool:
    """Identify commit options and paths that can include unstaged changes."""
    takes_value = {"-m", "-F", "-C", "-c", "--message", "--file", "--reuse-message",
                   "--reedit-message", "--author", "--date", "--cleanup", "--trailer",
                   "--fixup", "--squash", "-t", "--template", "--pathspec-from-file"}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in {"--all", "--include", "--only"}:
            return True
        if arg == "--":
            return i + 1 < len(args)
        if not arg.startswith("-"):
            return True
        if arg.startswith("--pathspec-from-file"):
            return True
        if arg.startswith("--"):
            i += 2 if arg in takes_value else 1
            continue
        for offset, flag in enumerate(arg[1:], 1):
            if flag in "aio":
                return True
            if "-" + flag in takes_value:
                i += int(offset == len(arg) - 1)
                break
        i += 1
    return False


def repo_root(cwd: Path) -> Path | None:
    for folder in (cwd, *cwd.parents):
        if (folder / ".git").exists():
            return folder
    return None


def git_command(args: list[str], cwd: Path,
                directories: set[Path] | None = None) -> tuple[list[str], Path, list[str]]:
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
                if directories is not None:
                    directories.add(cwd)
            else:
                options.extend([option, value])
            i += 2
        else:
            if option.startswith("-C"):
                cwd = (cwd / option[2:]).resolve()
                if directories is not None:
                    directories.add(cwd)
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


def changes_branch(args: list[str], subcommand: list[str]) -> bool:
    """Identify commands that can change which branch HEAD names."""
    if Path(args[0]).stem.lower() == "gh" and args[1:3] == ["pr", "checkout"]:
        return True
    if not subcommand:
        return False
    name, rest = subcommand[0], subcommand[1:]
    if name in {"switch", "checkout", "rebase", "bisect"}:
        return True
    if name == "branch":
        return any(a == "--move" or re.fullmatch(r"-[^-]*[mM].*", a) for a in rest)
    if name == "symbolic-ref":
        return (any(a in {"-d", "--delete"} for a in rest)
                or len([a for a in rest if not a.startswith("-")]) >= 2)
    return False


def push_positional(args: list[str]) -> list[str]:
    """Return the remote and refspecs of a push, with --repo as the remote."""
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
    return positional


def push_follows_branch(args: list[str]) -> bool:
    """Identify pushes whose target depends on the current branch."""
    positional = push_positional(args)
    if len(positional) > 1:
        return any(ref.lstrip("+") == "HEAD" for ref in positional[1:])
    return "--tags" not in args


def push_blocked(cwd: Path, options: list[str], args: list[str]) -> bool:
    if any(a in {"--all", "--mirror", "--branches"} for a in args):
        return True
    positional = push_positional(args)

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
        return any(protected_ref(branch if ref.lstrip("+") == "HEAD" else ref)
                   for ref in refs.splitlines())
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
    if payload.get("tool_name", "Bash") not in {"Bash", "PowerShell"}:
        return None
    cwd = Path(payload.get("cwd") or Path.cwd()).resolve()
    command = payload.get("tool_input", {}).get("command", "")
    directories = {cwd}
    commands = list(effective_commands(command, cwd, directories,
                                       payload.get("tool_name") == "PowerShell"))
    configs = [read_config(root) for directory in directories
               if (root := repo_root(directory)) is not None]
    configs = [config for config in configs if config.present]
    if not configs:
        return None
    # Every command is in scope once any named directory opts in. Git state is
    # checked in every existing repository, including ordinary repositories.
    git_directories = sorted(directory for directory in directories
                             if directory.is_dir() and repo_root(directory) is not None
                             and git(directory, "rev-parse", "--git-dir",
                                     check=False).returncode == 0)
    changed_index = False
    changed_branch = False
    for args, command_cwd in commands:
        subcommand, _, options = git_command(args, command_cwd)
        if rule == "stop-commands":
            for config in configs:
                for pattern in config.stop_commands:
                    if matches_stop(args, pattern):
                        return f"stop-commands: {pattern}"
        elif subcommand and rule == "protected-push" and subcommand[0] == "push":
            # Git state is read before the request runs, so HEAD would name the old branch.
            if changed_branch and push_follows_branch(subcommand[1:]):
                return ("protected-push: an earlier command changes the branch; run them "
                        "as separate requests so the push target can be checked")
            for effective_cwd in git_directories:
                if push_blocked(effective_cwd, options, subcommand[1:]):
                    return "protected-push: pushing to main or master requires a person"
        elif subcommand and rule == "secrets" and subcommand[0] == "commit":
            if changed_index:
                return ("secrets: run the staging command and the commit as separate "
                        "requests so the staged diff can be checked")
            for effective_cwd in git_directories:
                diff = git(effective_cwd, *options, "diff", "--cached", "--no-color",
                           "--no-ext-diff", "--no-textconv", "--text", "--unified=0").stdout
                if commits_worktree(subcommand[1:]):
                    # An unborn branch has no HEAD; scan its unstaged diff as well
                    # as the staged diff already read above.
                    base = ["HEAD"] if git(effective_cwd, *options, "rev-parse", "--verify",
                                           "HEAD", check=False).returncode == 0 else []
                    diff += git(effective_cwd, *options, "diff", *base, "--no-color",
                                "--no-ext-diff", "--no-textconv", "--text", "--unified=0").stdout
                hits = scan_diff(diff)
                if hits:
                    return "secrets: " + ", ".join(hit.describe() for hit in hits)
        if rule == "secrets" and subcommand and changes_index(subcommand):
            changed_index = True
        if rule == "protected-push" and changes_branch(args, subcommand):
            changed_branch = True
    return None


def run_hook(rule: str) -> int:
    opted_in = False
    try:
        root = repo_root(Path.cwd())
        opted_in = root is not None and read_config(root).present
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("expected a tool request object")
        root = repo_root(Path(payload.get("cwd") or Path.cwd()).resolve())
        opted_in = root is not None and read_config(root).present
        blocked = check_request(rule, payload)
    except Exception as error:
        # Exit 1 would let Claude proceed. Do not echo input or a diff containing secrets.
        if not opted_in:
            return 0
        reason = "cannot parse command" if isinstance(error, ValueError) else "cannot check tool request"
        print(f"sousbot {rule}: {reason}", file=sys.stderr)
        return 2
    if blocked:
        print(f"sousbot {blocked}", file=sys.stderr)
        return 2
    return 0
