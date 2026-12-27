# start check enforced twice

Decision: The check before a brief starts is run when planning starts, by the planner's instructions, and is enforced in `sousbot task start`, by code: a brief with no passed check and no started task is refused. Once a brief has a start-check file, that file alone decides: a dropped, damaged or foreign one refuses even when a task has started. It holds from the merge of the task that builds it (brief 0013, t02).
Reason: Issue #179 asks for the check in code, not in skill text, and an instruction alone can be missed. A started task must not cancel a drop. Rejected: instructions only; deleting task records on a drop, which destroys run evidence.
Date: 2026-12-28
Decided by: advisor
Source: [0013-project-view-and-main-chat.md: Advisor decisions](../briefs/0013-project-view-and-main-chat.md#advisor-decisions)
