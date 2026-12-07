"""Coordinator planning transition, run from the trusted workspace root.

Manifest: plan_id, revision, plan_sha256; assignments keyed by item ID with task_id,
dispatch_id, session_id (orca_session_id:...), report_path and report_sha256.
An assignment can group two receipts under reviews, with an optional arbiter
receipt for conflicting verdicts and source_plan for reusing an unchanged scope. Open
records owner_task_id and gate_id. Review task spec is a JSON object with role
planning-verifier, snapshot binding, plan_path, item_id, item (read_plan row), report_path and
card (execution metadata from templates/task-card.yaml). A worker_done with
--report-path names the file; include its SHA-256 as a separate line in the body.
FORK justification lists alternatives on separate lines followed by the question.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from planning_inputs import read_plan, read_verdict, review_scope, unique_object


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def native(args, command, *flags, full=True, stdin=None):
    argv = [args.orca, "orchestration", command, "--environment", "local", *flags, "--json"]
    if full:
        argv.append("--full")
    try:
        reply = decode(subprocess.check_output(argv, input=stdin))
        if reply["ok"] is not True:
            raise OSError(f"{command} failed: {reply}")
        return reply["result"]
    except (ValueError, KeyError, TypeError) as exc:
        raise OSError(f"invalid {command} response: {exc}") from exc


def one(rows, reason):
    require(len(rows) == 1, reason)
    return rows[0]


def rows(args, command, key, *flags):
    data = native(args, command, "--run", args.run, *flags)
    require(data["runId"] == args.run and isinstance(data[key], list), "wrong native listing")
    return data[key]


def current(args):
    require(native(args, "run-current", full=False)["runId"] == args.run, "wrong current Run")


def check_card(card):
    for key in ("allowed_write_paths", "forbidden_paths", "governing_requirements"):
        require(isinstance(card[key], list) and card[key] and
                all(isinstance(s, str) and s.strip() for s in card[key]), f"invalid card {key}")
    require(re.fullmatch("[0-9a-f]{40}", card["base_sha"]), "invalid card base")
    require(isinstance(card["spec_revision"], str) and card["spec_revision"].strip(),
            "missing card spec revision")
    require(card["risk_tier"] in ("T1", "T2", "T3"), "invalid risk tier")
    require(type(card["rework_limit"]) is int and card["rework_limit"] >= 0, "invalid rework limit")
    require(isinstance(card["verification"], list) and card["verification"] and
            all(isinstance(step[k], str) and step[k].strip() for step in card["verification"]
                for k in ("command", "expect")), "invalid verification")


def card_paths(run, plan):
    key = [run, plan["plan_id"], plan["revision"], plan["plan_sha256"]]
    directory = Path("task_cards") / hashlib.sha256(encode(key).encode()).hexdigest()
    return {item: directory / (hashlib.sha256(item.encode()).hexdigest() + ".yaml")
            for item in plan["items"]}


def review_source(args, assignment, plan, item_id):
    if "reviews" not in assignment:
        require("source_plan" not in assignment and "arbiter" not in assignment,
                "reuse or arbitration requires two original reviews")
        return args.plan, plan, [assignment], False
    require(set(assignment) <= {"source_plan", "reviews", "arbiter"}, "unknown review group field")
    reviews = assignment["reviews"]
    require(isinstance(reviews, list) and len(reviews) == 2, "expected two independent reviews")
    if "source_plan" not in assignment:
        return args.plan, plan, reviews, False
    path = Path(assignment["source_plan"])
    source = read_plan(path)
    require(source["plan_id"] == plan["plan_id"] and source["revision"] < plan["revision"],
            "reuse requires an earlier revision of the same plan")
    require(item_id in source["items"] and review_scope(source, item_id) == review_scope(plan, item_id),
            f"{item_id}: reviewed scope or dependencies changed")
    return path, source, reviews, True


def verify_review(args, tasks, messages, sessions, plan_path, plan, item_id, a, result, *, disputed=None):
    task_id = a["task_id"]
    task = one([t for t in tasks if t["id"] == task_id and t["run_id"] == args.run],
               "missing or ambiguous review task")
    spec = decode(task["spec"])
    binding = {k: plan[k] for k in ("plan_id", "revision", "plan_sha256")}
    item = plan["items"][item_id]
    expected = dict(binding, role="planning-verifier", item=item, item_id=item_id,
                    report_path=a["report_path"])
    if disputed is not None:
        expected.update(role="planning-arbiter", reviews=[
            {key: review[key] for key in ("task_id", "report_sha256")} for review in disputed
        ])
    require(Path(spec["plan_path"]).resolve() == plan_path.resolve() and
            all(spec[k] == v for k, v in expected.items()), "wrong review task spec")
    require(task["status"] == "completed", "incomplete review task")
    d = native(args, "dispatch-show", "--task", task_id, "--preamble")
    dispatch = d["dispatch"]
    session = "orca_session_id:" + dispatch["assignee_orca_session_id"]
    require(dispatch["run_id"] == args.run and dispatch["task_id"] == task_id and
            dispatch["id"] == a["dispatch_id"] and dispatch["status"] == "completed" and
            a["session_id"] == session and session not in sessions and
            dispatch["creator_orca_session_id"] and dispatch["assignee_orca_session_id"] and
            dispatch["creator_orca_session_id"] != dispatch["assignee_orca_session_id"] and
            "Your Orca session ID is: " + session in d["preamble"].splitlines(),
            "wrong reviewer session or dispatch")
    sessions.add(session)
    receipt = decode(task["result"])
    sender = dispatch["assignee_handle"]
    require(sender and receipt["provenance"] == "worker_report" and
            receipt["reportedBy"] == sender and receipt["outcome"] == "succeeded",
            "unsuccessful review receipt")
    matches = {}
    for msg in messages:
        if msg["type"] == "worker_done" and msg["run_id"] == args.run:
            payload = decode(msg["payload"])
            if payload.get("dispatchId") == dispatch["id"]:
                require(msg["from_handle"] == sender and msg["to_handle"] == "run:" + args.run and
                        payload["taskId"] == task_id and
                        payload["outcome"] == "succeeded" and
                        a["report_path"] == payload["reportPath"] == receipt["reportPath"] and
                        a["report_sha256"] in msg["body"].splitlines(), "wrong worker_done")
                require(matches.get(msg["id"], msg["body"]) == msg["body"], "conflicting delivery")
                matches[msg["id"]] = msg["body"]
    require(receipt["messageId"] in matches and len(set(matches.values())) == 1 and
            receipt["body"] == matches[receipt["messageId"]],
            "missing or conflicting worker_done")
    path = Path(a["report_path"])
    # Parse precisely the bytes whose digest the reviewer delivered.
    with tempfile.TemporaryDirectory() as tmp:
        raw = path.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == a["report_sha256"], "report hash mismatch")
        copy = Path(tmp) / "report"
        copy.write_bytes(raw)
        report = read_verdict(copy, plan, item_id=item_id, run_id=args.run, task_id=task_id,
                              dispatch_id=dispatch["id"], session_id=session)
    summary = dict(a, justification=report["justification"], evidence=report["evidence"],
                            verdict=report["verdict"], dependencies=item["dependencies"])
    if report["verdict"] == "FORK":
        lines = [s.strip() for s in report["justification"].splitlines() if s.strip()]
        require(len(set(lines[:-1])) >= 2 and lines[-1].endswith("?"),
                f"{item_id}: FORK requires alternatives followed by a choice question")
        result.update(item_id=item_id, variants=lines[:-1], question=lines[-1])
    return summary, spec.get("card")


def inspect(args, result):
    plan = read_plan(args.plan)
    binding = {k: plan[k] for k in ("plan_id", "revision", "plan_sha256")}
    result.update(revision=plan["revision"], plan_sha256=plan["plan_sha256"])
    if args.action == "issue":
        for path in card_paths(args.run, plan).values():
            if path.exists() and str(path) not in result["cards"]:
                result["cards"].append(str(path))
    manifest = decode(args.manifest.read_bytes())
    require(set(manifest) <= binding.keys() | {"assignments", "owner_task_id", "gate_id"},
            "unknown manifest field")
    require(type(manifest["revision"]) is int and all(manifest[k] == v for k, v in binding.items()),
            "manifest does not match snapshot")
    if args.action == "review":
        return
    current(args)
    assignments = manifest["assignments"]
    require(assignments.keys() == plan["items"].keys(), "missing or unexpected review assignment")
    sources = {key: review_source(args, assignment, plan, key)
               for key, assignment in assignments.items()}
    tasks = rows(args, "task-list", "tasks")
    previous_owners = []
    for task in tasks:
        if task["run_id"] != args.run or not task["spec"].lstrip().startswith("{"):
            continue
        try:
            previous = decode(task["spec"])
        except ValueError:
            continue  # Other native tasks may use free-form specs.
        if (isinstance(previous, dict) and previous.get("role") in (
                "planning-verifier", "planning-arbiter", "planning-owner")
                and previous.get("plan_id") == binding["plan_id"]):
            require(previous["revision"] < binding["revision"] or
                    (previous["revision"] == binding["revision"] and
                     previous["plan_sha256"] == binding["plan_sha256"]),
                    "superseded or conflicting planning revision")
            if previous["role"] in ("planning-verifier", "planning-arbiter") and task["status"] == "completed":
                key = previous["item_id"]
                if key in sources:
                    _, source, group, _ = sources[key]
                    if previous["role"] == "planning-arbiter":
                        group = [assignments[key]["arbiter"]] if "arbiter" in assignments[key] else []
                    if previous["revision"] >= source["revision"]:
                        require(previous["revision"] == source["revision"] and
                                previous["plan_sha256"] == source["plan_sha256"] and
                                task["id"] in {a["task_id"] for a in group},
                                "conflicting completed review assignment")
                elif previous["revision"] == binding["revision"]:
                    raise ValueError("unexpected completed review assignment")
            if previous["revision"] == binding["revision"] and previous["role"] == "planning-owner":
                previous_owners.append(task["spec"])
    messages = native(args, "inbox", "--run", args.run)["messages"]
    summary, cards = {}, {}
    sessions = set()
    for item_id, item in plan["items"].items():
        assignment = assignments[item_id]
        path, reviewed, group, reused = sources[item_id]
        fork = {}
        checked = [verify_review(args, tasks, messages, sessions, path, reviewed, item_id, a, fork)
                   for a in group]
        reviews, card_options = zip(*checked)
        arbiter = None
        if "arbiter" in assignment:
            require(reviews[0]["verdict"] != reviews[1]["verdict"],
                    f"{item_id}: arbitration requires conflicting verdicts")
            fork.clear()
            arbiter, arbiter_card = verify_review(
                args, tasks, messages, sessions, path, reviewed, item_id, assignment["arbiter"], fork,
                disputed=reviews)
            card_options += (arbiter_card,)
        elif reused:
            require(all(r["verdict"] == "PASS" for r in reviews),
                    f"{item_id}: reuse requires two PASS verdicts")
        if len(reviews) == 1:
            summary[item_id] = reviews[0]
        else:
            passed = all(r["verdict"] == "PASS" for r in reviews)
            summary[item_id] = dict(verdict="PASS" if passed else "BLOCKED",
                                    justification="Both reviews passed" if passed else "Reviews did not both pass",
                                    dependencies=item["dependencies"], reviews=reviews,
                                    review_revision=reviewed["revision"], review_sha256=reviewed["plan_sha256"])
            if arbiter is not None:
                summary[item_id].update(verdict=arbiter["verdict"], justification=arbiter["justification"],
                                        arbiter=arbiter)
            if reused:
                summary[item_id]["source_plan"] = assignment["source_plan"]
        if summary[item_id]["verdict"] != "PASS":
            result.update(fork)
            continue
        card = card_options[0]
        require(all(c == card for c in card_options), f"{item_id}: reviewed cards differ")
        check_card(card)
        cards[item_id] = dict(card, task_id=f"T-{item_id}", purpose=item["outcome"],
                              success_outcome=item["criterion"], planning=dict(binding, run_id=args.run,
                              item_id=item_id, dependencies=item["dependencies"], risk=item["risk"]))
    if any(source[3] for source in sources.values()):
        require(len({card["base_sha"] for card in cards.values()}) <= 1, "review reuse requires a common base")
    blocked = [f"{key}: {r['verdict']} {r['justification']}" for key, r in summary.items()
               if r["verdict"] != "PASS"]
    if blocked:
        result["summary"] = summary
        raise ValueError("\n".join(blocked))
    owner_spec = encode(dict(binding, run_id=args.run, role="planning-owner", summary=summary,
                             cards=cards))
    require(all(old == owner_spec for old in previous_owners), "conflicting planning owner task")
    return manifest, tasks, owner_spec, cards


def create_once(args, key, command, *flags, stdin=None):
    # Keep intent across lost replies. Recover via native listing or manual request-show.
    intent = args.manifest.with_name(".planning-" + hashlib.sha256(key.encode()).hexdigest())
    try:
        with intent.open("x") as f:
            f.write(command)
    except FileExistsError:
        raise ValueError(f"uncertain {command}: reconcile native request before retry") from None
    current(args)
    native(args, command, *flags, stdin=stdin)


def install(path, data, replace=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        if replace:
            os.replace(tmp, path)
        else:
            try:
                os.link(tmp, path)
            except FileExistsError:
                require(path.read_bytes() == data, f"conflicting card {path}")
    finally:
        tmp.unlink(missing_ok=True)


def host_identity(args, gate):
    raise ValueError("installed Orca exposes no authenticated owner session and gate resolver binding")


def check_brief(args, tasks, evidence, raw):
    task = one([row for row in tasks if row["id"] == evidence["task_id"]
                and row["run_id"] == args.run], "missing or ambiguous Brief task")
    require(task["spec"].lstrip().startswith("{"), "task is not a Brief invocation")
    spec = decode(task["spec"])
    require(spec.get("role") == "brief-compiler", "task is not a Brief invocation")
    require(task["status"] == "completed", "Brief task is not completed")
    dispatch = native(args, "dispatch-show", "--task", task["id"], "--preamble")["dispatch"]
    assignee = dispatch["assignee_orca_session_id"]
    creator = dispatch["creator_orca_session_id"]
    require(dispatch["id"] == evidence["dispatch_id"] and dispatch["task_id"] == task["id"]
            and dispatch["run_id"] == args.run and dispatch["status"] == "completed"
            and assignee and creator and assignee != creator
            and evidence["session_id"] == "orca_session_id:" + assignee,
            "wrong Brief dispatch or session")
    result = decode(task["result"])
    require(dispatch["assignee_handle"] and result["provenance"] == "worker_report"
            and result["outcome"] == "succeeded"
            and result["reportedBy"] == dispatch["assignee_handle"], "unsuccessful Brief receipt")
    report = decode(result["body"])
    require(report["card_sha256"] == hashlib.sha256(raw).hexdigest(),
            "Brief card hash mismatch")
    candidate = report["required_candidate"]
    commit = report["commit"]
    require(candidate in ("sha", "fingerprint") and candidate == spec.get("required_candidate")
            and isinstance(commit, dict),
            "invalid candidate or commit policy")
    if candidate == "sha":
        require(commit.get("mode") in ("existing", "writer", "separate")
                and all(isinstance(commit.get(key), str) and commit[key].strip()
                        for key in ("actor", "authority", "scope")),
                "SHA candidate requires an authorized commit route")
    if not raw.lstrip().startswith(b"{"):
        headers = raw.decode("utf-8").replace("\r\n", "\n").split("\n\n", 1)[0].splitlines()
        policy = one([s.removeprefix("COMMIT: ").strip() for s in headers
                      if s.startswith("COMMIT: ")], "expected one COMMIT header")
        require(candidate != "sha" or policy.casefold() != "none"
                or commit["mode"] in ("separate", "existing"),
                "COMMIT none requires a separate authorized route to SHA")


def transition(args, result, identity):
    initial = inspect(args, result)
    if args.action == "review":
        return
    manifest, tasks, spec, cards = initial
    owners = [t for t in tasks if t["run_id"] == args.run and t["spec"] == spec]
    opening = args.action == "open"
    if opening and not owners and "owner_task_id" not in manifest and "gate_id" not in manifest:
        create_once(args, spec, "task-create", "--run", args.run, "--spec-file", "-", stdin=spec.encode())
        owners = [t for t in rows(args, "task-list", "tasks") if t["spec"] == spec and t["run_id"] == args.run]
    owner_row = one(owners, "missing or ambiguous planning owner task")
    require(owner_row["status"] in ("ready", "pending", "blocked", "completed"),
            "planning owner task unavailable")
    owner = owner_row["id"]
    require(manifest.get("owner_task_id", owner if opening else None) == owner, "wrong planning owner")
    question = (f"{manifest['plan_id']} revision {manifest['revision']} SHA-256 {manifest['plan_sha256']}; "
                f"summary in {owner} spec SHA-256 {hashlib.sha256(spec.encode()).hexdigest()}; approve/revise/park?")
    for item_id, card in cards.items():
        refreshed, tasks, fresh_spec, _ = inspect(args, result)
        require(refreshed == manifest and fresh_spec == spec and
                [t["id"] for t in tasks if t["run_id"] == args.run and t["spec"] == spec
                 and t["status"] in ("ready", "pending", "blocked", "completed")] == [owner],
                "review or owner changed")
        gates = rows(args, "gate-list", "gates", "--task", owner)
        if opening and not gates and "gate_id" not in manifest:
            create_once(args, question, "gate-create", "--task", owner, "--question", question)
            gates = rows(args, "gate-list", "gates", "--task", owner)
        gate = one(gates, "missing or ambiguous planning gate")
        require(gate["run_id"] == args.run and gate["task_id"] == owner and gate["question"] == question
                and manifest.get("gate_id", gate["id"] if opening else None) == gate["id"], "wrong gate")
        if opening:
            require(gate["status"] in ("pending", "resolved"), "invalid gate")
            manifest.update(owner_task_id=owner, gate_id=gate["id"])
            install(args.manifest, encode(manifest).encode(), replace=True)
            result.update(owner_task_id=owner, gate_id=gate["id"])
            return
        require(gate["status"] == "resolved" and gate["resolution"] == "approve",
                "current gate requires owner approve")
        owner_session, resolver = identity(args, gate)
        require(isinstance(owner_session, str) and owner_session.strip() and owner_session == resolver,
                "resolver is not the authenticated owner")
        require(args.brief is not None, "missing Brief evidence")
        briefs = decode(args.brief.read_bytes())
        require(briefs.keys() == cards.keys(), "missing or unexpected Brief assignment")
        for key, reviewed_card in cards.items():
            check_brief(args, tasks, briefs[key], (encode(reviewed_card) + "\n").encode())
        paths = card_paths(args.run, dict(manifest, items=cards))
        directory = paths[item_id].parent
        if directory.exists():
            require(set(directory.glob("*.yaml")) <= set(paths.values()), "unexpected existing card")
        for key, path in paths.items():
            if path.exists():
                require(path.read_bytes() == (encode(cards[key]) + "\n").encode(), f"conflicting card {path}")
                if str(path) not in result["cards"]:
                    result["cards"].append(str(path))
        path = paths[item_id]
        install(path, (encode(card) + "\n").encode())
        if str(path) not in result["cards"]:
            result["cards"].append(str(path))


def main(argv=None, identity=host_identity):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("review", "open", "issue", "check-card"))
    parser.add_argument("--run", required=True)
    parser.add_argument("--orca", required=True)
    for flag in ("plan", "manifest"):
        parser.add_argument("--" + flag, type=Path)
    parser.add_argument("--brief", type=Path)
    parser.add_argument("--card", type=Path)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 2:
            print(encode(dict(action=None, status="error", reason="invalid CLI arguments",
                              revision=None, plan_sha256=None, cards=[])))
        return exc.code
    result = dict(action=args.action, status="denied", reason=None, revision=None, plan_sha256=None, cards=[])
    try:
        if args.action == "check-card":
            require(args.card and args.brief, "check-card requires --card and --brief")
            check_brief(args, rows(args, "task-list", "tasks"),
                        decode(args.brief.read_bytes()), args.card.read_bytes())
        else:
            require(args.plan and args.manifest, "planning requires --plan and --manifest")
            transition(args, result, identity)
        result.update(status="ok", reason="completed")
        code = 0
    except (OSError, subprocess.SubprocessError) as exc:
        result.update(status="error", reason=str(exc))
        code = 2
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        result["reason"] = str(exc)
        code = 1
    print(encode(result))
    return code


if __name__ == "__main__":
    sys.exit(main())

