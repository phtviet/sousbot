# sousbot

sousbot is an open-source agent system for people who know the problem better
than the code. You plan products and features in conversation; agents build,
review and verify, with people controlling decisions and real-world actions.
See [VISION.md](VISION.md) for the full direction.

Status: Early development. Not ready for use.

With [uv](https://docs.astral.sh/uv/) installed, set up and test from the repo root:

```powershell
uv sync
uv run pytest
uv run sousbot --version
```

After cloning, turn on the repo's git hooks once per clone. They block pushes to
`main` from this clone, including the runner's own pushes:

```powershell
git config core.hooksPath .githooks
```
