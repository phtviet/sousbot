"""A fake `gh` for offline tests: `gh api` against a JSON state file.

The state file (FAKE_GH_STATE) holds pulls and comments. Each call is
appended to FAKE_GH_LOG. A "fail" list in the state makes matching calls fail
a number of times, for retry tests:

    {"fail": [{"method": "GET", "path": "pulls", "times": 2, "message": "HTTP 502"}]}

`gh api graphql` answers the review-threads query from "threads" in the state
(GraphQL nodes: id, isResolved, comments.nodes with databaseId and body) and
marks a thread resolved for the resolveReviewThread mutation. A reply posted to
`pulls/<n>/comments/<id>/replies` is added to the thread that `<id>` starts.
"""

import json
import base64
import os
import subprocess
import sys
from pathlib import Path


def load() -> dict:
    return json.loads(Path(os.environ["FAKE_GH_STATE"]).read_text(encoding="utf-8"))


def save(state: dict) -> None:
    Path(os.environ["FAKE_GH_STATE"]).write_text(json.dumps(state, indent=2), encoding="utf-8")


def log(entry: dict) -> None:
    path = os.environ.get("FAKE_GH_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")


def fail(message: str) -> int:
    sys.stderr.write(f"gh: {message}\n")
    return 1


def main() -> int:
    args = sys.argv[1:]
    if args[:1] != ["api"]:
        return fail(f"fake gh supports only api, not {args}")
    method, path, fields, payload = "GET", None, {}, None
    include = False  # Fake response format version 2.
    i = 1
    while i < len(args):
        arg = args[i]
        if arg == "-X":
            method = args[i + 1]
            i += 2
        elif arg in ("-f", "-F", "--raw-field", "--field"):
            key, _, value = args[i + 1].partition("=")
            fields[key] = value
            i += 2
        elif arg == "--input":
            payload = json.loads(Path(args[i + 1]).read_text(encoding="utf-8"))
            i += 2
        elif arg == "--include":
            include = True
            i += 1
        elif path is None:
            path = arg
            i += 1
        else:
            return fail(f"unexpected argument {arg}")
    log({"method": method, "path": path, "fields": fields, "payload": payload,
         "include": include})

    state = load()
    for rule in state.get("fail", []):
        if rule.get("times", 0) > 0 and rule.get("method", method) == method and rule.get("path", "") in path:
            rule["times"] -= 1
            save(state)
            if "stdout" in rule:
                sys.stdout.write(rule["stdout"])
            if rule.get("exit_code") == 0:
                return 0
            if "stderr" in rule:
                sys.stderr.write(rule["stderr"])
                return 1
            return fail(rule.get("message", "HTTP 502: Bad Gateway"))

    if path == "graphql":
        return graphql(state, payload or {})

    parts = path.strip("/").split("/")
    if len(parts) < 4 or parts[0] != "repos":
        return fail("Not Found (HTTP 404)")
    rest = parts[3:]
    pulls = state.setdefault("pulls", [])

    def page(items):
        start = (int(fields.get("page", "1")) - 1) * int(fields.get("per_page", "100"))
        return items[start:start + int(fields.get("per_page", "100"))]

    # Contents/commit stand-in format version 1.
    if rest == ["commits", "heads", "main"] and method == "GET":
        print(json.dumps({"sha": state.get("main_sha", "main-head")}))
        return 0
    if rest[0] == "contents" and method == "GET":
        name = "/".join(rest[1:])
        contents = state.get("contents", {})
        if name in contents and isinstance(contents[name], str):
            print(json.dumps({"encoding": "base64", "content":
                              base64.b64encode(contents[name].encode("utf-8")).decode("ascii")}))
            return 0
        entries = [{"name": k[len(name) + 1:], "path": k, "type": "file" if isinstance(v, str) else "dir"}
                   for k, v in contents.items() if k.startswith(name + "/")
                   and "/" not in k[len(name) + 1:]]
        if entries:
            print(json.dumps(entries))
            return 0
        return fail("Not Found (HTTP 404)")

    if len(rest) == 3 and rest[0] == "commits":
        if rest[2] == "status":
            print(json.dumps(state.get("ci", {"state": "pending", "statuses": []})))
            return 0
        if rest[2] == "statuses":
            print(json.dumps(page(state.get("ci", {}).get("statuses", []))))
            return 0
        if rest[2] == "check-runs":
            print(json.dumps({"check_runs": page(state.get("checks", {}).get("check_runs", []))}))
            return 0
    if len(rest) == 3 and rest[0] == "issues" and rest[2] == "reactions":
        print(json.dumps(page(state.get("reactions", []))))
        return 0
    if len(rest) == 3 and rest[0] == "pulls" and rest[2] == "comments":
        print(json.dumps(page(state.get("review_comments", []))))
        return 0
    if len(rest) == 5 and rest[0] == "pulls" and rest[2] == "comments" and rest[4] == "replies":
        root = int(rest[3])
        thread = next((t for t in state.get("threads", [])
                       if t["comments"]["nodes"] and t["comments"]["nodes"][0]["databaseId"] == root), None)
        if method != "POST" or thread is None:
            return fail("Not Found (HTTP 404)")
        reply = {"databaseId": 5000 + len(state.get("replies", [])), "body": payload["body"]}
        thread["comments"]["nodes"].append(reply)
        state.setdefault("replies", []).append({"to": root, "body": payload["body"]})
        save(state)
        print(json.dumps({"id": reply["databaseId"], "body": reply["body"]}))
        return 0
    if len(rest) == 3 and rest[0] == "pulls" and rest[2] == "merge" and method == "PUT":
        pr = next(p for p in pulls if str(p["number"]) == rest[1])
        state["merge_payload"] = payload
        result = state.get("merge_result", {"merged": True})
        if payload.get("sha") != pr["head"].get("sha"):
            result = {"merged": False, "message": "Head branch was modified"}
        if result.get("merged"):
            pr.update(merged=True, state="closed", merged_at="2026-12-03T00:00:00Z")
        save(state)
        print(json.dumps(result))
        return 0
    if rest[:3] == ["git", "refs", "heads"] and method == "DELETE":
        state.setdefault("deleted_branches", []).append("/".join(rest[3:]))
        save(state)
        return 0

    if rest == ["pulls"] and method == "GET":
        head = fields.get("head", "")
        branch = head.split(":", 1)[1] if ":" in head else head
        wanted = fields.get("state", "open")
        found = [p for p in pulls if (not branch or p["head"]["ref"] == branch)
                 and (wanted == "all" or p["state"] == wanted)]
        print(json.dumps(page([p for p in found if not fields.get("base") or p.get("base", {}).get("ref") == fields["base"]])))
        return 0
    if rest == ["pulls"] and method == "POST":
        for p in pulls:
            if p["head"]["ref"] == payload["head"] and p["state"] == "open":
                return fail("Validation Failed (HTTP 422): a pull request already exists")
        number = state.get("next_number", 1)
        state["next_number"] = number + 1
        # The runner creates a PR from the branch it has just pushed.
        head = subprocess.run(["git", "rev-parse", f"refs/heads/{payload['head']}"],
                              cwd=os.environ.get("FAKE_GH_REPO"), capture_output=True, text=True)
        pr = {
            "number": number, "state": "open", "merged_at": None, "title": payload["title"],
            "body": payload["body"], "head": {"ref": payload["head"],
                "sha": head.stdout.strip() if head.returncode == 0 else ""}, "base": {"ref": payload["base"]},
            "html_url": f"https://github.com/{parts[1]}/{parts[2]}/pull/{number}",
        }
        pulls.append(pr)
        save(state)
        if state.get("pr_answer_lost"):
            return fail("connection reset after creation")
        if include:
            print("HTTP/2.0 201 Created\nContent-Type: application/json\n")
        print(json.dumps(pr))
        return 0
    if len(rest) == 2 and rest[0] == "pulls" and method in ("GET", "PATCH"):
        for p in pulls:
            if str(p["number"]) == rest[1]:
                if method == "PATCH":
                    p["body"] = payload["body"]
                    save(state)
                print(json.dumps(p))
                return 0
        return fail("Not Found (HTTP 404)")
    if len(rest) == 3 and rest[0] == "issues" and rest[2] == "comments":
        comments = state.setdefault("comments", {}).setdefault(rest[1], [])
        if method == "POST":
            comment = {"id": 1000 + sum(len(c) for c in state["comments"].values()), "body": payload["body"],
                       "created_at": state["comment_created_at"],
                       "user": {"login": state["comment_author"]}}
            comments.append(comment)
            save(state)
            print(json.dumps(comment))
            return 0
        print(json.dumps(page(comments)))
        return 0
    return fail("Not Found (HTTP 404)")


def graphql(state: dict, payload: dict) -> int:
    query, variables = payload.get("query", ""), payload.get("variables", {})
    threads = state.setdefault("threads", [])
    if "resolveReviewThread" in query:
        thread = next((t for t in threads if t["id"] == variables.get("thread")), None)
        if thread is None:
            print(json.dumps({"data": None, "errors": [{"message": "Could not resolve to a node"}]}))
            return 1
        thread["isResolved"] = True
        state.setdefault("resolved", []).append(thread["id"])
        save(state)
        print(json.dumps({"data": {"resolveReviewThread": {"thread": {"id": thread["id"], "isResolved": True}}}}))
        return 0
    if "reviewThreads" in query:
        page = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": threads}
        print(json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}}))
        return 0
    return fail("fake gh: unsupported graphql query")


if __name__ == "__main__":
    sys.exit(main())
