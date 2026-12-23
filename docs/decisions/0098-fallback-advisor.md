# fallback advisor

Decision: When the advisor's run fails on a usage limit, the planner starts a fallback advisor on `claude-opus-5-6`. The planner always tries the advisor (model `fable`) first. Any other failure, and any model warning, waits for the owner as before. The fallback is a copy of `agents/advisor.md` with only the name, the description and the model changed. It has the same input lines, powers, limits, rules and checks as the advisor, merge verdicts included, and nothing is added for it. Where `skills/planner/advisor.md` asks the owner to confirm that `/tasks` shows Fable 5.2, Opus 5.6 also passes when the fallback ran. In force from 2026-12-24. Until [#213](https://github.com/phtviet/sousbot/issues/213) builds the permanent version, the file is a personal copy in the owner's own agents folder. This extends decision 0083, which names the model `fable`, and does not replace it.
Reason: On 2026-12-24 the advisor's model reached its usage limit partway through a checkpoint review, for three days, which stopped both the technical decisions left to the advisor and its reviews of stop tasks. The owner compared the two models in this role and found essentially no difference.
Date: 2026-12-24
Decided by: owner
Source: [0012-runner-upkeep.md: Owner decisions](../briefs/0012-runner-upkeep.md#owner-decisions)
