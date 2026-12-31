"""The step engine for one task (R10, R12, R17).

Steps: build, recheck, review, then the planner's triage through
`sousbot task decide`, fix, recheck and review again. After review passes the
runner pushes the task branch, opens the PR and posts each handoff on it.

The engine runs until the task needs the planner, stops, fails or reaches a
step it does not handle, and then returns. Its progress lives in the run's
state.json, so a later call carries on from the recorded step.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from sousbot import github, gitops, merge, notify
from sousbot.brakes import (
    BRAKE_BUDGET,
    BRAKE_FIX_ROUNDS,
    BRAKE_STOP_FILE,
    BRAKE_USAGE_LIMIT,
    budget_reason,
    fix_round_reason,
    stop_file_reason,
    usage_limit_wait,
)
from sousbot.events import parse_events_file
from sousbot.github import GitHubError
from sousbot.handoff import build_handoff, render_markdown
from sousbot.prbody import advisor_decisions, pr_body, pr_title, render_advisor_decisions
from sousbot.prompts import builder_prompt, fixer_prompt, reviewer_prompt
from sousbot.recheck import apply_level, check_handoff, recheck
from sousbot.state import RunStore, iso, now, parse_iso, worker_run_record
from sousbot.stall import LikelyStall, StallWatch
from sousbot.stoplist import SousbotConfig
from sousbot.tasks import Task, TaskList
from sousbot.worker import Worker, WorkerError, WorkerRequest
from sousbot.worktree import task_env  # offline, and on Windows the worktree's own uv and Python

RUNNING = "running"
NEEDS_PLANNER = "needs_planner"
DONE = "done"
STOPPED = "stopped"
FAILED = "failed"
STATUSES = (RUNNING, NEEDS_PLANNER, DONE, STOPPED, FAILED)

DECISIONS = ("fix", "accept", "retry", "stop", "owner")
WORKER_TIMEOUT_S = 3 * 60 * 60


HANDOFF_MARKER = "<!-- sousbot-handoff:{run}/{stem} -->"
HANDOFF_MARKER_RE = re.compile(r"<!-- sousbot-handoff:[^/ ]+/([^ ]+) -->")


class DecisionError(Exception):
    """A planner decision that does not fit the task's state."""


def _matching_paths(directory: Path, pattern: str) -> list[Path]:
    """List matching names; only a missing directory counts as empty."""
    try:
        with os.scandir(directory) as entries:
            return sorted(Path(entry.path) for entry in entries if Path(entry.name).match(pattern))
    except FileNotFoundError:
        return []


def worker_runs_counted(store: RunStore) -> int:
    """Worker runs in the run log, plus finished ones still waiting for their recheck."""
    pending = sum(1 for t in store.read_state()["tasks"].values() if isinstance(t, dict) and t.get("pending_record"))
    return store.worker_runs_used() + pending


@dataclass
class Engine:
    repo_root: Path
    tasks: TaskList
    task: Task
    store: RunStore
    config: SousbotConfig
    worktree: Path
    worker: Worker
    use_sandbox: bool = True
    worker_timeout_s: float | None = WORKER_TIMEOUT_S
    test_timeout_s: float = 30 * 60
    handlers: dict[str, Callable[[dict], None]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.handlers = {
            "build": self.step_build,
            "recheck": self.step_recheck,
            "review": self.step_review,
            "fix": self.step_fix,
            "push": self.step_push,
            "pr": self.step_pr,
            "pr_open": lambda state: merge.step_merge(self, state),
            "merged_cleanup": self.step_merged_cleanup,
            **self.handlers,
        }

    # helpers

    @property
    def task_id(self) -> str:
        return self.task.id

    def state(self) -> dict:
        state = self.store.task_state(self.task_id)
        if state is None:
            raise RuntimeError(f"no state for task {self.task_id}")
        return state

    def update(self, **changes: object) -> dict:
        return self.store.update_task(self.task_id, **changes)

    def stop(
        self, reason: str, brake: str | None = None, resume_step: str | None = None, **changes: object
    ) -> None:
        if brake:
            self.store.append_log({"type": "brake", "task": self.task_id, "brake": brake,
                                   "reason": reason, "at": iso(now())})
        else:
            self.store.append_log({"type": "stop", "task": self.task_id,
                                   "reason": reason, "notify": True, "at": iso(now())})
        self.update(status=STOPPED, reason=reason, brake=brake, resume_step=resume_step, worker=None,
                    **changes)

    def needs_planner(self, kind: str, detail: str, findings: list[dict] | None = None) -> None:
        state = self.state()
        self.update(
            status=NEEDS_PLANNER,
            needs={
                "kind": kind,
                "detail": detail,
                "step": state["step"],
                "findings": findings or [],
                "since": iso(now()),
            },
            worker=None,
        )

    # the loop

    def run(self) -> dict:
        """Advance the task until it needs the planner or reaches an end."""
        token = uuid.uuid4().hex
        self.update(pid=os.getpid(), runner=token)
        advanced = False
        while True:
            state = self.state()
            if state.get("status") != RUNNING:
                if advanced and state.get("status") == FAILED:
                    self.store.append_log({"type": "failed", "task": self.task_id,
                                           "error": state.get("error") or "unknown error",
                                           "notify": True, "at": iso(now())})
                notify.sync(self.store)
                self.store.write_summary()
                return state
            if state.get("runner") != token:
                # A planner decision or another runner took the task over.
                return state
            step = state.get("step", "build")
            reason = stop_file_reason(self.repo_root)
            if reason:
                self.stop(reason, brake=BRAKE_STOP_FILE, resume_step=step)
                continue
            waiting = state.get("usage_limit")
            if waiting:
                remaining = (parse_iso(waiting["until"]) - now()).total_seconds()
                if remaining > 0:
                    time.sleep(min(5, remaining))
                    continue
                self.update(usage_limit=None)
                state = self.state()
            handler = self.handlers.get(step)
            advanced = True
            if handler is None:
                self.update(status=FAILED, error=f"unknown step {step!r}")
                continue
            try:
                handler(state)
            except (WorkerError, gitops.GitError, GitHubError, OSError) as exc:
                self.update(status=FAILED, error=f"{step}: {exc}", worker=None)
            except Exception as exc:  # noqa: BLE001 - recorded for the planner, never silent
                self.update(status=FAILED, error=f"{step}: {type(exc).__name__}: {exc}", worker=None)

    # workers

    def run_worker(self, state: dict, role: str, prompt: str) -> tuple[dict | None, object] | None:
        """Run one worker. Returns (output or None, result), or None when a brake stopped it."""
        used = worker_runs_counted(self.store)
        reason = budget_reason(used, self.tasks.worker_run_budget)
        if reason:
            self.stop(reason, brake=BRAKE_BUDGET, resume_step=state["step"])
            return None
        attempt = int(state.get("attempt", 0)) + 1
        name = f"{self.task_id}-{used + 1:02d}-{role}"
        request = WorkerRequest(
            role=role,
            task_id=self.task_id,
            prompt=prompt,
            workdir=self.worktree,
            out_dir=self.store.workers_dir,
            name=name,
            env=task_env(self.worktree),
            timeout_s=self.worker_timeout_s,
            on_start=lambda pid: self.update(worker_pid=pid),
        )
        self.update(
            attempt=attempt,
            worker={
                "role": role,
                "name": name,
                "events": str(request.events_path),
                "started_at": iso(now()),
            },
        )
        started = now()
        watch = StallWatch(request.events_path, started)

        def poll() -> None:
            detail = watch.check(now())
            if detail:
                raise LikelyStall(detail)

        try:
            result = self.worker.run(request, on_poll=poll)
        except LikelyStall as exc:
            events = parse_events_file(request.events_path)
            self.store.append_log(worker_run_record(
                role=role, task=self.task_id, start=started, end=now(), turns=events.turns,
                input_tokens=events.input_tokens, output_tokens=events.output_tokens,
                exit="likely stall", verified="n/a" if role == "reviewer" else "no",
                planned_files=self.task.files, actual_files=self.actual_files(state)))
            self.update(worker_pid=None)
            self.needs_planner("stall", exc.detail["detail"])
            needs = self.state()["needs"]
            self.update(needs={**needs, **exc.detail})
            return None
        self.update(worker_pid=None)
        if result.usage_limit is not None:
            limit = result.usage_limit
            self.store.append_log(worker_run_record(
                role=role, task=self.task_id, start=result.start, end=result.end,
                turns=result.events.turns, input_tokens=result.events.input_tokens,
                output_tokens=result.events.output_tokens, exit="usage limit",
                verified="n/a" if role == "reviewer" else "no",
                planned_files=self.task.files, actual_files=self.actual_files(state)))
            gitops.discard_changes(self.worktree)
            retries = int(state.get("usage_limit_retries", 0))
            self.update(attempt=attempt - 1, worker=None, usage_limit_retries=retries + 1)
            detail = "usage limit: " + limit.message
            if limit.reset is not None:
                detail += f" (reset {iso(limit.reset)})"
            reason = budget_reason(worker_runs_counted(self.store), self.tasks.worker_run_budget)
            if reason:
                self.stop(reason + "; " + detail, brake=BRAKE_BUDGET, resume_step=state["step"],
                          usage_limit=None)
                return None
            until = usage_limit_wait(limit.reset, result.end, now(), retries)
            if until is None:
                self.stop(detail, brake=BRAKE_USAGE_LIMIT, resume_step=state["step"], usage_limit=None)
            else:
                self.update(usage_limit={"until": iso(until), "retry": retries + 1})
            return None
        output, errors, retry = check_handoff(result.last_message, attempt)
        if output is not None and (result.timed_out or result.exit_code != 0):
            # A handoff from a run that failed is not trusted, however valid it looks.
            output, errors = None, [f"$: the worker run ended with {result.exit_text}"]
            retry = attempt < 2
        record = worker_run_record(
            role=role,
            task=self.task_id,
            start=result.start,
            end=result.end,
            turns=result.events.turns,
            input_tokens=result.events.input_tokens,
            output_tokens=result.events.output_tokens,
            exit=result.exit_text,
            verified="n/a" if role == "reviewer" else "no",
            planned_files=self.task.files,
            actual_files=self.actual_files(state),
        )
        if output is None:
            self.store.append_log(record)
            gitops.discard_changes(self.worktree)
            if retry:
                self.update(worker=None, last_invalid=errors[:5])
            else:
                self.stop(
                    f"{role} gave an invalid handoff twice: " + "; ".join(errors[:3]),
                    brake="invalid_handoff",
                )
            return output, result
        if role == "reviewer":
            self.store.append_log(record)
        else:
            # The verified field is known only after the runner's recheck.
            self.update(pending_record=record)
        return output, result

    def actual_files(self, state: dict) -> list[str]:
        """Task diff including uncommitted changes, before an invalid run is discarded."""
        tracked = gitops.git(
            self.worktree, "diff", "--name-only", "--no-renames", "-z", state["base_sha"],
        ).stdout
        untracked = gitops.git(
            self.worktree, "ls-files", "--others", "--exclude-standard", "-z",
        ).stdout
        return sorted({path for path in (tracked + untracked).split("\0") if path})

    def save_handoff(self, handoff: dict) -> str:
        self.store.ensure()
        existing = _matching_paths(self.store.handoffs_dir, f"{self.task_id}-*.json")
        stem = f"{self.task_id}-{len(existing) + 1:02d}-{handoff['role']}"
        json_path = self.store.handoffs_dir / f"{stem}.json"
        json_path.write_text(json.dumps(handoff, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (self.store.handoffs_dir / f"{stem}.md").write_text(render_markdown(handoff), encoding="utf-8")
        handoffs = list(self.state().get("handoffs", []))
        handoffs.append(stem)
        self.update(handoffs=handoffs, level=(
            "stop" if handoff["door"] == "one-way" else self.state().get("level", self.task.level)
        ))
        return stem

    def _maker_step(self, state: dict, role: str, prompt: str) -> None:
        """A builder or fixer run, then on to the recheck."""
        fix_round = int(state.get("fix_round", 0))
        round_bases = dict(state.get("round_bases", {}))
        if str(fix_round) not in round_bases:
            # Persist before the worker starts, and keep it across retries.
            # Owner commits have already been brought in before entering this step.
            round_bases[str(fix_round)] = gitops.head_sha(self.worktree)
            self.update(round_bases=round_bases)
        ran = self.run_worker(state, role, prompt)
        if ran is None:
            return
        output, result = ran
        if output is None:
            return  # retried on the next loop, or stopped
        gitops.commit_all(self.worktree, f"{self.task_id}: {role} (fix round {fix_round})")
        self.update(
            step="recheck",
            attempt=0,
            worker=None,
            pending={
                "role": role,
                "attempt": int(self.state().get("attempt", 1)),
                "output": output,
                "events": str(result.events_path),
                "worker_exit": result.exit_text,
            },
        )

    # steps

    def step_merged_cleanup(self, state: dict) -> None:
        slug = github.repo_slug(self.repo_root)
        pr = github.get_pr(slug, int(state["pr"]["number"]))
        if not pr.merged:
            raise GitHubError("cannot resume cleanup: PR is not merged")
        merge._cleanup(self, slug, pr)

    def step_build(self, state: dict) -> None:
        prompt = builder_prompt(self.task, self.tasks.brief, self.worktree)
        ruling = state.get("ruling")
        if ruling:
            prompt += f"\n## The planner's ruling\n\n{ruling}\n"
        self._maker_step(state, "builder", prompt)

    def step_fix(self, state: dict) -> None:
        pending = state.get("pending_fix") or {}
        rulings = [pending.get("ruling") or "", state.get("ruling") or ""]
        ruling = "\n\n".join(dict.fromkeys(r for r in rulings if r))
        prompt = fixer_prompt(
            self.task,
            self.tasks.brief,
            state["base_sha"],
            pending.get("findings", []),
            ruling,
            self.worktree,
        )
        self._maker_step(state, "fixer", prompt)

    def step_recheck(self, state: dict) -> None:
        pending = state["pending"]
        log_path = self.store.workers_dir / f"{self.task_id}-recheck-{len(state.get('handoffs', [])) + 1:02d}.log"
        started = now()
        result = recheck(
            self.worktree,
            base=state["base_sha"],
            test_command=self.task.test_command,
            stop_globs=self.config.stop_files,
            env=task_env(self.worktree),
            use_sandbox=self.use_sandbox,
            log_path=log_path,
            timeout_s=self.test_timeout_s,
            on_start=lambda pid: self.update(worker_pid=pid),  # stopped by task start if we die
        )
        ended = now()
        self.store.append_log({
            "type": "recheck", "task": self.task_id, "role": pending["role"],
            "fix_round": int(state.get("fix_round", 0)), "start": iso(started), "end": iso(ended),
            "duration_s": round((ended - started).total_seconds(), 1),
            "test_exit_code": result.test.exit_code, "verified": result.verified,
        })
        self.update(worker_pid=None)
        round_base = state.get("round_bases", {}).get(str(int(state.get("fix_round", 0))))
        round_files = (
            gitops.changed_files(self.worktree, round_base)
            if round_base is not None else result.changed_files
        )
        handoff = build_handoff(
            task=self.task_id,
            role=pending["role"],
            attempt=pending["attempt"],
            fix_round=int(state.get("fix_round", 0)),
            output=pending["output"],
            events=parse_events_file(Path(pending["events"])),
            worker_exit=pending["worker_exit"],
            files_changed=round_files,
            verified_by_runner=result.verified,
            recheck_sandboxed=result.sandboxed,
            test_exit_code=result.test.exit_code,
            stop_files_changed=sorted(result.stop_files),
            secrets_found=[hit.describe() for hit in result.secrets],
        )
        stem = self.save_handoff(handoff)
        record = state.get("pending_record")
        if record:
            self.store.append_log(dict(record, verified=result.verified, actual_files=result.changed_files))
        self.update(
            # save_handoff may have raised the level for a one-way door.
            level=apply_level(self.state().get("level", self.task.level), result.stop_files),
            pending=None,
            pending_record=None,
            last_recheck={
                "verified": result.verified,
                "sandboxed": result.sandboxed,
                "sandbox_note": result.test.sandbox_note,
                "test_exit_code": result.test.exit_code,
                "summary": result.summary(),
                "handoff": stem,
            },
        )
        if result.secrets:
            self.stop(
                "possible secret in the diff: " + ", ".join(h.describe() for h in result.secrets),
                brake="secret",
            )
            return
        if handoff["status"] != "done":
            questions = handoff["questions"] or ["(no question given)"]
            self.needs_planner(
                "ruling",
                f"the {pending['role']} reported {handoff['status']}: " + " | ".join(questions),
            )
            return
        if result.verified != "yes":
            finding = {
                "priority": "P1",
                "advisor_decision": 0,
                "title": "The runner's test run failed",
                "body": f"`{self.task.test_command}` exited with {result.test.exit_code}. "
                f"Last output:\n{result.test.output_tail}",
                "file": "",
                "line": 0,
            }
            self.needs_planner("triage", "the runner's test run did not pass", [finding])
            return
        self.update(step="review", attempt=0)

    def step_review(self, state: dict) -> None:
        recheck_summary = (state.get("last_recheck") or {}).get("summary", "(no recheck yet)")
        prompt = reviewer_prompt(self.task, self.tasks.brief, state["base_sha"], recheck_summary, self.worktree,
                                 advisor_decisions(self.store.read_log(), self.task_id))
        ruling = state.get("ruling")
        if ruling:
            prompt += f"\n## The planner's ruling\n\n{ruling}\n"
        prompt += "\n<!-- sousbot reviewer prompt version 1 -->\n"
        self.store.ensure()
        count = len(_matching_paths(self.store.workers_dir, f"{self.task_id}-reviewer-*.prompt.md"))
        (self.store.workers_dir / f"{self.task_id}-reviewer-{count + 1:02d}.prompt.md").write_text(
            prompt, encoding="utf-8")
        reviewed_commit = gitops.head_sha(self.worktree)
        reviewed_tree = gitops.tree_sha(self.worktree, reviewed_commit)
        self.update(reviewed_commit=reviewed_commit, reviewed_tree=reviewed_tree,
                    reviewed_handoff=None, review_accepted=None)
        ran = self.run_worker(state, "reviewer", prompt)
        if ran is None:
            return
        output, result = ran
        if output is None:
            return
        notes = [f"reviewed commit {reviewed_commit}, tree {reviewed_tree}"]
        if gitops.has_changes(self.worktree):
            gitops.discard_changes(self.worktree)
            notes.append("the reviewer changed files; the runner discarded the changes")
        handoff = build_handoff(
            task=self.task_id,
            role="reviewer",
            attempt=int(self.state().get("attempt", 1)),
            fix_round=int(state.get("fix_round", 0)),
            output=output,
            events=result.events,
            worker_exit=result.exit_text,
            files_changed=[],
        )
        handoff["claims"].extend(f"runner note: {n}" for n in notes)
        stem = self.save_handoff(handoff)
        self.update(reviewed_handoff=stem)
        self.update(attempt=0, worker=None)
        if handoff["status"] != "done":
            questions = handoff["questions"] or ["(no question given)"]
            self.needs_planner("ruling", "the reviewer reported " + handoff["status"] + ": " + " | ".join(questions))
            return
        if handoff["findings"]:
            self.needs_planner("triage", f"the review has {len(handoff['findings'])} finding(s)", handoff["findings"])
            return
        self.update(step="push", review_passed_at=iso(now()))

    def review_settled(self, state: dict) -> bool:
        """Only the latest completed review, or its planner acceptance, counts."""
        reviews = [(stem, h) for stem in state.get("handoffs", [])
                   if (h := self.load_handoff(stem))["role"] == "reviewer"]
        if not reviews:
            return False
        stem, review = reviews[-1]
        return (stem == state.get("reviewed_handoff") and review["status"] == "done"
                and (not review["findings"] or state.get("review_accepted") == stem))

    def push_check(self, state: dict, sha: str) -> str | None:
        if not state.get("reviewed_tree") or gitops.tree_sha(self.worktree, sha) != state["reviewed_tree"]:
            return "branch files differ from the reviewed tree; not pushing"
        if not self.review_settled(state):
            return "latest review is not settled; not pushing"
        return None

    def step_push(self, state: dict) -> None:
        """Push the task branch. Only `task/` branches are ever pushed."""
        branch = state.get("branch") or self.tasks.branch(self.task_id)
        if not branch.startswith("task/") or branch.split("/")[-1] in ("main", "master"):
            self.update(status=FAILED, error=f"refusing to push branch {branch!r}")
            return
        current = gitops.git(self.worktree, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if current != branch:
            self.update(status=FAILED, error=f"worktree is on {current!r}, not {branch!r}")
            return
        if gitops.has_changes(self.worktree):
            self.update(status=FAILED, error="dirty worktree; not pushing")
            return
        count = gitops.commits_over_base(self.worktree, state["base_sha"])
        if count == 0:
            self.update(status=FAILED, error="no commit over the task base; not pushing")
            return
        # Persist a prepared push before publishing. If the answer is lost, resume
        # must not rewrite a commit that may already be on the remote.
        first = not state.get("pushed_sha")
        may_be_published = bool(state.get("push_prepared_sha"))
        if first and may_be_published:
            remote = gitops.git(self.worktree, "ls-remote", "origin", f"refs/heads/{branch}").stdout.split()
            may_be_published = bool(remote and (
                remote[0] != state.get("abandoned_remote_sha")
                or remote[0] == state["push_prepared_sha"]))
            prepared = state["push_prepared_sha"]
            if remote and remote[0] == prepared and gitops.head_sha(self.worktree) != prepared:
                prepared_count = int(gitops.git(
                    self.worktree, "rev-list", "--count", f"{state['base_sha']}..{prepared}",
                ).stdout.strip())
                at = iso(now())
                self.update(pushed_sha=prepared, pushed_at=at, codex_started_sha=None)
                self.store.append_log({"type": "push", "task": self.task_id, "sha": prepared,
                                       "commits_over_base": prepared_count, "first": True, "at": at})
                first = False
        if first and not may_be_published and count > 1:
            rounds = ["builder"] + [f"fixer (fix round {i})" for i in range(1, int(state.get("fix_round", 0)) + 1)]
            gitops.squash_before_push(
                self.worktree, branch, state["base_sha"],
                f"{self.task_id}: squashed before first push (rounds: {', '.join(rounds)})",
            )
        lease = None
        last = ""
        for attempt in range(3):
            sha = gitops.head_sha(self.worktree)
            reason = self.push_check(self.state(), sha)
            if reason:
                self.update(status=FAILED, error=reason)
                return
            if gitops.has_changes(self.worktree):
                self.update(status=FAILED, error="dirty worktree; not pushing")
                return
            if lease is None:
                lease = self._abandoned_remote_lease(branch, state)
                if lease is None:
                    return  # _abandoned_remote_lease recorded why
            count = gitops.commits_over_base(self.worktree, state["base_sha"])
            self.update(push_prepared_sha=sha)
            result = gitops.git(
                self.worktree, "push", "-u", *lease, "origin",
                f"{sha}:refs/heads/{branch}", check=False,
            )
            if result.returncode == 0:
                at = iso(now())
                self.update(step="pr", pushed_sha=sha, pushed_at=at, codex_started_sha=None)
                self.store.append_log({"type": "push", "task": self.task_id, "sha": sha,
                                       "commits_over_base": count, "first": first, "at": at})
                return
            last = (result.stderr or result.stdout).strip()
            if "rejected" in last:
                break
            time.sleep(2 * (attempt + 1))
        self.update(status=FAILED, error=f"git push failed: {last}")

    def _abandoned_remote_lease(self, branch: str, state: dict) -> list[str] | None:
        """Extra push arguments, or None when the push must not happen.

        A remote task branch with commits this attempt did not build is replaced
        only when it is exactly the attempt the owner abandoned with `--fresh`
        (its commit was recorded then), and never while an open PR uses it.
        Any other divergence, such as work pushed from another machine, stops here.
        """
        remote = gitops.git(self.worktree, "ls-remote", "origin", f"refs/heads/{branch}").stdout.split()
        if not remote:
            return []
        remote_sha = remote[0]
        known = gitops.git(self.worktree, "cat-file", "-e", f"{remote_sha}^{{commit}}", check=False)
        if known.returncode == 0 and gitops.git(
            self.worktree, "merge-base", "--is-ancestor", remote_sha, "HEAD", check=False
        ).returncode == 0:
            return []  # our own earlier push; a normal push moves it forward
        if remote_sha != state.get("abandoned_remote_sha"):
            self.update(
                status=FAILED,
                error=(
                    f"remote {branch} has commits this attempt did not make ({remote_sha[:12]}); "
                    "not replacing them. If that attempt is abandoned, run sousbot task start "
                    "--fresh to replace it"
                ),
            )
            return None
        pr_state, pr = github.task_pr_state(github.repo_slug(self.repo_root), branch)
        if pr_state == "open":
            self.update(
                status=FAILED,
                error=f"remote {branch} has other commits and an open PR ({pr.url}); not replacing it",
            )
            return None
        self.update(replaced_remote_sha=remote_sha)
        return [f"--force-with-lease=refs/heads/{branch}:{remote_sha}"]

    def step_pr(self, state: dict) -> None:
        """Open or refresh the PR and post every handoff as a comment (R13)."""
        slug = github.repo_slug(self.repo_root)
        branch = state.get("branch") or self.tasks.branch(self.task_id)
        handoffs = [self.load_handoff(stem) for stem in state.get("handoffs", [])]
        decisions = advisor_decisions(self.store.read_log(), self.task_id)
        pr = state.get("pr")
        if not pr:
            created = github.create_pr(
                slug,
                head=branch,
                base="main",
                title=pr_title(self.task),
                body=pr_body(self.task, self.tasks, handoffs, state, decisions),
                on_failure=lambda attempt, status, error: self.store.append_log({
                    "type": "pr_create_failed", "task": self.task_id,
                    "attempt": attempt, "status": status, "error": error, "at": iso(now()),
                }),
            )
            pr = {"number": created.number, "url": created.url}
            self.update(pr=pr)
        else:
            current = github.get_pr(slug, int(pr["number"]))
            if current.state != "open" or current.merged:
                # Closed by the owner since the last try: post nothing more to it.
                self.stop(
                    f"PR {pr['url']} is {'merged' if current.merged else 'closed'}; "
                    "the remaining handoffs were not posted",
                    step="pr_closed",
                )
                return
        posted = list(state.get("posted_handoffs", []))
        unposted = [stem for stem in state.get("handoffs", []) if stem not in posted]
        on_pr: set[str] = set()
        if unposted and state.get("pr"):
            # Resuming: a comment may have been posted with its answer lost, so look
            # at the PR before resending. (A PR opened just now has no comments.)
            on_pr = {
                match.group(1)
                for body in github.comment_bodies(slug, pr["number"])
                for match in [HANDOFF_MARKER_RE.search(body)]
                if match
            }
        for stem in unposted:
            if stem not in on_pr:
                text = (self.store.handoffs_dir / f"{stem}.md").read_text(encoding="utf-8")
                github.comment(slug, pr["number"], f"{text}\n{HANDOFF_MARKER.format(run=self.store.run_id, stem=stem)}\n")
            posted.append(stem)
            self.update(posted_handoffs=posted)
        if state.get("pr"):
            github.update_pr_body(slug, pr["number"], pr_body(self.task, self.tasks, handoffs, state, decisions))
        self.update(step="pr_open")

    def load_handoff(self, stem: str) -> dict:
        return json.loads((self.store.handoffs_dir / f"{stem}.json").read_text(encoding="utf-8"))


# decisions from the planner (`sousbot task decide <id> <file>`)


def apply_decision(
    store: RunStore, task_id: str, decision: dict, *, deliver_by: float | None = None,
) -> dict:
    """Check a planner decision against the task's state, record it and apply it.

    Due map-issue notices are posted by `deliver_by` (a time.monotonic() value).
    """
    state = store.task_state(task_id)
    if state is None:
        raise DecisionError(f"no state for task {task_id}")
    changes = _decision_changes(state, task_id, decision)

    if decision.get("decided_by") == "advisor" and state.get("pr"):
        try:
            github.comment(github.repo_slug(store.repo_root), int(state["pr"]["number"]),
                           "## Advisor decision\n\n" + render_advisor_decisions([decision]))
        except (GitHubError, OSError) as exc:
            raise DecisionError(f"advisor decision comment failed: {exc}") from exc
    needs = state.get("needs") or {}
    if state.get("status") == STOPPED:
        from sousbot.taskcmd import prepare_owner_fix

        changes["base_sha"] = prepare_owner_fix(store.repo_root, task_id, state)
        needs = {"kind": "owner_fix"}
    store.ensure()
    count = len(list(store.decisions_dir.glob(f"{task_id}-*.json")))
    (store.decisions_dir / f"{task_id}-{count + 1:02d}.json").write_text(
        json.dumps({"at": iso(now()), "needs": needs, "decision": decision}, indent=2) + "\n",
        encoding="utf-8",
    )
    waited = 0.0
    if needs.get("since"):
        waited = (now() - parse_iso(needs["since"])).total_seconds()
    store.append_log({
        **decision,
        "decided_by": decision.get("decided_by", "planner"),
        "type": "decision",
        "task": task_id,
        "decision": decision.get("decision"),
        "needs": needs.get("kind"),
        "waited_s": round(waited, 1),
        "at": iso(now()),
    })
    if changes.get("brake") == BRAKE_FIX_ROUNDS:
        store.append_log({"type": "brake", "task": task_id, "brake": BRAKE_FIX_ROUNDS,
                          "reason": changes["reason"], "at": iso(now())})
    elif changes.get("status") == STOPPED:
        store.append_log({"type": "stop", "task": task_id,
                          "reason": changes["reason"], "notify": True, "at": iso(now())})
    result = store.update_task(task_id, **changes)
    if (result.get("needs") or {}).get("kind") == "owner":
        store.append_log({"type": "owner_question", "task": task_id,
                          "needs": result["needs"], "at": iso(now())})
    notify.sync(store, deadline=deliver_by)
    store.write_summary()
    return result


def _check_decision_fields(state: dict, decision: dict) -> None:
    """Validate R6's field contract before any decision has side effects."""
    kind = decision.get("decision")
    if not isinstance(kind, str) or kind not in DECISIONS:
        raise DecisionError(f"decision must be one of {', '.join(DECISIONS)}, not {kind!r}")
    decider = decision.get("decided_by", "planner")
    if not isinstance(decider, str) or decider not in ("planner", "advisor", "owner"):
        raise DecisionError("decided_by must be planner, advisor or owner")
    advisor_fields = {"advisor_reason", "advisor_rejected", "advisor_report"}
    if decider == "advisor":
        if (state.get("needs") or {}).get("kind") == "owner":
            raise DecisionError("advisor cannot answer an owner question; the answer must be the owner's")
        for name in sorted(advisor_fields):
            value = decision.get(name)
            if not isinstance(value, str) or not value.strip():
                raise DecisionError(f"{name} must be non-empty text for an advisor decision")
        if kind == "accept":
            raise DecisionError("advisor cannot accept findings; ask the owner")
    else:
        for name in decision:
            if name.startswith("advisor_"):
                raise DecisionError(f"{name} requires decided_by advisor")
    owner_fix = state.get("status") == STOPPED and kind == "fix"
    needs = state.get("needs") or {}
    if needs.get("kind") == "owner":
        needs = needs.get("pending_needs") or needs
    codex = needs.get("kind") == "triage" and needs.get("step") == "pr_open"
    allowed = {
        "fix": {"findings", "ruling", "later"},
        "accept": {"later"},
        "retry": {"ruling", "later"},
        "stop": {"reason", "later"},
        "owner": {"question", "options", "recommended", "later"},
    }[kind] if not owner_fix else {"changes", "ruling"}
    allowed = allowed | {"decided_by"} | (advisor_fields if decider == "advisor" else set())
    # A fix's reason is checked after indexes, once we know it defers findings.
    if codex and kind in ("accept", "fix") and not owner_fix:
        allowed = allowed | {"reason"}
    for name, value in decision.items():
        if name == "decision":
            continue
        if name not in allowed:
            raise DecisionError(f"{name} is not used by this {kind} decision")
        if name in ("ruling", "reason", "question", "recommended", "decided_by") or name in advisor_fields:
            valid = isinstance(value, str)
        elif name in ("later", "options"):
            valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif name == "findings":
            valid = isinstance(value, list) and all(type(v) is int for v in value)
        else:  # changes
            valid = isinstance(value, list)
        if not valid:
            raise DecisionError(f"{name} has the wrong type")
    if not owner_fix and kind == "fix" and needs.get("kind") == "triage":
        findings = needs.get("findings", [])
        indexes = decision.get("findings", list(range(len(findings))))
        if any(i < 0 or i >= len(findings) for i in indexes):
            raise DecisionError(f"findings must be indexes into the {len(findings)} finding(s)")
        if decider == "advisor" and len(set(indexes)) < len(findings):
            raise DecisionError("advisor cannot defer Codex findings; ask the owner")
        if "reason" in decision and len(set(indexes)) == len(findings):
            raise DecisionError("reason is only used when a Codex triage fix defers findings")
    required = "ruling" if kind == "retry" else "reason" if (
        kind == "stop" or (kind == "accept" and codex)
    ) else None
    if required and not decision.get(required, "").strip():
        raise DecisionError(f"give a {required}: {kind} requires a non-empty {required}")
    if owner_fix:
        for change in decision.get("changes", []):
            if not isinstance(change, dict):
                raise DecisionError("each changes item must be an object with title and body")
            for name, value in change.items():
                if name not in ("title", "body", "file", "line"):
                    raise DecisionError(f"unknown changes field {name}")
                if not (type(value) is int if name == "line" else isinstance(value, str)):
                    if name in ("title", "body"):
                        raise DecisionError("each owner fix change needs a non-empty title and body")
                    raise DecisionError(f"changes field {name} has the wrong type")


def _decision_changes(state: dict, task_id: str, decision: dict) -> dict:
    if state.get("status") == STOPPED:
        if state.get("brake"):
            raise DecisionError(f"task {task_id} is stopped by brake {state['brake']}")
        if state.get("step") != "pr_open":
            raise DecisionError(f"task {task_id} is stopped at step {state.get('step')}, not pr_open")
        if decision.get("decision") != "fix":
            raise DecisionError(f"task {task_id} is stopped at pr_open; only fix is allowed")
        _check_decision_fields(state, decision)
        requested = decision.get("changes")
        if not isinstance(requested, list) or not requested:
            raise DecisionError("owner fix changes must be a non-empty list")
        findings = []
        for change in requested:
            if (not isinstance(change, dict) or any(
                not isinstance(change.get(key), str) or not change[key].strip()
                for key in ("title", "body")
            )):
                raise DecisionError("each owner fix change needs a non-empty title and body")
            findings.append({key: value for key, value in change.items()
                             if key in ("title", "body", "file", "line")} | {"priority": "owner"})
        return _fix_changes(state, {
            "runner": None, "needs": None, "attempt": 0, "ruling": None,
            "reason": None, "brake": None, "resume_step": None,
        }, findings, decision.get("ruling", ""))
    if state.get("status") != NEEDS_PLANNER:
        raise DecisionError(
            f"task {task_id} is {state.get('status')}, not waiting for the planner"
        )
    _check_decision_fields(state, decision)
    kind = decision.get("decision")
    if kind not in DECISIONS:
        raise DecisionError(f"decision must be one of {', '.join(DECISIONS)}, not {kind!r}")
    needs = state.get("needs") or {}
    if (needs.get("kind") == "triage" and kind not in ("owner", "stop")
            and any(f.get("advisor_decision", 0) > 0 for f in needs.get("findings", []))):
        raise DecisionError("advisor disagreement requires an owner question before an answer")
    ruling = decision.get("ruling", "")
    later = decision.get("later", [])
    common = {
        "runner": None,  # the runner that asked for this decision must not carry on
        "needs": None,
        "later": list(state.get("later", [])) + later,
        "attempt": 0,
        "ruling": ruling or None,
    }

    if kind == "owner":
        question = decision.get("question")
        options = decision.get("options")
        recommended = decision.get("recommended")
        if (not isinstance(question, str) or not question.strip() or not isinstance(options, list)
                or len(options) < 2 or not all(isinstance(o, str) and o.strip() for o in options)
                or (recommended is not None and recommended not in options)):
            # A recommendation is optional: one-way doors and direction-setting
            # choices come without one (decision 0082). If given, it must be an option.
            raise DecisionError("owner needs a question and at least two options; "
                                "a recommended option, if given, must be one of them")
        return dict(common, status=NEEDS_PLANNER, needs={
            "kind": "owner", "detail": question, "options": options, "recommended": recommended,
            "since": iso(now()), "step": needs.get("step") or state.get("step"),
            "pending_needs": needs.get("pending_needs") or needs})

    if needs.get("kind") == "owner":
        needs = needs.get("pending_needs") or needs

    if kind == "stop":
        reason = decision["reason"]
        return dict(common, status=STOPPED, reason=f"stopped by the planner: {reason}", brake=None)

    if kind == "retry":
        if needs.get("kind") == "triage":
            # A new fix must go through `fix`, which applies the fix-round limit.
            raise DecisionError("retry answers a ruling; for a triage use fix, accept or stop")
        step = needs.get("step") or state.get("step")
        if step == "recheck":
            step = "fix" if int(state.get("fix_round", 0)) else "build"
        return dict(common, status=RUNNING, step=step)

    if needs.get("kind") != "triage":
        raise DecisionError(f"{kind} needs a triage, but the task needs a {needs.get('kind')}")

    # A triage at pr_open is of Codex's review findings on the PR. Those the planner
    # accepts or defers are recorded by comment id; the merge step replies on each
    # thread with the decision and resolves it, and they no longer block a merge.
    codex = needs.get("step") == "pr_open"
    all_findings = needs.get("findings", [])

    if kind == "accept":
        last = state.get("last_recheck") or {}
        if last.get("verified") != "yes":
            raise DecisionError("cannot accept: the runner's last test run did not pass")
        if codex:
            settled = _settle_codex_findings(state, all_findings, "accept", decision)
            return dict(common, status=RUNNING, step="pr_open", codex_accepted=settled)
        return dict(common, status=RUNNING, step="push", review_accepted=state.get("reviewed_handoff"))

    chosen = decision.get("findings")
    indexes = list(range(len(all_findings)))
    if chosen is not None:
        try:
            indexes = [int(i) for i in chosen]
        except (ValueError, TypeError) as exc:
            raise DecisionError(f"findings must be indexes into the {len(all_findings)} finding(s)") from exc
        if any(i < 0 or i >= len(all_findings) for i in indexes):
            raise DecisionError(f"findings must be indexes into the {len(all_findings)} finding(s)")
    findings = [all_findings[i] for i in indexes]
    extra = {}
    if codex:
        deferred = [f for i, f in enumerate(all_findings) if i not in indexes]
        if deferred:
            extra["codex_accepted"] = _settle_codex_findings(state, deferred, "defer", decision)
    return _fix_changes(state, common, findings, ruling, **extra)


def _fix_changes(state: dict, common: dict, findings: list[dict], ruling: str, **extra) -> dict:
    """Both planner and owner fixes consume the same round limit."""
    next_round = int(state.get("fix_round", 0)) + 1
    reason = fix_round_reason(next_round)
    if reason:
        return dict(common, status=STOPPED, reason=reason, brake=BRAKE_FIX_ROUNDS, **extra)
    return dict(
        common,
        status=RUNNING,
        step="fix",
        fix_round=next_round,
        pending_fix={"findings": findings, "ruling": ruling},
        **extra,
    )


def _settle_codex_findings(state: dict, findings: list[dict], kind: str, decision: dict) -> list[dict]:
    """The task's accepted or deferred Codex findings, with these added.

    Each needs a Codex review comment (the merge step resolves its thread), and
    the decision needs a reason, which is posted on each thread.
    """
    settled = list(state.get("codex_accepted") or [])
    if not findings:
        return settled
    reason = (decision.get("reason") or decision.get("ruling") or "").strip()
    if not reason:
        raise DecisionError(f"to {kind} Codex findings, give a reason; it is posted on each thread")
    known = {item["comment_id"] for item in settled}
    for finding in findings:
        comment_id = finding.get("comment_id")
        if not isinstance(comment_id, int) or isinstance(comment_id, bool):
            raise DecisionError(
                f"cannot {kind} {finding.get('title', 'a finding')!r}: "
                "it has no Codex review comment whose thread can be resolved"
            )
        if comment_id not in known:
            known.add(comment_id)
            settled.append({"comment_id": comment_id, "decision": kind, "reason": reason, "at": iso(now())})
    return settled


def resume_after_brake(store: RunStore, task_id: str) -> dict:
    """Carry on a task stopped by a resumable brake, from the same step."""
    state = store.task_state(task_id)
    if state is None or state.get("status") != STOPPED or not state.get("resume_step"):
        raise DecisionError(f"task {task_id} has no brake to resume from")
    return store.update_task(
        task_id, status=RUNNING, step=state["resume_step"], resume_step=None, brake=None,
        reason=None, runner=None,
        **({"usage_limit_retries": 0} if state.get("brake") == BRAKE_USAGE_LIMIT else {}),
    )


def find_store_for_task(repo_root: Path, task_id: str) -> RunStore | None:
    """The run folder that holds this task, the most recently updated first."""
    runs = repo_root / ".sousbot" / "runs"
    found: list[tuple[str, RunStore]] = []
    if runs.is_dir():
        for folder in runs.iterdir():
            store = RunStore(repo_root, folder.name)
            state = store.task_state(task_id)
            if state is not None:
                found.append((str(state.get("updated_at", "")), store))
    if not found:
        return None
    return max(found, key=lambda item: item[0])[1]
