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
  but only the owner, or the runner on the advisor's verdict under the charter
  below for a change that does not loosen a guard, merges those changes.
- Write plainly.
- This repo is public. Describe things by role, never by name: no employer, client,
  supplier or project names, people's names other than the owner's GitHub handle,
  personal paths (such as a home folder with a username), emails, internal URLs,
  hostnames, account or store IDs, or business data (prices, SKUs, supplier terms,
  real records). This covers files, commit messages, PR and issue text, and test
  fixtures. When unsure, ask the owner. One intended exception: the `author` field in
  `.claude-plugin/plugin.json` carries the owner's full name, by the owner's choice
  (decision 0081); scans should not flag it. Authors of published works may be named
  where the work is cited as a source.

## Review guidelines

- The plugin hooks (`hooks/`, `src/sousbot/hooks.py`) guard against an agent's
  honest mistakes, not deliberate evasion. Rate a bypass that needs unusual flags,
  syntax or command sequences as P2 or lower. The hard guards are the git pre-push
  hook, the GitHub ruleset on `main` and the runner's own secrets scan.

## Advisor charter

The owner's advisor acts for the owner between a brief's start and end. It is a
fresh subagent in the planner session for each review (`agents/advisor.md`), started
with fixed inputs only; Codex and CI check the same work independently (decision
0083). A separate advisor chat keeps answering TECHNICAL questions and ruling on
brakes until brief 0011 (decision 0070).

- **The advisor may:** review the planner's checkpoints (brief start, interview
  rounds, approval, close-out), write the owner's summary at approval and at
  close-out, and give a binding verdict on stop tasks marked "loosens a guard: no"
  in the approved task list: `merge` only when CI is green, Codex's review is clean
  or settled, and its own review of the final diff finds nothing that loosens a
  guard. Otherwise the task waits for the owner. It gives no verdict on changes to
  its own files (`docs/advisor.md`, `docs/advisor-notes.md`, `agents/advisor.md`);
  those wait for the owner. It keeps `docs/advisor-notes.md`; the advisor chat reads
  them.
- **The owner keeps:** business decisions, one-way doors, live writes to real
  systems, secrets, keys and money, and the approval and merge of planning PRs and
  close-out PRs. The advisor may review those and recommend.
- **Changes that loosen a guard** (permission rules, hooks, stop rules, merge rules,
  or the advisor's own powers) wait for the owner's explicit OK before merging.
- **Evidence:** merges and comments use the owner's account, so the account does
  not show who wrote one. The advisor records its verdict with `sousbot task
  advise`. The runner merges only on a recorded `merge` verdict for the PR's current
  head, after re-checking every condition above, and posts this comment on the PR
  before the merge: `Advisor under the charter: merged; loosens a guard: no`. The
  close-out counts an advisor merge only when that comment and the runner's merge
  record agree; a stop-task merge without them counts as the owner's.
- **Rulings:** the advisor chat's answers reach the planner only through the owner,
  who relays them in the planner session. The planner records a relayed ruling with
  `sousbot task decide` (run log) and a PR comment naming the advisor chat. A
  durable one becomes a decision record only through a planning or change-course
  docs PR, as `Decided by: agent default`. The advisor's report notes and
  continuity notes reach the repo through the planner, who copies them from its
  close-out report as quoted data after a naming check.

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
- `src/sousbot/advise.py`
- `src/sousbot/tasks.py`
- `src/sousbot/merge.py`
- `src/sousbot/codex_review.py`
- `src/sousbot/init.py`
- `src/sousbot/hooks.py`
- `src/sousbot/review.py`
- `skills/planner/review.md`
- `skills/planner/advisor.md`

stop-commands:
