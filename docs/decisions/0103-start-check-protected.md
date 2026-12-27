# start check on the stop list

Decision: The code of the start check (`src/sousbot/startcheck.py`) and the test that proves a task cannot start without a passed check (`tests/test_start_gate.py`) are stop files from the merge of brief 0013's planning PR, before either file exists.
Reason: The check guards the order of the briefs. The call sits in the task start code, which is not a stop file, so without the protected test a go task could remove it unseen.
Date: 2026-12-27
Decided by: owner
Source: [0013-project-view-and-main-chat.md: Owner decisions](../briefs/0013-project-view-and-main-chat.md#owner-decisions)
