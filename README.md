# sousbot

sousbot is an open-source agent system for people who know the problem better
than the code. You plan products and features in conversation; agents build,
review and verify, with people controlling decisions and real-world actions.
See [VISION.md](VISION.md) for the full direction.

Status: Early release (0.1.0). Its author uses it to build sousbot itself; expect rough edges and breaking changes before 1.0.

Install [uv](https://docs.astral.sh/uv/), Git, GitHub CLI, Codex CLI and Claude
Code. Sign in with `gh auth login` and `codex login`. Install the sousbot CLI
from this checkout:

```powershell
uv tool install .
```

In Claude Code, install the plugin (in the VS Code extension, use `/plugins`:
add `phtviet/sousbot` on Marketplaces, then install `sousbot`):

```text
/plugin marketplace add phtviet/sousbot
/plugin install sousbot@phtviet
```

The plugin runs its three hooks through `uvx` from its own folder, so they do
not need the sousbot CLI on PATH. The first hook run after a plugin update
builds once and needs network access. Later runs reuse the cached build.
Without uv, the hooks guard nothing.

From the app's git repository, initialize its files and check prerequisites:

```powershell
sousbot init
sousbot setup
claude --permission-mode auto
```

`init` adds the sousbot section, local-run ignore entry and Claude permission
rules, keeping existing rules. Conflicting content is shown as a diff and kept.
It installs a pre-push guard for `main` and `master` and enables it with
`core.hooksPath`. If hooks are already configured, it asks before switching hook
folders. Review the printed change before accepting, since switching folders
disables hooks in the old folder. A second run leaves matching files alone.

When it creates the `## sousbot` section in `AGENTS.md`, `init` sets these
default stop-files: `AGENTS.md`, `VISION.md`, `.claude/settings.json`,
`.githooks/**`, `docs/briefs/**`, `docs/decisions/**` and `CONTEXT.md`.
These protect safety rules, product direction, approved briefs and planning
memory from changes by go tasks. The `stop-commands:` list starts empty.
An existing section stays unchanged. If it lacks defaults, `init` names the
missing ones in a note; this alone does not make init fail.

Permission rules explicitly cover both Bash and PowerShell, with `*` matching
spaces. Offline tests use a stand-in matcher. Existing rules, including older
broad git and gh allow rules, are kept when you run `init` again.

`init` ends by telling you to commit the files it created (`AGENTS.md`,
`.gitignore`, `.claude/settings.json`, `.githooks/pre-push`) and merge them to
`main` before starting tasks. Each task runs in a worktree created from
`origin/main`, and Git looks for `.githooks` inside that worktree, so a hook that
exists only in your checkout does not guard the runner's pushes. `task start`
refuses until `origin/main` has the same hook, and the runner stops a task before
any worker runs or any push when the hook is not active in its worktree.

`setup` lists missing tools and login commands. It asks before installing the
plugin and reports whether GitHub protects `main` through branch protection or
a ruleset. A missing tool, login or plugin exits with code 1. An unprotected or
unchecked `main` and unavailable auto mode are warnings: setup prints each with
its suggestion but still exits 0. Add an active ruleset protecting `main`;
private repositories may need GitHub Pro.
The local pre-push guard is required by `task start` and complements that server
rule. Git's `--no-verify` can bypass a local hook.

For development, set up and test from the sousbot repo root:

```powershell
uv sync
uv run pytest
uv run sousbot --version
```

After cloning sousbot itself, enable its existing hooks once per clone:

```powershell
git config core.hooksPath .githooks
```

## Main chat and project status

Start `/sousbot:home` in a fresh chat to see project status and talk through questions.
From a plain terminal, use `sousbot status` to see where the project stands.

## Checkpoint reviews

Write the checkpoint text and a non-empty `## Planner verdict` section before
requesting a review. From the repository, run:

```powershell
sousbot review .sousbot/planner/checkpoints/01-plan/checkpoint.md
sousbot review .sousbot/planner/checkpoints/02-question/checkpoint.md --prepare-only
```

The command copies the map issue configured in `AGENTS.md` and every cited `#N`
issue or PR, including bodies and comments, into the checkpoint folder as
`issue-N.md`. A failed fetch stops the review. `--prepare-only` lists those
copies without starting Codex.

Codex runs through the worker launcher with `--sandbox read-only`, network off,
and high reasoning effort. Workers ignore the owner's Codex settings and saved
allow rules and have no account, web, plugin or image tools. `--timeout SECONDS` changes the default 540-second
limit. Validated findings are saved as `review-codex.json` and `review-codex.md`,
followed by one summary line with counts by priority. Failures keep events and
stderr for diagnosis and do not produce a report. Existing reports are refused;
use a new checkpoint folder for a new review.

Review runs are not counted in the worker-run budget. They do not start task
workers or update task-run state.

## Honesty ledger

- The runner rechecks tests after each build and fix. These tests execute code
  that has not yet been reviewed, including dependencies and test scripts.
  When the host cannot provide the worker sandbox, rechecks still run and record
  `recheck_sandboxed: no` with a `sandbox_note`. In that case test code can write
  outside the worktree and use the network with the runner's access. A passing
  test result does not remove that risk. Inspect the recheck record before relying
  on a run.
- Codex workers can read files outside their worktree, though they can only
  write inside it.
- The plugin hooks catch an agent's honest mistakes, not deliberate evasion. The
  hard guards are the git pre-push hook, the GitHub ruleset on `main` and the
  runner's own secrets scan.
- Setup's auto-mode check inspects the local Claude CLI's advertised modes. It
  cannot prove that the signed-in account and selected model are eligible for
  auto mode. Confirm that Claude accepts `--permission-mode auto` before a run.
- Offline tests use fake tools and GitHub responses. Real plugin installation,
  account eligibility, overnight planner wakeups and server-side protection need
  checks on the owner's machine. The core loop's real-use gate is still pending.
