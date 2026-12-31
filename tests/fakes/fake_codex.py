"""A fake `codex` for offline tests.

`codex exec` reads the prompt from stdin, finds the role on its first line
("Role: builder"), takes the next canned response for that role from the
scenario file named by FAKE_CODEX_SCENARIO, and prints JSONL events like the
real Codex. Each call is appended to FAKE_CODEX_LOG.

A response may hold:
  "write":     {"relative/path": "content"} files to write in the --cd folder
  "commands":  [["command text", exit_code], ...] reported as command events
  "output":    the final JSON object (default: a done handoff)
  "raw_output": the final message as text, used instead of "output"
  "exit_code": the process exit code (default 0)
  "events":    extra JSON events, including turn.failed and error
  "sleep":     seconds to wait before finishing
  "silent":    true to print no events at all

`codex sandbox -P :workspace -C <dir> -- <cmd...>` runs the command in <dir>
with FAKE_SANDBOXED=1, unless the scenario has "sandbox": "unavailable".
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_OUTPUT = {
    "status": "done",
    "summary": "Did the work.",
    "files_changed": [],
    "claims": [],
    "questions": [],
    "follow_ups": [],
    "findings": [],
    "door": "two-way",
    "blast_radius": "Small.",
}


def load_scenario() -> dict:
    path = os.environ.get("FAKE_CODEX_SCENARIO")
    if not path or not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def take_response(role: str) -> dict:
    path = os.environ.get("FAKE_CODEX_SCENARIO")
    scenario = load_scenario()
    queue = scenario.get(role, [])
    counts_path = Path(path + ".counts") if path else None
    counts = {}
    if counts_path and counts_path.exists():
        counts = json.loads(counts_path.read_text(encoding="utf-8"))
    index = counts.get(role, 0)
    counts[role] = index + 1
    if counts_path:
        counts_path.write_text(json.dumps(counts), encoding="utf-8")
    if index < len(queue):
        return queue[index]
    return scenario.get(f"{role}_default", {})


def log(entry: dict) -> None:
    path = os.environ.get("FAKE_CODEX_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")


def option(args: list, *names: str) -> str | None:
    for i, arg in enumerate(args):
        if arg in names and i + 1 < len(args):
            return args[i + 1]
    return None


def emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def run_exec(args: list) -> int:
    if os.environ.get("FAKE_CODEX_NO_STDIN"):
        log({"argv": args, "role": "no-stdin", "pid": os.getpid()})
        time.sleep(float(os.environ["FAKE_CODEX_NO_STDIN"]))
        return 0
    prompt = sys.stdin.read()
    first = prompt.splitlines()[0] if prompt else ""
    role = first.split(":", 1)[1].strip() if first.startswith("Role:") else "unknown"
    workdir = Path(option(args, "--cd", "-C") or ".")
    # Tests may stop the worker as soon as its call is visible. Reserve the
    # response first so a fresh worker cannot consume the stopped one's turn.
    response = take_response(role)
    log({"argv": args, "cwd": os.getcwd(), "role": role, "prompt": prompt, "pid": os.getpid(),
         "env": {k: v for k, v in os.environ.items()
                 if k.startswith(("UV_", "SOUSBOT_")) or k in ("PATH", "TEMP", "TMP")}})
    if response.get("silent"):
        time.sleep(response.get("sleep", 0))
        return response.get("exit_code", 0)

    emit({"type": "thread.started", "thread_id": "fake-thread"})
    emit({"type": "turn.started"})
    if response.get("spawn"):
        subprocess.run(response["spawn"])  # starts a tool that outlives this worker
    for rel, content in response.get("write", {}).items():
        target = workdir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    for n, (command, code) in enumerate(response.get("commands", [])):
        item = {"id": f"c{n}", "type": "command_execution", "command": command, "status": "in_progress"}
        emit({"type": "item.started", "item": item})
        emit({"type": "item.completed", "item": dict(item, exit_code=code,
              status="completed" if code == 0 else "failed")})
    time.sleep(response.get("sleep", 0))
    if "raw_output" in response:
        text = response["raw_output"]
    else:
        text = json.dumps(dict(DEFAULT_OUTPUT, **response.get("output", {})))
    emit({"type": "item.completed", "item": {"id": "m", "type": "agent_message", "text": text}})
    for event in response.get("events", []):
        emit(event)
    emit({"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 10, "output_tokens": 20}})
    last = option(args, "--output-last-message", "-o")
    if last:
        Path(last).write_text(text, encoding="utf-8")
    return response.get("exit_code", 0)


def run_sandbox(args: list) -> int:
    scenario = load_scenario()
    log({"argv": args, "cwd": os.getcwd(), "role": "sandbox"})
    if scenario.get("sandbox") == "unavailable":
        sys.stderr.write("error: sandbox is not available on this system\n")
        return 1
    workdir = option(args, "--cd", "-C") or "."
    command = args[args.index("--") + 1:]
    env = dict(os.environ, FAKE_SANDBOXED="1")
    return subprocess.run(command, cwd=workdir, env=env).returncode


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["exec"]:
        if "resume" in args:
            sys.stderr.write("fake codex: resume is not allowed in sousbot\n")
            return 2
        return run_exec(args)
    if args[:1] == ["sandbox"]:
        return run_sandbox(args)
    if args[:1] == ["--version"]:
        print("codex-cli 0.0.0-fake")
        return 0
    sys.stderr.write(f"fake codex: unsupported arguments {args}\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
