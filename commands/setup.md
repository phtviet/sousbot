---
description: Check sousbot prerequisites and report how to fix missing items.
---

Run `uvx --from "${CLAUDE_PLUGIN_ROOT}" sousbot setup --plugin-root "${CLAUDE_PLUGIN_ROOT}"`
in the owner's current project directory. Keep its interactive prompts visible
and ask the owner before any installation it offers. Do not provide consent on
the owner's behalf.

Report its output and exit code, including missing tools, login commands,
auto mode availability, CLI/plugin version warnings and GitHub protection of main.
If the CLI is missing, report the install command from setup; ask before
installing anything. Do not replace the CLI's checks with guesses or claim setup
is OK when the command did not run.
