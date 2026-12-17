# squash before first push

Decision: The review stays before the push: the runner builds, re-checks, reviews, then pushes and opens the PR. Before a task's first push, if the branch has more than one runner commit, the runner replaces them with one commit with the same files, so a commit that failed review is never published; commits after the first push are only added. The runner merges, or asks a person to merge, only when the PR head's files (its git tree) equal the reviewed commit's and the review's findings are none or accepted. Opening the PR before the review, and running the reviewer alongside the re-check in a second worktree, were both considered and dropped.
Reason: Nothing should be published before review. Opening the PR first publishes unreviewed commits; reviewing alongside the re-check saves at most about 4 minutes per review round against a second worktree and two-process state in the runner.
Date: 2026-12-17
Decided by: owner
Source: [0008-faster-tasks.md: Owner decisions](../briefs/0008-faster-tasks.md#owner-decisions)
