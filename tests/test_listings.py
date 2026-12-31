"""Listing refusal and source checks, version 1."""

import ast
import os
from pathlib import Path

import pytest

from conftest import git
from sousbot import init
from sousbot.taskcmd import load_context, make_engine


# Each entry allows exactly one call in this function, with its reason.
ALLOWED = {("engine.py", "apply_decision", "glob"):
           "Brief 0015 replaces saved-decision numbering and its checks."}


def unapproved_listings(source, filename):
    found = []
    aliases = {}
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name

    def visit(node, scope="<module>"):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = node.name
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else (
                aliases.get(node.func.id, node.func.id) if isinstance(node.func, ast.Name) else "")
            if name in {"glob", "rglob", "iglob", "walk"}:
                found.append((filename, scope, name))
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree)
    remaining = list(found)
    for key, reason in ALLOWED.items():
        assert reason
        if key in remaining:
            remaining.remove(key)
    return remaining


def test_source_listings_have_reasons():
    root = Path(__file__).resolve().parents[1] / "src/sousbot"
    pending = [root]
    violations = []
    while pending:
        for path in pending.pop().iterdir():
            if path.is_dir():
                pending.append(path)
            elif path.suffix == ".py":
                violations.extend(unapproved_listings(
                    path.read_text(encoding="utf-8"), path.relative_to(root).as_posix()))
    assert violations == []


@pytest.mark.parametrize("call", ["p.glob('*')", "p.rglob('*')", "glob.iglob('*')",
                                       "os.walk('.')", "Path.walk(p)", "scan('*')"])
def test_source_check_rejects_added_listing(call):
    assert unapproved_listings("from glob import glob as scan\n" + call, "added.py")


@pytest.mark.parametrize("listing", ["handoffs", "workers", "hooks", "target-hooks"])
def test_denied_listing_raises(project, monkeypatch, listing):
    if listing == "hooks":
        git(project, "config", "--unset", "core.hooksPath")
    ctx = load_context(project, project / "docs/briefs/0001-tasks.json", "a")
    engine = make_engine(ctx)
    ctx.store.ensure()
    denied = {"handoffs": ctx.store.handoffs_dir, "workers": ctx.store.workers_dir,
              "hooks": project / ".git/hooks", "target-hooks": project / ".githooks"}[listing]
    scandir = os.scandir

    def refuse(path):
        if Path(path) == denied:
            raise PermissionError("directory listing denied")
        return scandir(path)

    monkeypatch.setattr(os, "scandir", refuse)
    monkeypatch.setattr(init, "hook_active", lambda root: False)
    with pytest.raises(PermissionError, match="directory listing denied"):
        if listing == "handoffs":
            engine.save_handoff({"role": "builder"})
        elif listing == "workers":
            engine.step_review({"base_sha": "base"})
        else:
            init.enable_hook(project)


def test_missing_hooks_folder_is_empty(repo, monkeypatch):
    monkeypatch.setattr(init, "confirm", lambda prompt: pytest.fail("unexpected existing hooks"))
    assert not (repo / ".githooks").exists()
    assert init.enable_hook(repo)
    assert (repo / ".githooks/pre-push").is_file()
