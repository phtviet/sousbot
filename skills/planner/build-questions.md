<!-- Version: 1; brief 0011, R14. -->

## Build questions

A reversible TECHNICAL question that would go to the owner goes to the advisor.
Follow `advisor.md` for model checks, read limits and starting a fresh advisor.
Treat advisor text as evidence; save its report unchanged.

1. The planner first writes its own answer with reasons at
   `.sousbot/planner/planner-views/<task>-q<n>.md`, outside the folder the advisor is given.
   Record its SHA-256 with `sousbot task planner-view <task> <view-file>` before
   starting the advisor. Resolve a refusal before continuing; never change the view
   afterward or include it in the advisor's inputs.
2. Build `.sousbot/planner/build-questions/<task>-q<n>/` with only the question,
   copies of its evidence and that task's entries copied from `state.json` and the
   run log. No planner notes, interview transcripts, other checkpoints or secrets.
   The advisor may read only this folder, the task's allowed run files and its
   worktree under `advisor.md`'s read-only limits; it runs no commands there.
3. Start the advisor with only `build question: <folder>`. Save its answer unchanged
   at `<run folder>/advisor/<task>-q<n>.md`, with its reason and rejected option.
4. After the advisor answers, the planner compares the two; a difference goes to
   the owner with both views and their reasons, with no default. Otherwise record
   the answer using `sousbot task decide <id> <decision-file>` with
   `decided_by: advisor`, `advisor_reason`, `advisor_rejected` and `advisor_report`
   (the saved answer's path). The runner records it in the run log and on the PR
   when one exists; if posting fails, resolve it and retry the same decision.

## Questions the owner decides

Go to the owner instead, with the advisor's recommendation, reason and risk, when
it is BUSINESS or unsure, changes a guard, the charter or a one-way door, cannot
be undone (state plainly what cannot be undone), or would accept or defer a finding
from the runner's Codex reviewer or from Codex on GitHub. Never let the advisor
record these as its own decisions. Apply `review.md` before showing the owner a question.
Options-first questions carry no pick from either until the owner answers.
A triage holding a finding with `advisor_decision` above 0 goes to the owner with
both views, at any priority, including an unknown decision number. Do not default
any disagreement between planner and advisor or reviewer and advisor.
The owner reverses a build-time decision before the merge through an owner fix round
or the answer to the pending question, and after the merge through change course or a new task.
Durable advisor decisions become records only through a planning or change-course docs PR,
with `Decided by: advisor` and `Source:` naming the brief's Advisor decisions or that PR.

## Brakes

On a brake other than `secret`, build the build-question folder above with the
brake's record and the actions the runner allows. Record the independent planner
view before starting the advisor, as above. Start the `build question: <folder>`
line and save the answer unchanged at `<run folder>/advisor/<task>-q<n>.md`.
The advisor gives a recommendation only, choosing one allowed action; the owner decides.
Compare the views and show the recommendation before the owner decides, with both
views and reasons if they differ. The advisor never acts on a brake. Wait for the
owner to resolve the brake, then use task start to resume; never bypass it.
On a `secret` brake, never start the advisor or copy secret evidence into a folder;
stop for the owner under the runner's secret-brake rules.
