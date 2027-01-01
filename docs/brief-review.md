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
7. **Do BUSINESS questions follow decision 0082?** Pass when each decision has a
   recommendation, the reason in a full sentence and any risk, never cutting what
   could change the decision. For one-way doors and direction-setting choices
   (which brief to run next, charter or guard changes), give options first without
   a pick and the recommendation after the owner answers. Give a pick at once
   when asked. Suggestion mode follows this exception; the size check keeps its pick,
   as in the interview skill. Fail when any of these rules is not followed.
8. **Does every requirement that relies on an outside tool's format or behavior
   (a manifest key, a CLI flag, a permission rule syntax) cite its source?** Pass
   when it cites the documentation it comes from, or is marked unverified with a
   manual check that names who checks it and what evidence passes or fails. Fail
   when it does neither; do not treat an unsupported assumption as verified.
9. **Does each new rule fit the skill text and code it relies on?** Pass when the
   checkpoint names the existing files that already govern the same behavior (a
   skill, a command, runner code) and says how the new rule fits them, including
   any input a skill tells the planner to pass to a command. Fail when a new rule
   contradicts one of them, or a skill asks for an input the command refuses.
10. **Does every file a step tells someone to read exist at that step?** Pass when
    each named file exists, or the step names the task that creates it and runs
    after that task. Fail when a reader is sent to a file that is not there yet.
    For a worker, exists means in the repo at the task's base commit: workers have
    no network, so a GitHub comment, issue or web page a task relies on must first
    be copied into the repo, for example by the planning PR. Fail when a task's
    goal sends a worker to GitHub for text it must use.
11. **Does every check that parses text an agent writes say what it defends
    against?** Pass when the brief says whether the check guards honest mistakes or
    deliberate evasion, and how a later bypass is rated. Fail when it does not, so
    reviewers can keep finding new ways around it round after round.
12. **Can each reviewer read every file the checkpoint relies on?** Pass when the
    brief, the task list and every other file whose content the checkpoint states
    are in the checkpoint folder or in the reviewer's allowed sources. Fail when a
    reviewer has to report that it could not read one, so a claim went unchecked.
13. **Does every "done when" item name who can check it?** The task reviewer sees
    only the diff, the files around it and the runner's re-check, never the
    builder's handoff, and the runner merges a go task without the planner. Pass
    when each item can be checked from those, or the task is stop-level with a PR
    note saying who checks its handoff-only evidence (quoted runs, timings, counts,
    questions) before the merge. Fail when a go task, or a stop task without such a
    note, relies on handoff-only evidence: it goes unchecked before the merge.
14. **Does every input kept from a reader live outside what that reader may
    read?** Pass when the brief names where each hidden input is stored (a blind
    view, a planner note, an answer the advisor must not see first) and that place
    is outside the reader's read limits. Fail when the location is unnamed, or
    inside a folder or file the reader is given. In brief 0011 the planner's view
    was first placed in the advisor's own folder and passed three reviewers (#180).
15. **After a fix, does every place that states the same rule agree?** Pass when the
    required behavior, its tests, the task's goal and "done when", the owner and
    advisor decisions and the agent defaults all say the same thing, and the fix asks
    nothing its named role cannot do. Fail when one of them still states the old rule.
    In brief 0012's planning, one contradiction about which tests may change was found
    three times, because each fix changed only the line a reviewer had named.
16. **Does every step that reads something say what happens when the read is refused?**
    Pass when each requirement that reads a folder, a file or GitHub says that a refused
    or failed read is reported and never taken for "nothing there", and its task has a
    test that refuses the read, a folder listing included. Fail when the brief or a test
    covers only a missing or a damaged file. In brief 0013 a folder that could not be
    listed was read as empty in three tasks (#233, #234, #235).
17. **Does the test of each guard rule fail when only that rule is taken out?** Pass when
    the "done when" of each task that builds or changes a guard asks, for each rule, for a
    test whose example no other rule blocks and, for a rule that is wording, for a test that
    compares the whole sentence in its own section. Fail when a test could stay green
    because another rule blocks the same example or the word stands elsewhere. In brief
    0014 this was found in three tasks (#252, #254, #255), and each case was proved by
    taking the rule out.

The checklist grows from each close-out's retro, through the close-out PR.
Propose additions for lessons from the run in that PR, which a person merges.
