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
  but only the owner, or the advisor under the charter below for a change that does
  not loosen a guard, merges those changes.
- Write plainly.
- This repo is public. Describe things by role, never by name: no employer, client,
  supplier or project names, people's names other than the owner's GitHub handle,
  personal paths (such as a home folder with a username), emails, internal URLs,
  hostnames, account or store IDs, or business data (prices, SKUs, supplier terms,
  real records). This covers files, commit messages, PR and issue text, and test
  fixtures. When unsure, ask the owner. One intended exception: the `author` field in
  `.claude-plugin/plugin.json` carries the owner's full name, by the owner's choice
  (decision 0081); scans should not flag it.

## Review guidelines

- The plugin hooks (`hooks/`, `src/sousbot/hooks.py`) guard against an agent's
  honest mistakes, not deliberate evasion. Rate a bypass that needs unusual flags,
  syntax or command sequences as P2 or lower. The hard guards are the git pre-push
  hook, the GitHub ruleset on `main` and the runner's own secrets scan.

## Advisor charter

The owner's advisor is a separate Claude chat session that did not plan or build the
brief, with its own review tools and GitHub access. It acts for the owner between a
brief's start and end (decisions 0068 to 0070).

- **The advisor may:** answer TECHNICAL questions, rule on brakes, and review and merge
  stop tasks marked "loosens a guard: no" in the approved task list, only when CI is
  green, Codex's review is clean or settled, and its own review of the final diff finds
  nothing that loosens a guard. Otherwise the task waits for the owner. It does not
  merge changes to its own handbook or notes file (`docs/advisor.md`,
  `docs/advisor-notes.md`); those wait for the owner.
- **The owner keeps:** business decisions, one-way doors, live writes to real systems,
  secrets, keys and money, and the approval and merge of planning PRs and close-out PRs.
  The advisor may review those and recommend.
- **Changes that loosen a guard** (permission rules, hooks, stop rules, merge rules, or
  the advisor's own powers) wait for the owner's explicit OK before merging.
- **Evidence:** merges use the owner's account. Before each merge the advisor posts
  this comment on the PR: `Advisor under the charter: merged; loosens a guard: no`.
  The close-out lists the advisor's merges from these comments; a stop-task merge
  without one counts as the owner's.
- **Rulings:** the advisor's answers reach the planner only through the owner, who
  relays them in the planner session. The planner records a relayed ruling with
  `sousbot task decide` (run log) and a PR comment naming the advisor. A durable one
  becomes a decision record only through a planning or change-course docs PR, as
  `Decided by: agent default`. Its report notes and continuity notes reach the repo
  the same way: it posts them on the close-out PR, and the owner points the planner to
  the comment.

## sousbot

map-issue: 1

stop-files:
- `hooks/**`
- `.githooks/**`
- `AGENTS.md`
- `VISION.md`
- `docs/briefs/**`
- `docs/brief-review.md`
- `docs/decisions/**`
- `docs/advisor.md`
- `docs/advisor-notes.md`
- `agents/**`
- `CONTEXT.md`
- `.claude/settings.json`
- `.github/workflows/**`
- `src/sousbot/stoplist.py`
- `src/sousbot/secrets.py`
- `src/sousbot/brakes.py`
- `src/sousbot/merge.py`
- `src/sousbot/codex_review.py`
- `src/sousbot/init.py`
- `src/sousbot/hooks.py`
- `src/sousbot/review.py`
- `skills/planner/review.md`

stop-commands:
