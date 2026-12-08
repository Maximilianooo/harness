"""Regression fixtures for the offline profile; no Orca runtime or workers."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
RAISE = "raise SystemExit(1)"
EXPORTER = """
import argparse
from pathlib import Path
import sys

parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
snapshot = Path("contracts/openapi/ocr-service.openapi.json")
if args.check:
    print("OpenAPI snapshot is stale: " + str(snapshot), file=sys.stderr)
    sys.exit(1)
args.output.write_text(Path("schema-input.json").read_text())
"""


@unittest.skipUnless(sys.platform == "linux" and shutil.which("bwrap"), "requires Linux Bubblewrap")
class IsolationEvidenceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="orca-evidence-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        base = self.root/"base"
        for path, content in {"existing.py": "x = 0\n", "scripts/export_openapi.py": EXPORTER,
                              "contracts/openapi/ocr-service.openapi.json": "{}\n",
                              "schema-input.json": '{"openapi":"3.1.0"}\n'}.items():
            file = base/path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        self.git(base, "init", "-q")
        self.git(base, "add", ".")
        self.git(base, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Fixture BASE")
        self.base = self.git(base, "rev-parse", "HEAD")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(self.root/"venv")], check=True)
        contract = self.root/"contract.md"
        contract.write_text("Fixture interface.\n")
        roles = {}
        stub = []
        for role, files in (
            ("implementation", [{"path": "existing.py", "operation": "modify"},
                                {"path": "new.py", "operation": "create"}]),
            ("test", [{"path": "test_only.py", "operation": "create"}]),
        ):
            directory = self.root/role
            self.git(self.root, "clone", "-q", "--no-local", "base", role)
            profile = self.root/(role+"-profile")
            profile.mkdir(mode=0o700)
            card = self.root/(role+".md")
            card.write_text(role+" fixture\n")
            index = len(stub)+1
            dispatch = dict(run_id="run_f00", task_id=f"task_f0{index}",
                            id=f"ctx_f0{index}", assignee_handle=f"term_f0{index}", status="dispatched")
            stub.append({"dispatch": dispatch, "task": {"id": dispatch["task_id"], "spec": card.read_text()}})
            (self.root/(role+".binding")).write_text(json.dumps(dict(
                run=dispatch["run_id"], task=dispatch["task_id"], dispatch=dispatch["id"],
                terminal=dispatch["assignee_handle"])))
            command = ["python", "-I", "-B", "-c",
                       "from pathlib import Path; assert not Path('/peer').exists(); "
                       "p=Path('/evidence/probe'); p.write_text(p.read_text()+'x' if p.exists() else 'x')"]
            roles[role] = dict(workspace=str(directory), card=str(card), card_sha256=self.sha(card),
                               candidates=files, client={"profile":str(profile)},
                               commands={"baseline":{"argv":command}}, required_candidate_checks=[])
        stub_data = self.root/"stub.json"
        stub_data.write_text(json.dumps(stub))
        orca = self.root/"orca-stub"
        orca.write_text("#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\n"
                        "rows=json.loads(Path(__file__).with_name('stub.json').read_text())\n"
                        "cmd=sys.argv[2]\n"
                        "if cmd=='dispatch-show': result={'dispatch':next(r['dispatch'] for r in rows "
                        "if r['task']['id']==sys.argv[sys.argv.index('--task')+1])}\n"
                        "elif cmd=='task-list': result={'tasks':[r['task'] for r in rows]}\n"
                        "else: raise SystemExit(64)\n"
                        "print(json.dumps({'ok':True,'result':result}))\n")
        orca.chmod(0o700)
        config = self.root/"config.json"
        config.write_text(json.dumps(dict(base=self.base, contract="contract.md",
                                         contract_sha256=self.sha(contract), state="state",
                                         orca="orca-stub", python="venv/bin/python", roles=roles)))
        self.env = {**os.environ, "ORCA_WSL_CONFIG": str(config)}

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def git(repo, *args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    def cli(self, name, *args, content=None, expected=0):
        result = subprocess.run([sys.executable, "-I", "-B", str(ROOT/(name+".py")), *args],
                                env=self.env, input=content, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout.strip()

    def edit(self, *args, content="x = 1\n", expected=0, role="implementation"):
        return self.cli("bridge", role, "edit", "--binding", str(self.root/(role+".binding")),
                        *args, content=content, expected=expected)

    def test_exact_edits_and_reciprocal_evidence(self):
        (self.root/"implementation"/"existing.py").chmod(0o600)
        self.cli("pair", "preflight")
        for role in ("implementation", "test"):
            self.cli("bridge", role, "baseline")
            self.cli("bridge", role, "baseline")
        for role in ("implementation", "test"):
            probe = self.root/"state"/role/"output"/"probe"
            self.assertEqual(probe.read_text(), "xx")
        self.edit(expected=64)
        self.edit("--path=../test/test_only.py", expected=64)
        self.edit("--path=test_only.py", expected=64)
        self.edit("--path=new.py", expected=64, role="test")
        self.edit("--path=existing.py")
        report = json.loads(self.cli("bridge", "implementation", "report"))
        self.assertEqual([f["state"] for f in report["files"]], ["modified", "absent"])
        self.edit("--path=new.py")
        changed = json.loads(self.cli("bridge", "implementation", "report"))
        self.assertNotEqual(report["candidate_fingerprint"], changed["candidate_fingerprint"])
        for f in changed["files"]:
            path = self.root/"implementation"/f["path"]
            self.assertEqual(f["candidate"]["sha256"], self.sha(path))
            self.assertEqual(f["candidate"]["git_blob"],
                             self.git(path.parent, "hash-object", "--no-filters", "--", path.name))
        existing = self.root/"implementation"/"existing.py"
        existing.chmod(0o755)
        self.cli("bridge", "implementation", "report", expected=64)
        existing.chmod(0o600)
        existing.unlink()
        self.cli("bridge", "implementation", "report", expected=64)
        existing.symlink_to(self.root/"test"/"existing.py")
        self.edit("--path=existing.py", expected=64)
        self.assertEqual((self.root/"test"/"existing.py").read_text(), "x = 0\n")

    def test_openapi_stale_snapshot_and_mismatch(self):
        candidate = self.root/"combined"
        self.git(self.root, "clone", "-q", "--no-local", "base", "combined")
        lock = self.root/"dependencies.lock"
        lock.write_text("fixture pinned interpreter\n")
        args = ("--base", str(self.root/"base"), "--candidate", str(candidate),
                "--evidence", str(self.root/"gate"), "--lock", str(lock),
                "--lock-sha256", self.sha(lock))
        result = Path(self.cli("openapi", *args))
        self.assertTrue(json.loads(result.read_text())["fresh_exports_equal"])
        (candidate/"schema-input.json").write_text('{"openapi":"different"}\n')
        result = Path(self.cli("openapi", *args, expected=1))
        self.assertFalse(json.loads(result.read_text())["fresh_exports_equal"])
        (candidate/"schema-input.json").write_text('{"openapi":"3.1.0"}\n')
        (candidate/"scripts/export_openapi.py").write_text(
            EXPORTER.replace("sys.exit(1)", RAISE).replace("OpenAPI snapshot is stale:", "Other failure:"))
        result = Path(self.cli("openapi", *args, expected=1))
        self.assertFalse(json.loads(result.read_text())["checks_match"])


if __name__ == "__main__":
    unittest.main()
