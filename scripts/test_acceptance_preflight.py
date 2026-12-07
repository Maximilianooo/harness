"""Run from the harness checkout with python -B scripts/test_acceptance_preflight.py."""
from contextlib import chdir, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import acceptance_preflight as guard


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "candidate"
        subprocess.run(["git", "clone", "-q", "--local", "--no-hardlinks", ".", str(root)], check=True)
        with chdir(root):
            with Path(".git/info/exclude").open("a") as exclude:
                exclude.write("\n/.harness-orca/\n")
            reports = Path(".harness-orca/reports")
            reports.mkdir(parents=True)
            sha = guard.git(root, "rev-parse", "HEAD").decode().strip()
            candidate = "CANDIDATE: sha:" + sha
            tasks = []
            gates = []
            for role, task_id, verdict in (("gate-checker", "g", "GATE_RESULT"),
                                           ("verifier", "v", "VERDICT")):
                path = reports / (task_id + ".md")
                spec = f"ROLE: {role}\n{candidate}\nREPORT: {path.as_posix()}"
                tasks.append(dict(id=task_id, run_id="r", spec=spec, status="completed"))
                path.write_text(f"{spec}\nTASK: {task_id}\nRUN: r\n{verdict}: PASS")
            tasks.append(dict(id="o", run_id="r", status="ready",
                              spec=f"ROLE: owner\n{candidate}\nGATE_TASK: g\nVERIFY_TASK: v"))
            original = subprocess.run
            calls = []

            def cli(command, **kwargs):
                if command[0] == "git":
                    return original(command, **kwargs)
                calls.append(command[2])
                assert command[:2] == ["orca", "orchestration"]
                assert command[3:7] == ["--environment", "local", "--run", "r"]
                if command[2] == "gate-list":
                    assert command[7:] == ["--task", "o", "--json", "--full"]
                    result = {"gates": gates}
                else:
                    assert command[2] == "task-list"
                    result = {"tasks": tasks}
                payload = json.dumps({"ok": True, "result": dict(result, runId="r")})
                return subprocess.CompletedProcess(command, 0, stdout=payload.encode())

            def case(name, expected, phase="accept"):
                before = deepcopy(gates)
                output = StringIO()
                calls.clear()
                with patch.object(subprocess, "run", cli), redirect_stderr(output), redirect_stdout(output):
                    code = guard.main([phase, "--run", "r", "--owner", "o", "--gate", "decision"])
                assert code == expected and output.getvalue().startswith("ESCALATE:" if expected else "READY"), output.getvalue()
                assert gates == before and set(calls) <= {"task-list", "gate-list"}
                print("PASS", name)

            successor = Path(tmp) / "successor"
            subprocess.run(["git", "worktree", "add", "-q", "--detach",
                            str(successor), sha], check=True)
            handoff = ["handoff", "--run", "r", "--sha", sha, "--next-worktree",
                       str(successor), "--gate-task", "g", "--verify-task", "v"]

            def handoff_case(expected, risk="T2"):
                output = StringIO()
                calls.clear()
                with patch.object(subprocess, "run", cli), redirect_stderr(output), redirect_stdout(output):
                    code = guard.main(handoff + ["--risk", risk])
                assert code == expected, output.getvalue()
                assert calls == ["task-list"], calls
                if expected == 0:
                    assert output.getvalue().splitlines() == ["sha:" + sha, "READY"]

            handoff_case(0)
            handoff_case(1, "T3")
            unexpected = successor / "untracked"
            unexpected.write_text("changed")
            handoff_case(1)
            unexpected.unlink()
            review = reports / "v.md"
            valid_review = review.read_text()
            review.write_text(valid_review.replace(sha, "0" * 40))
            handoff_case(1)
            review.write_text(valid_review)
            print("PASS handoff with same-SHA reviews, no owner gate, and fail-closed checks")

            case("open-after-both-pass", 0, "open")
            tasks[2]["status"] = "blocked"
            case("blocked-owner-before-open", 1, "open")
            case("blocked-owner-without-gate", 1)
            gates.append(dict(id="decision", run_id="r", task_id="o", status="pending"))
            tasks[2]["status"] = "ready"
            case("ready-owner-before-accept", 1)
            tasks[2]["status"] = "blocked"
            nested = ("\n\nRead-only. Recompute the writer identity.\n\n# Original card\n"
                      "# T-005.2 — reject early acceptance\nROLE: implementation-worker\n"
                      "REPORT: .harness-orca/reports/writer.md\n\n# Writer report\n"
                      f"ROLE: implementation-worker\n{candidate}")
            gate_header = (f"# Gate: T-005.2 Rule #9\nROLE: gate-checker\nRISK: T2\nBASE: {sha}\n"
                           "CANDIDATE POLICY: sha\nREPORT: .harness-orca/reports/g.md\n"
                           f"WORKTREE: name:harness-orca-T-005-2\n{candidate}")
            tasks[0]["spec"] = (gate_header + nested).replace("\n", "\r\n")
            tasks[2]["spec"] = ("# Owner acceptance: T-005.2\n\n" + tasks[2]["spec"]).replace("\n", "\r\n")
            case("native-crlf-embedded-cards", 0)
            native = tasks[0]["spec"]
            tasks[0]["spec"] = native.replace("RISK: T2", "ROLE: gate-checker\r\nRISK: T2")
            case("duplicate-header-role", 1)
            tasks[0]["spec"] = native.replace(candidate + "\r\n", "", 1)
            case("candidate-only-in-writer-report", 1)
            tasks[0]["spec"] = native
            verifier = reports / "v.md"
            valid = verifier.read_text()
            verifier.unlink()
            case("early-chat-accept", 1)
            verifier.write_text(valid)
            gate = reports / "g.md"
            passed = gate.read_text()
            gate.write_text(passed.replace("GATE_RESULT: PASS", "GATE_RESULT: REWORK"))
            case("missing-gate-pass", 1)
            gate.write_text(passed)
            verifier.write_text(valid.replace("VERDICT: PASS", "VERDICT: BLOCKED"))
            case("blocked-verifier", 1)
            verifier.write_text(valid.replace("VERDICT: PASS", "\n# Previous report\nVERDICT: PASS"))
            case("embedded-verdict-only", 1)
            verifier.write_text(valid.replace("RUN: r", "RUN: other"))
            case("wrong-report-run", 1)
            verifier.write_text(valid.replace("TASK: v", "TASK: old"))
            case("wrong-verifier-task", 1)
            verifier.write_text(valid)
            tasks[1]["status"] = "dispatched"
            case("incomplete-verifier", 1)
            tasks[1]["status"] = "completed"
            gates[0]["task_id"] = "other"
            case("wrong-owner-gate", 1)
            gates[0]["task_id"] = "o"
            case("pending-gate-both-pass", 0)
            Path("new.txt").write_bytes(b"one")
            fingerprint = "CANDIDATE: " + guard.current_candidate(root, f"CANDIDATE: fingerprint\nBASE: {sha}")
            for task in tasks:
                spec = task["spec"].replace("\r\n", "\n").replace(candidate, fingerprint)
                if "BASE: " not in spec:
                    spec += "\nBASE: " + sha
                task["spec"] = spec.replace("\n", "\r\n")
            for path in (gate, verifier):
                path.write_text(path.read_text().replace(candidate, fingerprint))
            case("current-fingerprint", 0)
            Path("new.txt").write_bytes(b"two")
            case("stale-untracked-content", 1)


if __name__ == "__main__":
    run()
