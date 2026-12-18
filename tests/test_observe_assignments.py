"""Assignment discovery across campaign pages and package identities."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation.artifacts import digest, encoded
from harness_lab.observatory import assignments
from harness_lab.observatory.server import Evidence


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = root / "delegation"
        self.data = Evidence(root / "runs")

    def add(self, i, label, *, contract="a", profile="model-a", clean=True):
        identifier = f"{i:032x}"
        name = "delegate-" + identifier
        run = self.data.root / name
        run.mkdir(parents=True)
        command = run / "command.json"
        command.write_text("[]")
        os.utime(command, (i, i))
        package = {
            "admission": {"approved": True, "public_contract_sha256": contract * 64},
            "profile": profile,
            "files": {"private": "never display this"},
        }
        package_id = digest(encoded(package))
        path = self.store / "packages" / package_id
        path.mkdir(parents=True, exist_ok=True)
        (path / "package.json").write_bytes(encoded(package))
        job = self.store / "jobs" / identifier
        job.mkdir(parents=True)
        request = {
            "session_id": f"2026-12-01-operator-{i:03}",
            "package_id": package_id,
        }
        (job / "request.json").write_bytes(encoded(request))
        state = {
            "label": label,
            "state": "completed",
            "job_id": identifier,
            "package_id": package_id,
            "request_sha256": digest(encoded(request)),
        }
        (job / "state.json").write_bytes(encoded(state))
        result = {"clean_agent_completion": clean, "worker_task_seconds": i}
        (job / "result.json").write_bytes(encoded({"result": result}))
        return name, job, path

    def group(self, name):
        return self.data.run(name)["related_assignments"]

    def test_label_search_and_distinct_packages_across_pages(self):
        first, _, _ = self.add(1, "Fix check-unbound", clean=False)
        self.add(2, "Fix check-unbound", contract="b")
        last, _, _ = self.add(3, "Another label", profile="model-b")
        with patch.object(self.data, "run", wraps=self.data.run) as calls:
            page = self.data.runs(query="CHECK-UNBOUND", page_size=1, page=2)
            calls.assert_called_once_with(first, False)
        self.assertEqual((page["matching"], page["total"]), (2, 3))
        self.assertEqual(page["runs"][0]["assignment_label"], "Fix check-unbound")
        self.assertNotIn("related_assignments", page["runs"][0])
        self.assertEqual(self.data.runs(query=first)["matching"], 1)
        with patch.object(self.data, "trace", side_effect=AssertionError):
            group = self.group(first)
        self.assertEqual(group["public_contract_sha256"], "a" * 64)
        self.assertNotIn("never display", json.dumps(group))
        newest, oldest = group["attempts"]
        self.assertEqual([newest["run"], oldest["run"]], [last, first])
        self.assertEqual(newest["profile"], "model-b")
        self.assertEqual(oldest["session_id"], "2026-12-01-operator-001")
        self.assertIs(oldest["clean"], False)
        self.assertIs(newest["clean"], True)
        self.assertEqual(oldest["worker_seconds"], 1)
        self.assertEqual(self.group(last), group)

    def test_warm_cache_refreshes_after_replacement_or_removal(self):
        first, _, _ = self.add(1, "First")
        _, job, pkg = self.add(2, "Other", profile="model-b")
        self.assertIsNotNone(self.group(first))
        with patch.object(assignments, "_read", wraps=assignments._read) as read:
            self.group(first)
            self.assertFalse(
                any(
                    c.args[1].endswith(("state.json", "package.json"))
                    for c in read.call_args_list
                )
            )
        state = json.loads((job / "state.json").read_bytes())
        (job / "new").write_bytes(encoded(dict(state, label="Fresh")))
        (job / "new").replace(job / "state.json")
        self.assertEqual(self.data.runs(query="fresh")["matching"], 1)
        self.assertEqual(self.group(first)["attempts"][0]["label"], "Fresh")
        record = pkg / "package.json"
        original = record.read_bytes()
        record.write_bytes(original.replace(b"model-b", b"model-c"))
        self.assertIsNone(self.group(first))
        record.write_bytes(original)
        self.assertIsNotNone(self.group(first))
        record.rename(pkg / "alias")
        record.symlink_to(pkg / "alias")
        self.assertIsNone(self.group(first))
        record.unlink()
        self.assertIsNone(self.group(first))
        self.assertEqual(self.data.runs(query="fresh")["matching"], 1)

    def test_unknown_fields_are_not_negative_results_or_false_links(self):
        first, _, _ = self.add(1, "First")
        other, job, _ = self.add(2, None)
        (job / "result.json").unlink()
        request = json.loads((job / "request.json").read_bytes())
        request["session_id"] = "2026-12-01-substituted-001"
        (job / "request.json").write_bytes(encoded(request))
        row = self.group(first)["attempts"][0]
        for key in (
            "label",
            "session_id",
            "worker_seconds",
            "clean",
            "review",
            "delivery",
        ):
            self.assertIsNone(row[key])
        self.assertEqual(self.data.runs(query=other)["matching"], 1)
        (job / "result.json").write_bytes(
            encoded(
                {"result": None, "trial_evidence": {"clean_agent_completion": True}}
            )
        )
        self.assertIs(self.group(first)["attempts"][0]["clean"], True)
        (job / "state.json").write_text('{"job_id":"mismatch"}')
        self.assertIsNone(self.group(first))
        (job / "state.json").unlink()
        self.assertIsNone(self.group(other))

    def test_review_and_delivery_require_bound_evidence_and_refresh(self):
        first, _, _ = self.add(1, "First")
        _, job, _ = self.add(2, "Second")
        self.assertIsNone(self.group(first)["attempts"][0]["review"])
        state = json.loads((job / "state.json").read_bytes())
        (job / "artifact").mkdir()
        (job / "artifact/artifact.json").write_bytes(b"{}")
        review = {
            "job_id": job.name,
            "package_id": state["package_id"],
            "artifact_sha256": digest(b"{}"),
            "decision": "accepted",
        }
        (job / "review.json").write_bytes(encoded(review))
        binding = {"job_id": job.name, "review_sha256": digest(encoded(review))}
        delivery = dict(
            binding,
            state="MERGED",
            pr="https://github.com/org/repo/pull/2",
            revision="a" * 40,
            head="c" * 40,
            tree="b" * 40,
            checks="private",
            observed_at="2026-12-01T00:00:00Z",
        )
        (job / "delivery.json").write_bytes(encoded(delivery))
        row = self.group(first)["attempts"][0]
        self.assertEqual(row["review"], "outer review accepted")
        self.assertIsNone(row["delivery"])
        (job / "application.json").write_bytes(
            encoded(
                dict(
                    binding,
                    state="applied",
                    applied=True,
                    artifact_sha256=digest(b"{}"),
                )
            )
        )
        second, selected = self.group(first)["attempts"]
        self.assertEqual(second["delivery"]["state"], "MERGED")
        self.assertTrue(second["delivery"]["head_changed"])
        self.assertNotIn("checks", second["delivery"])
        self.assertIsNone(selected["delivery"])
        (job / "artifact/artifact.json").write_bytes(b"changed")
        second = self.group(first)["attempts"][0]
        self.assertIsNone(second["delivery"])
        self.assertIn("reconciliation", second["review"])
