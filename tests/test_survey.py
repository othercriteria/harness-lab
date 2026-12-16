"""Replay only archived model-visible bytes at stable reset boundaries."""

import hashlib
import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

survey = import_module("examples.harbor-terminus.replay_surveys")


class SurveyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.worker = Path(temp.name)
        self.archive = self.worker / "observations"
        self.archive.mkdir()
        self.records = []
        self.data = b"untrusted output long enough\n" * 400

    def boundary(self, tree="tree", **facts):
        i = len(self.records) + 1
        name = f"o{i:04d}"
        (self.archive / f"{name}.txt").write_bytes(self.data)
        self.records.append(
            {"id": name, "output_sha256": hashlib.sha256(self.data).hexdigest()}
        )
        (self.archive / "manifest.json").write_text(
            json.dumps({"observations": self.records})
        )
        reset = {
            "tool_calls": i,
            "resumption_digest": {
                "file_comparison": "captured",
                "current_tree_sha256": tree,
                **facts,
            },
        }
        (self.worker / f"fresh-context-reset-{i:03d}.json").write_text(
            json.dumps(reset)
        )
        return list(survey.replay(self.worker))

    def test_only_first_trigger_after_two_large_repeats(self):
        self.boundary()
        self.assertFalse(self.boundary()[-1]["would_advise"])
        rows = self.boundary()
        self.assertTrue(rows[-1]["would_advise"])
        self.assertEqual(rows[-1]["previous_context_overlap_bytes"], len(self.data))
        self.assertNotIn("untrusted", str(rows))
        self.assertEqual(rows, self.boundary())

    def test_change_or_missing_comparison_restarts_streak(self):
        self.boundary()
        self.boundary()
        self.assertEqual(self.boundary("new")[-1]["consecutive_matches"], 0)
        self.assertFalse(self.boundary("new")[-1]["would_advise"])
        self.assertEqual(
            self.boundary("new", file_comparison="unavailable")[-1]["reset"], 4
        )
        self.assertEqual(self.boundary("new")[-1]["consecutive_matches"], 0)
        self.assertEqual(
            self.boundary("new", starter_job={"state": "running"})[-1]["reset"], 6
        )

    def test_rejects_gaps_and_changed_observations(self):
        self.boundary()
        self.boundary()
        (self.archive / "o0002.txt").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            list(survey.replay(self.worker))
        (self.worker / "fresh-context-reset-001.json").unlink()
        with self.assertRaisesRegex(ValueError, "sequence"):
            list(survey.replay(self.worker))

    def test_overlap_uses_bytes_without_double_counting_or_joining_outputs(self):
        block = ("λ" * 10 + "\n").encode() * 8
        seen, _, hits = survey.compare([block, block], set())
        self.assertEqual(hits, 0)
        self.assertEqual(survey.compare([block[:84], block[84:]], seen)[2], 0)
        _, size, hits = survey.compare([b"new\n" + block + b"extra\n", block], seen)
        self.assertEqual(size, len(block) * 2 + 10)
        self.assertEqual(hits, len(block) * 2)

    def test_small_or_sparse_matches_are_silent(self):
        self.data = self.data[:1000]
        for _ in range(3):
            self.assertFalse(self.boundary()[-1]["would_advise"])
        self.data = b"abc\n" * 3000
        self.assertEqual(survey.compare([self.data], set())[0], set())
