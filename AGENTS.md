# Working on sousbot

Read [VISION.md](VISION.md) first for the product's purpose and principles.
The map issue holds the current plan and open questions.

## Commands

- Setup: `uv sync`
- Tests: `uv run pytest`
- Version: `uv run sousbot --version`

## Rules

- Every PR bumps the version in `pyproject.toml` and adds a `CHANGELOG.md` entry.
- Every PR description includes a `Door: one-way` or `Door: two-way` line,
  a `Blast radius:` line, and a `Suggested follow-ups` section.
- Agents never push to `main`.
- Agents may propose changes to files under `hooks/` and to any stop rules,
  but only a person merges those changes.
- Write plainly.

## Review guidelines

- The plugin hooks (`hooks/`, `src/sousbot/hooks.py`) guard against an agent's
  honest mistakes, not deliberate evasion. Rate a bypass that needs unusual flags,
  syntax or command sequences as P2 or lower. The hard guards are the git pre-push
  hook, the GitHub ruleset on `main` and the runner's own secrets scan.

## sousbot

map-issue: 1

stop-files:
- `hooks/**`
- `.githooks/**`
- `AGENTS.md`
- `VISION.md`
- `docs/briefs/**`
- `.claude/settings.json`
- `.github/workflows/**`
- `src/sousbot/stoplist.py`
- `src/sousbot/secrets.py`
- `src/sousbot/brakes.py`
- `src/sousbot/merge.py`
- `src/sousbot/codex_review.py`

stop-commands:
