# Checkpoint review checklist

This is the checklist both reviewers apply to each checkpoint.

1. **Can every step be done by whoever it names?** Pass when the named role has
   the tools, access and context it needs; fail when it does not. In particular,
   workers have no network and the planner cannot open sessions.
2. **Does every check have a pass and fail rule?** Pass when evidence and both
   outcomes are explicit; fail when a check has no clear way to decide its result.
3. **Does anything leave the repo dirty?** Pass when commands and checks clean up
   their temporary files and leave only the intended changes for the PR; fail when
   they leave unrelated changes, generated files or unexplained edits behind.
4. **Can any step touch real external things (a real repo, real data, a live write)?**
   Pass when these steps are identified and any live write, delete or other
   stop-level action stops for a person; fail when a real effect is hidden or an
   agent is expected to perform an action that needs a person.
5. **Does anything in the checkpoint text or the planning PR's title, description
   and files name a private person, company, project, path or business detail?**
   The repo is public. Pass when all these surfaces use roles and public-safe
   examples; fail when any contains private details.
6. **Are the brief's Owner decisions written out in full rather than as issue pointers?**
   Pass when each decision can be understood from the brief alone; fail when an
   issue number stands in for a decision. An issue may be cited as a source, but
   workers cannot read issues.
7. **Are BUSINESS questions shown without a pick?** Pass when options and
   trade-offs leave the choice to the owner; fail when a recommendation, default
   or selected option supplies a pick before the owner answers. Exceptions, as in
   the interview skill: suggestion mode and the size check may say which option
   the planner would start with, and a pick is fine once the owner asks for one.
8. **Does every requirement that relies on an outside tool's format or behavior
   (a manifest key, a CLI flag, a permission rule syntax) cite its source?** Pass
   when it cites the documentation it comes from, or is marked unverified with a
   manual check that names who checks it and what evidence passes or fails. Fail
   when it does neither; do not treat an unsupported assumption as verified.

The checklist grows from each close-out's retro, through the close-out PR.
Propose additions for lessons from the run in that PR, which a person merges.
