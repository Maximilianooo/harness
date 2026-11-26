import codecs
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from planning_inputs import read_plan, read_verdict


TEMPLATES = Path(__file__).resolve().parents[1] / "skills/harness-orca/templates"


class PlanningInputs(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "input"
        self.sample = (TEMPLATES / "plan.md").read_text(encoding="utf-8")
        self.plan = read_plan(TEMPLATES / "plan.md")
        self.ids = dict(item_id="B", run_id="run", task_id="task", session_id="session", dispatch_id="dispatch")
        self.report = dict(self.ids, plan_id="T-001", revision=1, plan_sha256=self.plan["plan_sha256"],
                           verdict="PASS", justification="The criterion can be checked.",
                           evidence="Row B names the fields that identify the author.")

    def test_sample(self):
        self.assertEqual(self.plan["plan_id"], "T-001")
        self.assertEqual(self.plan["revision"], 1)
        self.assertEqual(list(self.plan["items"]), list("ABCDE"))
        self.assertEqual(self.plan["items"]["E"]["dependencies"], ["C", "D"])
        self.assertIsNone(self.plan["items"]["A"]["verdict"])

    def test_exact_bytes(self):
        for bom in (b"", codecs.BOM_UTF8):
            for ending in ("\n", "\r\n"):
                for final in ("", ending):
                    raw = bom + (self.sample.rstrip("\n").replace("\n", ending) + final).encode()
                    self.path.write_bytes(raw)
                    self.assertEqual(read_plan(self.path)["plan_sha256"], hashlib.sha256(raw).hexdigest())

    def reject_plan(self, old, new):
        self.assertIn(old, self.sample)
        self.path.write_bytes(self.sample.replace(old, new, 1).encode())
        with self.assertRaises(ValueError):
            read_plan(self.path)

    def test_plan_id(self):
        self.reject_plan("# T-001", "# ..")

    def test_positive_revision(self):
        self.reject_plan("Редакция 1", "Редакция 0")

    def test_initial_plan_status(self):
        self.reject_plan("статус draft", "статус reviewed")

    def test_owner_slot(self):
        self.reject_plan("Решение владельца ожидается.", "")

    def test_requires_items(self):
        rows = "\n".join(line for line in self.sample.splitlines() if line[:4] in [f"| {k} " for k in "ABCDE"])
        self.reject_plan(rows, "")

    def test_duplicate_item(self):
        self.reject_plan("| B |", "| A |")

    def test_invalid_item_id(self):
        self.reject_plan("| B |", "| ../B |")

    def test_required_item_fields(self):
        row = next(line for line in self.sample.splitlines() if line.startswith("| A |"))
        for index in (2, 3, 5):
            with self.subTest(index=index):
                parts = row.split("|")
                parts[index] = " "
                self.reject_plan(row, "|".join(parts))

    def test_status_slot(self):
        self.reject_plan("| draft |", "| approved |")

    def test_verdict_slot(self):
        self.reject_plan("| draft | — |", "| draft | PASS |")

    def test_unknown_dependency(self):
        self.reject_plan("| A, B |", "| A, Z |")

    def test_cycle(self):
        self.reject_plan("| A, B |", "| A, E |")

    def verdict(self, **changes):
        self.path.write_bytes(json.dumps(dict(self.report, **changes)).encode())
        return read_verdict(self.path, self.plan, **self.ids)

    def test_enum(self):
        schema = json.loads((TEMPLATES / "planning-verdict.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(schema["required"]), self.report.keys())
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["verdict"]["enum"], ["PASS", "FORK", "NEED_INFO", "BLOCKED"])
        for value in schema["properties"]["verdict"]["enum"]:
            self.assertEqual(self.verdict(verdict=value)["verdict"], value)

    def test_unknown_verdict(self):
        with self.assertRaises(ValueError):
            self.verdict(verdict="APPROVED")

    def test_closed_object(self):
        with self.assertRaises(ValueError):
            self.verdict(extra="value")

    def test_missing_fields(self):
        for key in self.report.copy():
            with self.subTest(key=key):
                saved = self.report.pop(key)
                with self.assertRaises(ValueError):
                    self.verdict()
                self.report[key] = saved

    def test_required_text(self):
        for key in ("evidence", "justification", *self.ids, "plan_id"):
            for value in ("  ", 1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.verdict(**{key: value})

    def test_receipt_and_snapshot_binding(self):
        for key in ("plan_sha256", "revision", "plan_id", *self.ids):
            value = {"revision": 2, "plan_sha256": "a" * 64, "item_id": "A"}.get(key, "other")
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                self.verdict(**{key: value})

    def test_malformed_digest_even_if_snapshot_matches(self):
        for digest in (None, "A" * 64, "g" * 64, "a" * 63, "a" * 65, "a" * 64 + "\n"):
            self.plan["plan_sha256"] = digest
            with self.subTest(digest=digest), self.assertRaisesRegex(ValueError, "plan_sha256"):
                self.verdict(plan_sha256=digest)

    def test_unknown_item_even_if_receipt_matches(self):
        self.ids["item_id"] = "Z"
        with self.assertRaises(ValueError):
            self.verdict(item_id="Z")

    def test_revision_type(self):
        for value in (True, "1", 1.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.verdict(revision=value)

    def test_invalid_report_encoding_or_framing(self):
        for raw in (b"\xff", b"[]", b"{} {}", b"~~~json\n{}\n~~~"):
            self.path.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                read_verdict(self.path, self.plan, **self.ids)

    def test_duplicate_key(self):
        self.path.write_bytes(('{"verdict": "BLOCKED", ' + json.dumps(self.report)[1:]).encode())
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_verdict(self.path, self.plan, **self.ids)

