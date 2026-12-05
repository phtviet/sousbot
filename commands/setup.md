---
description: Check sousbot prerequisites and report how to fix missing items.
---

Run `sousbot setup` in the owner's current project directory, using the installed
sousbot CLI. Keep its interactive prompts visible and ask the owner before any
installation it offers. Do not provide consent on the owner's behalf.

Report its output and exit code, including missing tools, login commands,
auto mode availability and GitHub protection of main. If the CLI is missing,
explain that it must first be installed from a sousbot checkout with
`uv tool install .`; ask before installing anything. Do not replace the CLI's
checks with guesses or claim setup is OK when the command did not run.
