"""Receiver checks using complete archived receipts and deliberately inconsistent links."""

import json
import unittest
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded
from harness_lab.evidence.assignment import reconstruct

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples/maintainer-decisions"
REPAIR = (ROOT / "results/commission-repair-217.json").read_bytes()
SPLIT = (ROOT / "results/split-217.json").read_bytes()


def record(name):
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def repin(manifest, receipt):
    # Exercise the semantic checks even if the receiver updated the archive pin.
    data = encoded(receipt)
    manifest["receipt_sha256"] = digest(data)
    return reconstruct(manifest, data)


class AssignmentTests(unittest.TestCase):
    def test_repair_selection_and_return_have_opposite_dispositions(self):
        for name, cost, decision, advice, review, passed in (
            ("repair-a", 98.8048, "accepted", "take", "rejected", True),
            ("repair-b", 114.7945, "rejected", "repair", "accepted", False),
        ):
            with self.subTest(name=name):
                report = reconstruct(record(name), REPAIR)
                parent, child, back = report["steps"]
                self.assertEqual(report["disposition"], decision)
                self.assertIs(report["applied"], False)
                self.assertEqual((back["advice"], back["review"]), (advice, review))
                self.assertEqual(parent["job_id"], child["parent"])
                self.assertEqual(parent["subject"], child["subject"])
                self.assertEqual(back["subject"]["artifact_sha256"], child["artifact"])
                self.assertIn("repair", back["supplied_observation"])
                self.assertIsNone(child["supplied_observation"])
                self.assertEqual(
                    [x["passed"] for x in child["checks"]], [True, passed, True]
                )
                self.assertEqual(
                    len({x["public_contract"] for x in report["steps"]}), 3
                )
                self.assertAlmostEqual(report["dispatch_seconds"], cost)
                self.assertEqual(report["reserved_seconds"], 660)
                self.assertEqual(report["remaining_seconds"], 0)

    def test_split_does_not_charge_the_interleaved_control_or_count_its_landing(self):
        split = reconstruct(record("split"), SPLIT)
        self.assertAlmostEqual(split["dispatch_seconds"], 58.5219)
        self.assertEqual(split["disposition"], "rejected")
        self.assertIs(split["applied"], False)
        (joined,) = split["integrations"]
        self.assertFalse(joined["applied"])
        self.assertTrue(joined["passed"])
        self.assertEqual(joined["sandbox_seconds"], 1.3367)
        self.assertIsNone(split["steps"][0]["checks"][0]["passed"])
        combined = reconstruct(record("combined"), SPLIT)
        self.assertEqual(combined["dispatch_seconds"], 40.302)
        self.assertEqual(combined["disposition"], "accepted_with_repairs")
        self.assertIs(combined["applied"], True)
        (step,) = combined["steps"]
        self.assertNotEqual(step["artifact"], step["reviewed_artifact"])
        proposal, landing = combined["integrations"]
        self.assertTrue(landing["applied"])
        self.assertNotEqual(proposal["file_hashes"], landing["file_hashes"])
        m = record("combined")
        m["integrations"].pop()
        with self.assertRaisesRegex(ValueError, "landing checks"):
            reconstruct(m, SPLIT)

    def test_wrong_receipt_repeated_job_and_swapped_evidence(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            reconstruct(record("split"), REPAIR)
        m = record("repair-b")
        m["steps"].append(m["steps"][1])
        with self.assertRaisesRegex(ValueError, "duplicate job"):
            reconstruct(m, REPAIR)
        m = record("repair-a")
        m["steps"][1]["evidence"] = record("repair-b")["steps"][1]["evidence"]
        with self.assertRaisesRegex(ValueError, "check evidence"):
            reconstruct(m, REPAIR)

    def test_cleanup_pending_blocks_a_return_and_never_releases_the_reservation(self):
        m, receipt = record("repair-b"), json.loads(REPAIR)
        child, back = m["steps"][1:]
        m["decision_jobs"] = []
        receipt["jobs"]["b-child"]["cleanup"] = False
        child["evidence"] = None
        with self.assertRaisesRegex(ValueError, "commissioned work"):
            repin(m, receipt)
        del receipt["jobs"][back["job"]]
        back.update(job_id=None, evidence=None)
        report = repin(m, receipt)
        self.assertEqual(
            [s["state"] for s in report["steps"]], ["closed", "running", "pending"]
        )
        self.assertIsNone(report["remaining_seconds"])
        self.assertIsNone(report["dispatch_seconds"])
        self.assertIsNone(report["disposition"])
        self.assertIsNone(report["steps"][1]["artifact"])

    def test_pending_slot_cannot_hide_a_dispatch_or_create_a_reservation(self):
        m = record("split")
        m.update(decision_jobs=[], integrations=[])
        slot = m["steps"][1]
        slot.update(job_id=None, evidence=None)
        for key in (None, "evidence", "invented"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                slot["job"] = key
                reconstruct(m, SPLIT)

    def test_fixed_slots_and_missing_clocks(self):
        m, receipt = record("repair-a"), json.loads(REPAIR)
        for row in m["steps"][1:]:
            del receipt["jobs"][row["job"]]
            row.update(job_id=None, evidence=None)
        with self.assertRaisesRegex(ValueError, "decision"):
            repin(m, receipt)
        m["decision_jobs"] = []
        report = repin(m, receipt)
        self.assertEqual(report["remaining_seconds"], 480)
        self.assertEqual(report["dispatch_seconds"], 37.3178)
        del receipt["jobs"]["a-parent"]["seconds"]["dispatch"]
        self.assertIsNone(repin(m, receipt)["dispatch_seconds"])
        m["steps"][-1]["allocation"] = "parent"
        with self.assertRaisesRegex(ValueError, "Duplicate allocation"):
            repin(m, receipt)
        m["steps"][-1]["allocation"] = None
        with self.assertRaisesRegex(ValueError, "Missing allocation"):
            repin(m, receipt)

    def test_repinned_stale_observation_or_link(self):
        for key, field in (
            ("a-child", "checks"),
            ("a-child", "commission_sha256"),
            ("a-return", "subject"),
        ):
            with self.subTest(field=field):
                receipt = json.loads(REPAIR)
                receipt["jobs"][key][field] = receipt["jobs"]["b" + key[1:]][field]
                with self.assertRaises(ValueError):
                    repin(record("repair-a"), receipt)

    def test_conflicting_tree_and_applied_revision(self):
        for name, group in (
            ("split", "split"),
            ("combined", "both"),
            ("combined", "landing"),
        ):
            with self.subTest(group=group):
                receipt = json.loads(SPLIT)
                receipt["integration"][group]["tests"]["plan"] = "a" * 64
                with self.assertRaisesRegex(ValueError, "tree"):
                    repin(record(name), receipt)
        receipt = json.loads(SPLIT)
        receipt["application"]["artifact_sha256"] = receipt["jobs"]["both"][
            "artifact_sha256"
        ]
        with self.assertRaisesRegex(ValueError, "Applied tree"):
            repin(record("combined"), receipt)

    def test_accepted_advice_cannot_replace_rejected_patch_decision(self):
        m = record("repair-b")
        m["decision_jobs"] = [m["steps"][-1]["job_id"]]
        with self.assertRaisesRegex(ValueError, "decision"):
            reconstruct(m, REPAIR)

    def test_relabeling_cannot_invent_a_commission_or_increase_a_slot(self):
        m = record("split")
        m["steps"][1]["parent"] = m["steps"][0]["job_id"]
        with self.assertRaisesRegex(ValueError, "parent"):
            reconstruct(m, SPLIT)
        m = record("repair-a")
        m["steps"][0]["reserved_seconds"] = 660
        with self.assertRaisesRegex(ValueError, "reservation"):
            reconstruct(m, REPAIR)
        m["steps"][0]["allocation"] = "direct"
        with self.assertRaisesRegex(ValueError, "allocation"):
            reconstruct(m, REPAIR)
        m = record("combined")
        m["steps"][0]["reserved_seconds"] = True
        with self.assertRaisesRegex(ValueError, "duration"):
            reconstruct(m, SPLIT)

    def test_cli_reads_only_explicit_files_and_escapes_untrusted_text(self):
        import subprocess
        import sys
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "local.json"
            args = [
                sys.executable,
                "-BS",
                "-m",
                "harness_lab.evidence.assignment",
                str(path),
                "results/split-217.json",
            ]
            m = record("combined")
            m["objective"] = 'Review\n"case"\u202e'
            path.write_bytes(encoded(m))
            view = subprocess.check_output(args, cwd=ROOT, text=True)
            self.assertIn(json.dumps(m["objective"]), view)
            self.assertIn("Reviewed artifact", view)
            output = json.loads(subprocess.check_output([*args, "--json"], cwd=ROOT))
            self.assertEqual(output, reconstruct(m, SPLIT))
            path.write_bytes(b'{"objective":"control",' + encoded(m)[1:])
            bad = subprocess.run(args, cwd=ROOT, capture_output=True)
            self.assertEqual(bad.returncode, 2)
            self.assertFalse(bad.stdout)
            self.assertNotIn(b"Traceback", bad.stderr)
