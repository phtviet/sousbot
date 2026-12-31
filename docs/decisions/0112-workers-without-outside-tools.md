# workers get no tool that reaches past their limits

Decision: Every worker and reviewer that sousbot starts with `codex exec` ignores the owner's Codex settings file and saved allow rules, and has plugins, connected accounts, the image tool and the web tool turned off. What may remain is the list in brief 0014, R9. sousbot names the workers' model and the Windows sandbox kind itself. The runner's own test run (`codex sandbox`) starts no model; it still reads the settings file, and sousbot passes it only the sandbox kind.
Reason: Workers have no network and write only inside their worktree (0008). Codex offered them tools that do not run in that sandbox, and a command that a saved allow rule covers runs outside it (#242). Rejected: turning off each tool by name, which misses the next one; leaving them and recording why. The owner's own use of Codex does not change.
Date: 2026-12-31
Decided by: owner
Source: [0014-guards-merges-first.md: Owner decisions](../briefs/0014-guards-merges-first.md#owner-decisions)
