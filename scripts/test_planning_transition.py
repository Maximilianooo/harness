"""Decision tests. The fake executable serves canned local JSON and records argv.

Only the test driver supplies an additional authenticated identity pair, representing
a hypothetical capable host. Production has no flag or data field to enable it.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from planning_inputs import read_plan, review_scope
import planning_transition


SCRIPT = Path(__file__).with_name("planning_transition.py").resolve()
SAMPLE = SCRIPT.parents[1] / "skills/harness-orca/templates/plan.md"


def dump(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True)


class TransitionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        sample = SAMPLE.read_text(encoding="utf-8")
        self.plan = self.root / "plan.md"
        self.plan.write_text("\n".join(s for s in sample.splitlines() if not s.startswith(
            ("| C |", "| D |", "| E |"))), encoding="utf-8")
        self.manifest = self.root / "manifest"
        self.fixture = {}
        self.log = self.root / "log"
        # sys.executable receives "orchestration" as its script filename.
        (self.root / "orchestration").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "key=json.dumps(sys.argv[1:])\n"
            "log=Path('log')\ncalls=log.read_text().splitlines() if log.exists() else []\n"
            "with log.open('a') as out: print(key,file=out)\n"
            "replies=json.loads(Path('fixture').read_text())[key]\n"
            "print(json.dumps(dict(ok=True,result=replies[min(calls.count(key),len(replies)-1)])))\n")
        (self.root / "capable.py").write_text(
            f"import sys,json\nsys.path.insert(0,{str(SCRIPT.parent)!r})\n"
            "from planning_transition import main\n"
            "from pathlib import Path\n"
            "sys.exit(main(identity=lambda args,gate: json.loads(Path('identities').read_text())[gate['id']]))")
        self.configure()

    def reply(self, cmd, args, *responses, full=True):
        flags = [cmd, "--environment", "local", *args, "--json"]
        if full:
            flags.append("--full")
        self.fixture[json.dumps(flags)] = responses

    def configure(self, fork=False, create=False):
        plan = read_plan(self.plan)
        bind = {k: plan[k] for k in ("plan_id", "revision", "plan_sha256")}
        m = dict(bind, assignments={})
        self.tasks, self.messages = [], []
        summary, cards = {}, {}
        self.reply("run-current", [], {"runId": "run"}, full=False)
        for key, item in plan["items"].items():
            ident = dict(run_id="run", task_id="task"+key, session_id="orca_session_id:"+key,
                         dispatch_id="ctx"+key)
            reason = "Keep A\nSplit A\nWhich option?" if fork and key == "A" else "Criterion is observable"
            report = dict(bind, **ident, item_id=key, evidence="Reviewed row "+key, justification=reason,
                          verdict="FORK" if fork and key == "A" else "PASS")
            raw = dump(report).encode()
            report_path = key+".json"
            (self.root / report_path).write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            a = dict(ident, report_sha256=digest, report_path=report_path)
            del a["run_id"]
            m["assignments"][key] = a
            card = dict(base_sha="a"*40, spec_revision="0.1", rework_limit=3, risk_tier="T2", allowed_write_paths=["scripts"],
                        forbidden_paths=["SPEC.md"], governing_requirements=["SPEC.md#9"],
                        verification=[dict(command="pytest", expect="exit 0")])
            spec = dict(bind, role="planning-verifier", plan_path=self.plan.name, item=item, item_id=key,
                        report_path=report_path, card=card)
            receipt = dict(provenance="worker_report", outcome="succeeded", reportedBy="terminal"+key,
                           messageId="msg"+key, body=digest, reportPath=report_path)
            self.tasks.append(dict(id=ident["task_id"], run_id="run", spec=dump(spec),
                                   status="completed", result=dump(receipt)))
            self.messages.append(dict(id="msg"+key, run_id="run", type="worker_done", from_handle="terminal"+key, to_handle="run:run",
                                      body=digest, payload=dump(dict(taskId=ident["task_id"],
                                      dispatchId=ident["dispatch_id"], outcome="succeeded", reportPath=report_path))))
            dispatch = dict(id=ident["dispatch_id"], run_id="run", task_id=ident["task_id"],
                            creator_orca_session_id="coordinator", assignee_orca_session_id=key,
                            status="completed", assignee_handle="terminal"+key)
            self.reply("dispatch-show", ["--task", ident["task_id"], "--preamble"],
                       dict(dispatch=dispatch, preamble="Your Orca session ID is: "+ident["session_id"]))
            summary[key] = dict(a, justification=reason, evidence=report["evidence"], verdict=report["verdict"],
                                dependencies=item["dependencies"])
            cards[key] = dict(card, task_id="T-"+key, purpose=item["outcome"], success_outcome=item["criterion"],
                              planning=dict(bind, run_id="run", item_id=key, dependencies=item["dependencies"],
                                            risk=item["risk"]))
        self.reply("inbox", ["--run", "run"], dict(messages=self.messages))
        spec = dump(dict(bind, run_id="run", role="planning-owner", summary=summary, cards=cards))
        owner = dict(id="owner", run_id="run", spec=spec, status="ready")
        question = (f"{bind['plan_id']} revision {bind['revision']} SHA-256 {bind['plan_sha256']}; "
                    f"summary in owner spec SHA-256 {hashlib.sha256(spec.encode()).hexdigest()}; approve/revise/park?")
        self.gate = dict(id="gate", run_id="run", task_id="owner", status="resolved",
                         question=question, resolution="approve")
        self.gates = dict(gates=[self.gate], runId="run")
        all_tasks = dict(runId="run", tasks=self.tasks+[owner])
        task_replies = [all_tasks]
        gate_replies = [self.gates]
        if create:
            task_replies.insert(0, dict(runId="run", tasks=self.tasks))
            gate_replies.insert(0, dict(runId="run", gates=[]))
            self.reply("task-create", ["--run", "run", "--spec-file", "-"], {"task": owner})
            self.reply("gate-create", ["--task", "owner", "--question", question], {"gate": self.gate})
        else:
            m.update(owner_task_id="owner", gate_id="gate")
        briefs = {}
        for key, card in cards.items():
            task_id, dispatch_id = "brief-" + key, "brief-dispatch-" + key
            briefs[key] = dict(task_id=task_id, dispatch_id=dispatch_id,
                               session_id="orca_session_id:brief-" + key)
            body = dump(dict(card_sha256=hashlib.sha256((dump(card) + "\n").encode()).hexdigest(),
                             required_candidate="fingerprint", commit=dict(mode="none")))
            result = dump(dict(provenance="worker_report", outcome="succeeded",
                               reportedBy="brief-worker", body=body))
            self.tasks.append(dict(id=task_id, run_id="run", status="completed",
                                   spec=dump(dict(role="brief-compiler", required_candidate="fingerprint")),
                                   result=result))
            self.reply("dispatch-show", ["--task", task_id, "--preamble"],
                       dict(dispatch=dict(id=dispatch_id, task_id=task_id, run_id="run",
                                          status="completed", creator_orca_session_id="coordinator",
                                          assignee_orca_session_id="brief-" + key,
                                          assignee_handle="brief-worker")))
        (self.root / "briefs").write_text(dump(briefs))
        all_tasks["tasks"] = self.tasks + [owner]
        self.reply("task-list", ["--run", "run"], *task_replies)
        self.reply("gate-list", ["--run", "run", "--task", "owner"], *gate_replies)
        self.manifest.write_text(dump(m))
        (self.root / "identities").write_text(dump({"gate": ["owner-session", "owner-session"]}))

    def invoke(self, action="issue", capable=False, code=0):
        (self.root / "fixture").write_text(dump(self.fixture))
        proc = subprocess.run([sys.executable, "-B", "capable.py" if capable else SCRIPT, action,
                               "--orca", sys.executable, "--run", "run", "--plan", self.plan,
                               "--manifest", self.manifest, "--brief", "briefs"],
                              cwd=self.root, capture_output=True)
        self.assertEqual(proc.returncode, code, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout)

    def assert_read_only_denial(self, result):
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["cards"], [])
        self.assertFalse((self.root / "task_cards").exists())
        if self.log.exists():
            commands = {json.loads(line)[0] for line in self.log.read_text().splitlines()}
            self.assertLessEqual(commands, {"run-current", "task-list", "dispatch-show", "inbox", "gate-list"})

    def test_review_before_dispatch(self):
        self.invoke("review")
        self.assertFalse(self.log.exists())

    def test_open_recovers_receipts(self):
        self.configure(create=True)
        self.invoke("open")
        self.invoke("open")
        self.assertEqual(sum(json.loads(l)[0] == "gate-create" for l in self.log.read_text().splitlines()), 1)

    def test_fork_reaches_owner(self):
        self.configure(fork=True, create=True)
        before = self.manifest.read_bytes()
        result = self.invoke("open", code=1)
        self.assert_read_only_denial(result)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertIn("A: FORK", result["reason"])
        self.assertEqual((result["item_id"], result["variants"], result["question"]),
                         ("A", ["Keep A", "Split A"], "Which option?"))

    def test_pending_gate(self):
        self.gate.update(status="pending", resolution=None)
        result = self.invoke(code=1)
        self.assertEqual(result["reason"], "current gate requires owner approve")
        self.assert_read_only_denial(result)

    def test_hypothetical_host_wrong_resolver(self):
        (self.root/"identities").write_text(dump({"gate": ["owner", "reviewer"]}))
        self.assertIn("authenticated owner", self.invoke(capable=True, code=1)["reason"])

    def test_installed_contract_has_no_identity(self):
        self.assertIn("no authenticated owner", self.invoke(capable=False, code=1)["reason"])

    def test_stale_review(self):
        self.plan.write_bytes(self.plan.read_bytes()+b"\n")
        result = self.invoke(code=1)
        self.assertEqual(result["reason"], "manifest does not match snapshot")
        self.assert_read_only_denial(result)

    def test_previous_revision_gate(self):
        previous_question = self.gate["question"]
        self.plan.write_text(self.plan.read_text(encoding="utf-8").replace("Редакция 1", "Редакция 2"), encoding="utf-8")
        self.configure()
        self.gate["question"] = previous_question
        result = self.invoke(code=1)
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["reason"], "wrong gate")
        self.assert_read_only_denial(result)

    def test_wrong_sender(self):
        self.messages[0]["from_handle"] = "someone"
        self.assertIn("worker_done", self.invoke(code=1)["reason"])

    def test_missing_report_prevents_gate(self):
        self.configure(create=True)
        (self.root/"B.json").unlink()
        self.invoke("open", code=2)
        self.assertNotIn("gate-create", self.log.read_text())

    def test_lost_gate_reply_is_reconciled(self):
        self.configure(create=True)
        key = next(k for k in self.fixture if json.loads(k)[0] == "gate-create")
        del self.fixture[key]
        self.invoke("open", code=2)
        self.invoke("open")
        self.assertEqual(self.log.read_text().splitlines().count(key), 1)

    def test_tampered_report(self):
        with (self.root/"A.json").open("ab") as f:
            f.write(b" ")
        self.assertIn("hash mismatch", self.invoke(code=1)["reason"])

    def reuse_fixture(self, verdict="PASS", second_session="A2"):
        old = self.root / "old.md"
        old.write_text(self.plan.read_text(encoding="utf-8") +
                       "\n\n## Пункт B\nOld B scope.\n", encoding="utf-8")
        self.plan, current = old, self.plan
        self.configure()
        self.plan = current
        old_manifest = json.loads(self.manifest.read_text())
        first = old_manifest["assignments"]["A"]
        first_task, first_msg = self.tasks[0], self.messages[0]
        first_report = (self.root / "A.json").read_bytes()
        self.plan.write_text(old.read_text(encoding="utf-8").replace("Редакция 1", "Редакция 2")
                             .replace("Old B scope.", "New B scope."), encoding="utf-8")
        self.configure()
        (self.root / "A.json").write_bytes(first_report)
        self.tasks[0], self.messages[0] = first_task, first_msg
        second = self.add_review("A2", verdict, second_session)
        m = json.loads(self.manifest.read_text())
        m["assignments"]["A"] = {"source_plan": "old.md", "reviews": [first, second]}
        del m["owner_task_id"], m["gate_id"]
        self.manifest.write_text(dump(m))
        self.reply("task-list", ["--run", "run"], dict(runId="run", tasks=self.tasks))

    def add_review(self, name, verdict, session, **spec_fields):
        task, message = self.tasks[0], self.messages[0]
        spec = json.loads(task["spec"])
        report = json.loads((self.root / spec["report_path"]).read_bytes())
        assignment = dict(task_id="task"+name, dispatch_id="ctx"+name,
                          session_id="orca_session_id:"+session, report_path=name+".json")
        raw = dump(dict(report, verdict=verdict, **{k: assignment[k] for k in (
            "task_id", "dispatch_id", "session_id")})).encode()
        (self.root / assignment["report_path"]).write_bytes(raw)
        digest = assignment["report_sha256"] = hashlib.sha256(raw).hexdigest()
        payload = dict(json.loads(message["payload"]), taskId=assignment["task_id"],
                       dispatchId=assignment["dispatch_id"], reportPath=assignment["report_path"])
        message = dict(message, id="msg"+name, from_handle="terminal"+name, body=digest, payload=dump(payload))
        receipt = dict(json.loads(task["result"]), reportedBy=message["from_handle"],
                       messageId=message["id"], body=digest, reportPath=assignment["report_path"])
        spec.update(spec_fields, report_path=assignment["report_path"])
        self.tasks.append(dict(task, id=assignment["task_id"], spec=dump(spec), result=dump(receipt)))
        self.messages.append(message)
        self.reply("dispatch-show", ["--task", assignment["task_id"], "--preamble"], dict(
            dispatch=dict(id=assignment["dispatch_id"], run_id="run", task_id=assignment["task_id"],
                          creator_orca_session_id="coordinator", assignee_orca_session_id=session,
                          status="completed", assignee_handle=message["from_handle"]),
            preamble="Your Orca session ID is: "+assignment["session_id"]))
        return assignment

    def arbitration_fixture(self, verdict="PASS", session="judge", wrong_digest=False, reuse=False, agree=False):
        if reuse:
            self.reuse_fixture("BLOCKED")
        else:
            self.configure(fork=not agree, create=True)
        manifest = json.loads(self.manifest.read_text())
        if not reuse:
            second = self.add_review("A2", "PASS", "A2")
            manifest["assignments"]["A"] = {"reviews": [manifest["assignments"]["A"], second]}
        group = manifest["assignments"]["A"]
        refs = [{k: review[k] for k in ("task_id", "report_sha256")} for review in group["reviews"]]
        if wrong_digest:
            refs[1]["report_sha256"] = "0"*64
        group["arbiter"] = self.add_review("judge", verdict, session, role="planning-arbiter", reviews=refs)
        self.manifest.write_text(dump(manifest))
        self.reply("task-list", ["--run", "run"], dict(runId="run", tasks=self.tasks))

    def open_with_verified_summary(self):
        args = SimpleNamespace(action="open", plan=self.plan, manifest=self.manifest, run="run")
        def fake_native(args, command, *flags, full=True):
            key = [command, "--environment", "local", *flags, "--json"] + (["--full"] if full else [])
            return self.fixture[json.dumps(key)][0]
        # Use the same CLI fixture for admission, including gate creation and an exact new owner spec.
        with patch.object(planning_transition, "native", fake_native):
            cwd = os.getcwd()
            try:
                os.chdir(self.root)
                _, _, owner_spec, _ = planning_transition.inspect(args, {"cards": []})
            finally:
                os.chdir(cwd)
        owner = dict(id="owner", run_id="run", spec=owner_spec, status="ready")
        plan = read_plan(self.plan)
        question = (f"T-001 revision {plan['revision']} SHA-256 {plan['plan_sha256']}; "
                    f"summary in owner spec SHA-256 {hashlib.sha256(owner_spec.encode()).hexdigest()}; approve/revise/park?")
        gate = dict(id="gate", run_id="run", task_id="owner", question=question, status="pending")
        self.reply("task-list", ["--run", "run"], dict(runId="run", tasks=self.tasks),
                   dict(runId="run", tasks=self.tasks + [owner]))
        self.reply("task-create", ["--run", "run", "--spec-file", "-"], {"task": owner})
        self.reply("gate-create", ["--task", "owner", "--question", question], {"gate": gate})
        self.reply("gate-list", ["--run", "run", "--task", "owner"], dict(runId="run", gates=[]),
                   dict(runId="run", gates=[gate]))
        self.assertEqual(self.invoke("open")["gate_id"], "gate")
        return json.loads(owner_spec)["summary"]

    def test_reuses_two_passes_when_only_another_item_changes(self):
        self.reuse_fixture()
        summary = self.open_with_verified_summary()
        self.assertEqual(summary["A"]["review_revision"], 1)
        self.assertEqual(summary["A"]["source_plan"], "old.md")
        self.assertEqual(len(summary["A"]["reviews"]), 2)

    def test_arbiter_pass_decides_conflict_and_preserves_reviews(self):
        self.arbitration_fixture()
        item = self.open_with_verified_summary()["A"]
        self.assertEqual(item["verdict"], "PASS")
        self.assertEqual(item["arbiter"]["verdict"], "PASS")
        self.assertEqual([r["verdict"] for r in item["reviews"]], ["FORK", "PASS"])

    def test_reuses_arbiter_pass_for_unchanged_scope(self):
        self.arbitration_fixture(reuse=True)
        item = self.open_with_verified_summary()["A"]
        self.assertEqual((item["verdict"], item["review_revision"]), ("PASS", 1))

    def test_arbitration_denies_unbound_or_non_independent_verdict(self):
        for kwargs, reason in (({"wrong_digest": True}, "wrong review task spec"),
                               ({"session": "A"}, "wrong reviewer session"),
                               ({"agree": True}, "requires conflicting verdicts"),
                               ({"verdict": "NEED_INFO"}, "A: NEED_INFO")):
            with self.subTest(kwargs=kwargs):
                self.arbitration_fixture(**kwargs)
                result = self.invoke("open", code=1)
                self.assertIn(reason, result["reason"])
                self.assert_read_only_denial(result)

    def test_reuse_denies_disagreement_or_same_session(self):
        for verdict, session, reason in (("BLOCKED", "A2", "two PASS"), ("PASS", "A", "reviewer session")):
            with self.subTest(verdict=verdict, session=session):
                self.plan.write_text(self.plan.read_text(encoding="utf-8").split("\n\n## Пункт B")[0]
                                     .replace("Редакция 2", "Редакция 1"), encoding="utf-8")
                self.reuse_fixture(verdict, session)
                self.assertIn(reason, self.invoke("open", code=1)["reason"])

    def test_reuse_denies_changed_shared_text(self):
        self.reuse_fixture()
        with self.plan.open("a", encoding="utf-8") as file:
            file.write("\n\n## Shared\nNew shared limitation.\n")
        m = json.loads(self.manifest.read_text())
        m["plan_sha256"] = read_plan(self.plan)["plan_sha256"]
        self.manifest.write_text(dump(m))
        self.assertIn("scope or dependencies changed", self.invoke("open", code=1)["reason"])

    def test_reuse_denies_newer_review_of_the_same_item(self):
        self.reuse_fixture()
        current = read_plan(self.plan)
        spec = dict(json.loads(self.tasks[0]["spec"]), revision=current["revision"],
                    plan_sha256=current["plan_sha256"], plan_path=self.plan.name)
        self.tasks.append(dict(self.tasks[0], id="taskA_new", spec=dump(spec)))
        self.assertIn("conflicting completed review assignment", self.invoke("open", code=1)["reason"])

    def test_review_scope_includes_transitive_dependency_text(self):
        self.plan.write_text(SAMPLE.read_text(encoding="utf-8") + "\n\n## Пункт A\nOriginal requirement.\n",
                             encoding="utf-8")
        source = read_plan(self.plan)
        self.plan.write_text(self.plan.read_text(encoding="utf-8").replace("Original requirement", "Changed requirement"),
                             encoding="utf-8")
        current = read_plan(self.plan)
        # E depends on D, which depends on A.
        self.assertIn("A", review_scope(source, "E")[-1])
        self.assertNotEqual(review_scope(source, "E"), review_scope(current, "E"))

    def test_hypothetical_host_changed_gate_between_cards(self):
        self.reply("gate-list", ["--run", "run", "--task", "owner"], self.gates,
                   dict(runId="run", gates=[dict(self.gate, resolution="park")]))
        self.invoke(capable=True, code=1)
        self.assertEqual(len(list(self.root.rglob("*.yaml"))), 1)

    def test_issue_denies_missing_brief_before_writing_cards(self):
        (self.root / "briefs").write_text("{}")
        self.assert_read_only_denial(self.invoke(capable=True, code=1))

    def test_manual_check_denies_tampering_and_missing_commit_route(self):
        raw = b"# A\nCOMMIT: none\n\nBody\n"
        card = self.root / "card.md"
        card.write_bytes(raw)
        evidence = json.loads((self.root / "briefs").read_text())["A"]
        (self.root / "brief").write_text(dump(evidence))
        task = next(row for row in self.tasks if row["id"] == evidence["task_id"])
        task["spec"] = dump(dict(role="brief-compiler", required_candidate="sha"))
        receipt = json.loads(task["result"])
        report = dict(card_sha256=hashlib.sha256(raw).hexdigest(),
                      required_candidate="sha", commit=dict(mode="none"))
        args = [sys.executable, "-B", SCRIPT, "check-card", "--orca", sys.executable,
                "--run", "run", "--card", card, "--brief", "brief"]
        def verify(expected, reason):
            receipt["body"] = dump(report)
            task["result"] = dump(receipt)
            (self.root / "fixture").write_text(dump(self.fixture))
            proc = subprocess.run(args, cwd=self.root, capture_output=True)
            self.assertEqual(proc.returncode, expected, (proc.stdout, proc.stderr))
            self.assertIn(reason, json.loads(proc.stdout)["reason"])

        verify(1, "authorized commit route")
        report["commit"] = dict(mode="separate", actor="commit-worker",
                                authority="owner approval", scope="docs only")
        verify(0, "completed")
        card.write_bytes(raw + b"changed")
        verify(1, "hash mismatch")

    def test_hypothetical_host_replay_after_partial_issue(self):
        first = self.invoke(capable=True)["cards"]
        (self.root/first[1]).unlink()
        inode = (self.root/first[0]).stat().st_ino
        self.assertEqual(self.invoke(capable=True)["cards"], first)
        self.assertEqual((self.root/first[0]).stat().st_ino, inode)

    def test_hypothetical_host_conflicting_existing_card(self):
        card = self.root / self.invoke(capable=True)["cards"][1]
        card.write_bytes(b"conflict")
        self.invoke(capable=True, code=1)
        self.assertEqual(card.read_bytes(), b"conflict")

