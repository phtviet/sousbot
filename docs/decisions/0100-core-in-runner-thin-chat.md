# core in the runner, a thin chat

Decision: The project's status, the check before a brief starts and the record of the owner's answers live in the runner and in plain files. The main chat only calls them: it explains, talks a question through and drafts replies. From a plain terminal, with no AI running, the owner can see where the project stands and what waits. `sousbot status` never says that nothing waits; it says that no saved questions are open on this computer, and when the run last moved.
Reason: The owner may move to another AI tool, and a chat's memory or prompt cannot be the only place a project's state lives. A status that says nothing waits would be wrong whenever a question was not saved.
Date: 2026-12-27
Decided by: owner
Source: [0013-project-view-and-main-chat.md: Owner decisions](../briefs/0013-project-view-and-main-chat.md#owner-decisions)
