"""Coverage of repeated visible bytes is a cue, never an execution decision."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from harness_lab.context.survey import Survey, advice, compare


class SurveyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.history = SimpleNamespace(root=Path(temp.name), records={})
        self.survey = Survey()
        self.data = b"untrusted output long enough\n" * 400

    def boundary(self, tree="tree", **facts):
        history = self.history
        name = f"o{len(history.records) + 1:04d}"
        history.records[name] = {}
        (history.root / f"{name}.txt").write_bytes(self.data)
        return self.survey.boundary(
            history,
            {"file_comparison": "captured", "current_tree_sha256": tree, **facts},
        )

    def test_one_prompt_after_two_large_repeats_only(self):
        self.assertFalse(self.boundary()["advised"])
        self.assertFalse(self.boundary()["advised"])
        report = self.boundary()
        self.assertTrue(report["advised"])
        self.assertEqual(report["previous_context_overlap_bytes"], len(self.data))
        self.assertNotIn("untrusted", advice(report))
        self.assertIsNone(self.boundary())

    def test_change_or_missing_comparison_restarts_streak(self):
        self.boundary()
        self.boundary()
        self.assertEqual(self.boundary("new")["consecutive_matches"], 0)
        self.assertFalse(self.boundary("new")["advised"])
        self.assertIsNone(self.boundary("new", file_comparison="unavailable"))
        self.assertEqual(self.boundary("new")["consecutive_matches"], 0)
        self.assertIsNone(self.boundary(starter_job={"state": "running"}))

    def test_overlap_uses_bytes_without_double_counting_or_joining_outputs(self):
        block = ("λ" * 10 + "\n").encode() * 8
        seen, _, hits = compare([block, block], set())
        self.assertEqual(hits, 0)
        self.assertEqual(compare([block[:84], block[84:]], seen)[2], 0)
        _, size, hits = compare([b"new\n" + block + b"extra\n", block], seen)
        self.assertEqual(size, len(block) * 2 + 10)
        self.assertEqual(hits, len(block) * 2)

    def test_small_or_sparse_matches_are_silent(self):
        self.data = self.data[:1000]
        for _ in range(3):
            self.assertFalse(self.boundary()["advised"])
        self.data = b"abc\n" * 3000
        self.assertEqual(compare([self.data], set())[0], set())
