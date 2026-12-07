"""Read-only preflight for owner acceptance and local dependency handoff."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from harness import git


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def metadata(text):
    lines = text.replace("\r\n", "\n").split("\n")
    if lines[0].startswith("# "):
        lines = lines[1:]
        if lines[:1] == [""]:
            lines = lines[1:]
    header = []
    for line in lines:
        if not (line.startswith(" ") or re.match(r"[A-Z][A-Z0-9_ -]*:", line)):
            break
        header.append(line)
    return "\n".join(header)


def field(text, key):
    values = re.findall(r"^" + key + r":([^\n]*(?:\n [^\n]*)*)", text, re.M)
    require(len(values) == 1, f"missing or ambiguous {key}")
    return values[0].removeprefix(" ")


def current_candidate(root, owner):
    head = git(root, "rev-parse", "HEAD").decode().strip()
    status = git(root, "status", "--porcelain").decode().rstrip("\n")
    if field(owner, "CANDIDATE").startswith("sha:"):
        require(not status, "dirty SHA candidate")
        return "sha:" + head
    base = field(owner, "BASE")
    require(re.fullmatch("[0-9a-f]{40}", base), "expected full BASE")
    diff = git(root, "diff", "--binary", base)
    digest = subprocess.check_output(["git", "hash-object", "--stdin"], cwd=root, input=diff)
    lines = ["fingerprint", f"  base_sha: {base}", f"  head_sha: {head}", "  status: |-"]
    lines.extend("    " + line for line in status.splitlines())
    lines.extend(["  diff_hash: " + digest.decode().strip(), "  untracked:"])
    for name in git(root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")[:-1]:
        path = name.decode()
        require("\n" not in path and "\r" not in path, "multiline path")
        blob = git(root, "hash-object", "--", path).decode().strip()
        lines.append(f"    - {path}: {blob}")
    return "\n".join(lines)


def records(orca, run, command, key, *filters):
    args = [orca, "orchestration", command, "--environment", "local", "--run", run,
            *filters, "--json", "--full"]
    reply = json.loads(subprocess.check_output(args))
    require(reply["ok"] is True and reply["result"]["runId"] == run, "invalid Run response")
    rows = reply["result"][key]
    require(isinstance(rows, list), f"invalid {key} response")
    return rows


def check(args):
    root = Path.cwd().resolve()
    require(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() == root,
            "start in candidate worktree root")
    rows = records(args.orca, args.run, "task-list", "tasks")

    def task(task_id, role):
        matches = [r for r in rows if r["id"] == task_id and r["run_id"] == args.run]
        require(len(matches) == 1, f"missing or ambiguous {role} task")
        row = matches[0]
        header = metadata(row["spec"])
        require(field(header, "ROLE") == role, f"wrong role for {task_id}")
        return row["status"], header

    if args.phase == "handoff":
        require(args.sha and re.fullmatch("[0-9a-f]{40}", args.sha)
                and args.next_worktree and args.gate_task and args.verify_task and args.risk,
                "handoff requires SHA, next worktree, review tasks and risk")
        require(args.risk != "T3" or args.adversarial_task, "T3 requires adversarial PASS")
        candidate = "sha:" + args.sha
        require(current_candidate(root, "CANDIDATE: " + candidate) == candidate,
                "stale predecessor candidate")
        next_root = args.next_worktree.resolve()
        next_top = Path(git(next_root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
        require(next_top == next_root and next_root != root, "expected separate next worktree root")
        common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
        require(Path(git(root, *common).decode().strip()).resolve()
                == Path(git(next_root, *common).decode().strip()).resolve(),
                "next worktree belongs to another repository")
        require(current_candidate(next_root, "CANDIDATE: " + candidate) == candidate,
                "next worktree is not based on verified SHA")
        reviews = [("gate-checker", args.gate_task, "GATE_RESULT"),
                   ("verifier", args.verify_task, "VERDICT")]
        if args.adversarial_task:
            reviews.append(("adversarial-verifier", args.adversarial_task, "VERDICT"))
    else:
        require(args.owner, "owner task is required")
        status, owner = task(args.owner, "owner")
        eligible = ("ready", "pending") if args.phase == "open" else ("blocked",)
        require(status in eligible, f"unexpected owner task status for {args.phase}: {status}")
        candidate = current_candidate(root, owner)
        require(field(owner, "CANDIDATE") == candidate, "stale owner candidate")
        reviews = [("gate-checker", field(owner, "GATE_TASK"), "GATE_RESULT"),
                   ("verifier", field(owner, "VERIFY_TASK"), "VERDICT")]
    for role, task_id, verdict in reviews:
        status, spec = task(task_id, role)
        require(status == "completed", f"incomplete {role}")
        require(field(spec, "CANDIDATE") == candidate, f"stale {role} spec")
        path = (root / field(spec, "REPORT")).resolve()
        require(path.parent == (root / ".harness-orca/reports"), "unexpected report path")
        report = metadata(path.read_text(encoding="utf-8"))
        for key, value in (("ROLE", role), ("TASK", task_id), ("RUN", args.run),
                           ("CANDIDATE", candidate), (verdict, "PASS")):
            require(field(report, key) == value, f"{role} {key} mismatch")
    if args.phase == "handoff":
        print(candidate)
        return
    gates = records(args.orca, args.run, "gate-list", "gates", "--task", args.owner)
    if args.phase == "open":
        require(not gates, "owner task already has a gate")
    else:
        require(len(gates) == 1 and args.gate and gates[0]["id"] == args.gate
                and gates[0]["run_id"] == args.run and gates[0]["task_id"] == args.owner
                and gates[0]["status"] == "pending", "expected pending owner gate")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("open", "accept", "handoff"))
    parser.add_argument("--run", required=True)
    parser.add_argument("--owner")
    parser.add_argument("--gate")
    parser.add_argument("--sha")
    parser.add_argument("--next-worktree", type=Path)
    parser.add_argument("--gate-task")
    parser.add_argument("--verify-task")
    parser.add_argument("--adversarial-task")
    parser.add_argument("--risk", choices=("T1", "T2", "T3"))
    parser.add_argument("--orca", default="orca")
    try:
        check(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as exc:
        print(f"ESCALATE: {exc}", file=sys.stderr)
        return 1
    print("READY")
    return 0


if __name__ == "__main__":
    sys.exit(main())
