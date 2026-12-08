#!/usr/bin/env python3
"""Trusted host-side command bridge. Invoke with an already authenticated role."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from offline import offline_command
from settings import Settings

SETTINGS = Settings()
BASE = SETTINGS.base
CONTRACT = SETTINGS.contract_sha256
CARDS = {role: config["card_sha256"] for role, config in SETTINGS.roles.items()}
CANDIDATES = {role: config["candidate"] for role, config in SETTINGS.roles.items()}

def read_base(role, name):
    if name not in SETTINGS.roles[role]["read_base"]:
        raise ValueError("path is outside the role's BASE inputs")
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("BASE inputs must be repository-relative")
    return git(role, "show", f"{BASE}:{name}")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verified_inputs(role):
    card = SETTINGS.path(SETTINGS.roles[role]["card"]).read_bytes()
    contract = SETTINGS.path(SETTINGS.data["contract"]).read_bytes()
    if digest(card) != CARDS[role] or digest(contract) != CONTRACT:
        raise ValueError("card or contract digest mismatch")
    return card, contract

def offline(role, command, stdin=None):
    return subprocess.run(offline_command(SETTINGS, role, command),
                          input=stdin, capture_output=True, timeout=120)

def required(result):
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "offline command failed")
    return result.stdout

def git(role, *args):
    return required(offline(role, ["git", *args]))

def verify_base(role):
    if git(role, "rev-parse", "HEAD").decode().strip() != BASE:
        raise ValueError("HEAD differs from approved BASE")
    if git(role, "diff", "--cached", "--name-only", BASE):
        raise ValueError("Git index differs from approved BASE")

def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(content)
        temp = Path(out.name)
    temp.replace(path)

EDIT_PROGRAM = r"""
import os
from pathlib import Path
import sys
import tempfile

root = Path.cwd()
target = root / sys.argv[1]
if target.parent.resolve(strict=True) != target.parent or target.is_symlink():
    raise SystemExit("candidate path uses a symlink")
if target.exists() and not target.is_file():
    raise SystemExit("candidate path is not a regular file")
content = sys.stdin.buffer.read(262145)
if not content or len(content) > 262144:
    raise SystemExit("candidate size outside limit")
compile(content, str(target), "exec")
with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
    out.write(content)
    temporary = Path(out.name)
try:
    os.replace(temporary, target)
finally:
    temporary.unlink(missing_ok=True)
"""

def execute(role, action):
    command = SETTINGS.roles[role]["commands"][action]["argv"]
    if not isinstance(command, list) or not command or not all(isinstance(value, str) for value in command):
        raise ValueError("configured commands must be argument vectors")
    result = offline(role, command)
    return dict(action=action, command=command, exit=result.returncode,
                stdout=result.stdout.decode(errors="replace"), stderr=result.stderr.decode(errors="replace"))

def orca(*arguments):
    result = subprocess.run([str(SETTINGS.orca), "orchestration", *arguments, "--environment", "local", "--json", "--full"],
                            capture_output=True, check=True, timeout=45)
    reply = json.loads(result.stdout)
    if not reply["ok"]:
        raise ValueError("Orca rejected request")
    return reply["result"]

def bind(role, binding):
    for key, prefix in (("run", "run_"), ("task", "task_"), ("dispatch", "ctx_"), ("terminal", "term_")):
        if not re.fullmatch(prefix + r"[a-f0-9-]+", binding[key]):
            raise ValueError("invalid binding identity")
    dispatch = orca("dispatch-show", "--task", binding["task"])["dispatch"]
    observed = tuple(dispatch[k] for k in ("run_id", "task_id", "id", "assignee_handle", "status"))
    expected = (*[binding[k] for k in ("run", "task", "dispatch", "terminal")], "dispatched")
    if observed != expected:
        raise ValueError("active Orca dispatch does not match binding")
    tasks = orca("task-list", "--run", binding["run"])["tasks"]
    task = next((t for t in tasks if t["id"] == binding["task"]), None)
    if not task or digest(task["spec"].encode()) != CARDS[role]:
        raise ValueError("Orca task spec differs from the verified role card")

def candidate_data(role):
    name = CANDIDATES[role]
    status = git(role, "status", "--porcelain", "--untracked-files=all", "--", name)
    if not status:
        return None
    return required(offline(role, ["python", "-I", "-B", "-c",
        "from pathlib import Path; import sys; p=Path(sys.argv[1]); "
        "assert p.is_file() and p.resolve()==Path.cwd()/p; sys.stdout.buffer.write(p.read_bytes())", name]))

def expected_result(rule, evidence):
    return evidence["exit"] == rule.get("exit", 0) and rule.get("contains", "") in (
        evidence["stdout"] + evidence["stderr"])


def verify_delivery_evidence(role, results, candidate_hash):
    outcomes = {r["action"]: r for r in results}
    expected = SETTINGS.roles[role]["commands"]
    baseline = outcomes.get("baseline", {})
    if baseline.get("exit") != 0 or baseline.get("candidate_sha256") is not None:
        raise ValueError("passing clean-BASE baseline evidence required")
    for name in SETTINGS.roles[role]["required_candidate_checks"]:
        check = outcomes.get(name, {})
        rule = expected["baseline" if name == "candidate-baseline" else name]
        if check.get("candidate_sha256") != candidate_hash:
            raise ValueError(f"{name}: results do not match the delivered bytes")
        if not expected_result(rule, check):
            return False
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=CARDS)
    parser.add_argument("action", choices=("brief", "contract", "baseline", "diff-check", "focused", "smoke", "report", "read-base", "edit", "deliver"))
    parser.add_argument("--binding", type=Path)
    parser.add_argument("--path")
    args = parser.parse_args()
    role, action = args.role, args.action
    allowed = SETTINGS.roles[role]["commands"]
    if action in {"diff-check", "focused", "smoke"} and action not in allowed:
        raise ValueError("action not assigned to this role")
    card, contract = verified_inputs(role)
    binding = json.loads(args.binding.read_bytes()) if args.binding is not None else None
    if binding is not None and action not in {"read-base", "edit", "deliver"}:
        bind(role, binding)
    if action in {"brief", "contract"}:
        sys.stdout.buffer.write(card if action == "brief" else contract)
        return
    verify_base(role)
    logs = SETTINGS.role_state(role) / "evidence"
    logs.mkdir(mode=0o700, parents=True, exist_ok=True)
    if binding is not None:
        logs = logs / binding["dispatch"]
        logs.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action in {"read-base", "edit", "deliver"}:
        if args.binding is None:
            raise ValueError("exact Orca binding required")
        binding = json.loads(args.binding.read_bytes())
        bind(role, binding)
    if action == "read-base":
        if not args.path:
            raise ValueError("BASE input path required")
        sys.stdout.buffer.write(read_base(role, args.path))
        return
    if action == "edit":
        content = sys.stdin.buffer.read(262145)
        required(offline(role, ["python", "-I", "-B", "-c", EDIT_PROGRAM, CANDIDATES[role]], content))
        print(digest(content))
        return
    if action in {"report", "deliver"}:
        diff = git(role, "diff", "--binary", BASE)
        tracked = git(role, "diff", "--name-only", "-z", BASE)
        untracked = git(role, "ls-files", "--others", "--exclude-standard", "-z")
        paths = {part.decode() for part in (tracked + untracked).split(b"\0") if part}
        if paths - {CANDIDATES[role]}:
            raise ValueError("changes outside the role card")
        candidate = CANDIDATES[role]
        data = candidate_data(role) if candidate in paths else None
        actions = ["baseline", "candidate-baseline", *sorted(set(allowed) - {"baseline"})]
        results = [json.loads((logs / (name + ".json")).read_bytes())
                   for name in actions if (logs / (name + ".json")).is_file()]
        report = dict(role=role, base=BASE, card_sha256=CARDS[role], contract_sha256=CONTRACT,
                      status=git(role, "status", "--porcelain", "--untracked-files=all").decode(),
                      diff_sha256=digest(diff), diff_git_hash=required(offline(role, ["git", "hash-object", "--stdin"], diff)).decode().strip(),
                      candidate_sha256=digest(data) if data is not None else None, evidence=results)
        if action == "deliver":
            report["binding"] = binding
            if data is None:
                raise ValueError("candidate required for delivery")
            succeeded = verify_delivery_evidence(role, results, digest(data))
        target = logs / ("report-" + binding["dispatch"] + ".json" if action == "deliver" else "command-bridge-report.json")
        atomic(target, (json.dumps(report, indent=2) + "\n").encode())
        if action == "deliver":
            message = orca("send", "--type", "worker_done", "--task-id", binding["task"],
                           "--dispatch-id", binding["dispatch"], "--from", binding["terminal"],
                           "--outcome", "succeeded" if succeeded else "failed",
                           "--report-path", str(target), "--subject", "Isolated role report")
            print(json.dumps(message))
        else:
            summary = {k:v for k,v in report.items() if k != "evidence"}
            summary["checks"] = [{"action":r["action"],"exit":r["exit"]} for r in results]
            print(json.dumps(summary))
        return
    data = candidate_data(role)
    evidence = execute(role, action)
    evidence["candidate_sha256"] = digest(data) if data is not None else None
    if action == "baseline" and data is not None:
        evidence["action"] = "candidate-baseline"
    atomic(logs / (evidence["action"] + ".json"), (json.dumps(evidence, indent=2) + "\n").encode())
    matched = expected_result(allowed[action], evidence)
    print(json.dumps({"action": action, "command_exit": evidence["exit"],
                      "expected_result": matched, "stdout": evidence["stdout"],
                      "stderr": evidence["stderr"]}))
    sys.exit(0 if matched else 1)

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(64)
