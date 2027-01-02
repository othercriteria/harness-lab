"""Submitted tests are an independent deliverable, even for correct code."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from harness_lab.runtime.control import DeadlineExceeded
from harness_lab.runtime.trial import coding_success
from harness_lab.verification.test_delivery import check


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.work = self.root / "submission"
        self.public = self.root / "public"
        for path in (self.work, self.public):
            (path / "tests").mkdir(parents=True)
            (path / "tests/test_public.py").write_bytes(b"supplied")
        self.runtime = Mock()

    def replay(self, stderr, code=0, remaining=12):
        result = dict(
            stderr=stderr,
            ok=code == 0,
            returncode=code,
            stopped_by=None,
            wall_seconds=0.2,
        )
        self.runtime.sandbox.return_value = result, None
        return check(self.runtime, self.work, self.public, 21, self.root, remaining)

    def test_discovery_and_success_gate(self):
        product = dict(
            verified_correctness=True, clean_agent_completion=True, within_budget=True
        )
        self.assertTrue(coding_success(product))
        for text, code, status, passed in (
            ("Ran 22 tests in 0.14s\n\nOK\n", 0, "passed", True),
            ("Ran 21 tests in 0.14s\n\nOK\n", 0, "no_added_pass", False),
            (
                "Ran 23 tests in 0.14s\n\nOK (skipped=1, expected failures=1)\n",
                0,
                "no_added_pass",
                False,
            ),
            ("SyntaxError", 1, "discovery_failed", False),
            ("", 0, "unavailable", None),
        ):
            with self.subTest(text=text):
                receipt = self.replay(text, code)
                self.assertEqual(receipt["status"], status)
                self.assertIs(receipt["passed"], passed)
                self.assertIs(
                    coding_success(product | dict(test_delivery=receipt)),
                    passed is True,
                )
        args, kwargs = self.runtime.sandbox.call_args
        self.assertEqual(kwargs, {})
        self.assertEqual(args[0], self.work)
        self.assertEqual(args[1]["mode"], "tool")
        self.assertEqual(args[1]["timeout"], 5)
        self.assertEqual(
            args[1]["arguments"], {"command": "python -m unittest discover -s tests"}
        )

    def test_supplied_suite_must_stay_intact(self):
        (self.work / "tests/test_public.py").write_bytes(b"changed")
        receipt = self.replay("Ran 24 tests in 0.1s\n\nOK\n")
        self.assertEqual(receipt["changed_supplied_files"], ["test_public.py"])
        self.assertFalse(receipt["passed"])

    def test_expired_clock_never_launches(self):
        with self.assertRaises(DeadlineExceeded):
            self.replay("", remaining=0)
        self.runtime.sandbox.assert_not_called()
