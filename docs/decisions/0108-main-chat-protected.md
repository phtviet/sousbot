# the main chat's text is protected and only the owner starts it

Decision: `skills/home/**` is on the stop list from the merge of brief 0013's planning PR. The skill file sets `disable-model-invocation: true`, so that only the owner can start the main chat, and keeps the written rule as well.
Reason: What keeps the main chat from posting unapproved text, or from acting on what it reads, is its text alone, so a later task must not be able to change that text and its tests on CI and Codex only. The written rule stays because other AI tools may ignore the setting, and an older report says that plugin skills ignored it; it is checked by hand.
Date: 2026-12-28
Decided by: owner
Source: [0013-project-view-and-main-chat.md: Owner decisions](../briefs/0013-project-view-and-main-chat.md#owner-decisions)
