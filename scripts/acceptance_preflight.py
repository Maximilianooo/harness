"""Read-only coordinator preflight for harness-orca Rule #9 (R-21)."""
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

    status, owner = task(args.owner, "owner")
    eligible = ("ready", "pending") if args.phase == "open" else ("blocked",)
    require(status in eligible, f"unexpected owner task status for {args.phase}: {status}")
    candidate = current_candidate(root, owner)
    require(field(owner, "CANDIDATE") == candidate, "stale owner candidate")
    for role, binding, verdict in (("gate-checker", "GATE_TASK", "GATE_RESULT"),
                                   ("verifier", "VERIFY_TASK", "VERDICT")):
        task_id = field(owner, binding)
        status, spec = task(task_id, role)
        require(status == "completed", f"incomplete {role}")
        require(field(spec, "CANDIDATE") == candidate, f"stale {role} spec")
        path = (root / field(spec, "REPORT")).resolve()
        require(path.parent == (root / ".harness-orca/reports"), "unexpected report path")
        report = metadata(path.read_text(encoding="utf-8"))
        for key, value in (("ROLE", role), ("TASK", task_id), ("RUN", args.run),
                           ("CANDIDATE", candidate), (verdict, "PASS")):
            require(field(report, key) == value, f"{role} {key} mismatch")
    gates = records(args.orca, args.run, "gate-list", "gates", "--task", args.owner)
    if args.phase == "open":
        require(not gates, "owner task already has a gate")
    else:
        require(len(gates) == 1 and args.gate and gates[0]["id"] == args.gate
                and gates[0]["run_id"] == args.run and gates[0]["task_id"] == args.owner
                and gates[0]["status"] == "pending", "expected pending owner gate")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("open", "accept"))
    for flag in ("run", "owner"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--gate")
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
