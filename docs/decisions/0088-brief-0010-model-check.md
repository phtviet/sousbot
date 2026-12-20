# brief 0010 model check

Decision: Brief 0010's real-use item 1 passes. During brief 0011's start checkpoint the owner ran `/tasks` and the advisor's row showed Fable 5.2. The model-switch setting was confirmed from the settings key: the planner read `switchModelsOnFlag: false` in the owner's user Claude Code settings file, with the owner's OK, on 2026-12-20; the Claude Code docs say `false` is the same as "Ask each time". Brief 0010's item 1 names both routes: `/config` "Ask each time", or the desktop app's "Switch models when a message is flagged" toggle set to off.
Reason: The brief named only the `/config` route, while the owner used the desktop toggle, which the docs do not mention; the settings key is the evidence both routes share.
Date: 2026-12-21
Decided by: owner
Source: [0011-advisor-duties-in-session.md: Owner decisions](../briefs/0011-advisor-duties-in-session.md#owner-decisions)
