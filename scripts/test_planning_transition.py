"""Decision tests. The fake executable serves canned local JSON and records argv.

Only the test driver supplies an additional authenticated identity pair, representing
a hypothetical capable host. Production has no flag or data field to enable it.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from planning_inputs import read_plan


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
            spec = dict(bind, role="planning-verifier", plan_path="plan.md", item=item, item_id=key, report_path=report_path, card=card)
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
        self.reply("task-list", ["--run", "run"], *task_replies)
        self.reply("gate-list", ["--run", "run", "--task", "owner"], *gate_replies)
        self.manifest.write_text(dump(m))
        (self.root / "identities").write_text(dump({"gate": ["owner-session", "owner-session"]}))

    def invoke(self, action="issue", capable=False, code=0):
        (self.root / "fixture").write_text(dump(self.fixture))
        proc = subprocess.run([sys.executable, "-B", "capable.py" if capable else SCRIPT, action,
                               "--orca", sys.executable, "--run", "run", "--plan", self.plan,
                               "--manifest", self.manifest], cwd=self.root, capture_output=True)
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

    def test_hypothetical_host_changed_gate_between_cards(self):
        self.reply("gate-list", ["--run", "run", "--task", "owner"], self.gates,
                   dict(runId="run", gates=[dict(self.gate, resolution="park")]))
        self.invoke(capable=True, code=1)
        self.assertEqual(len(list(self.root.rglob("*.yaml"))), 1)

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

