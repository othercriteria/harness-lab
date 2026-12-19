"""Offline pin checks and simulated release feeds for the developer report."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from harness_lab.operator import PROJECT, pins


class PinReviewTests(unittest.TestCase):
    def test_current_checkout_is_readable_without_network(self):
        output = io.StringIO()
        with (
            patch.object(pins.urllib.request, "urlopen", side_effect=AssertionError),
            redirect_stdout(output),
        ):
            self.assertEqual(pins.report(PROJECT, offline=True), 0)
        self.assertEqual(output.getvalue().count("[offline]"), len(pins.SOURCES))

    def test_deferral_only_applies_to_the_reviewed_pair(self):
        for current, latest, status in (
            ("1", "1", "same"),
            ("1", "2", "deferred"),
            ("1", "3", "review"),
            ("0", "2", "review"),
        ):
            output = io.StringIO()
            with (
                patch.dict(
                    pins.SOURCES, {"harbor": ("pyproject.toml", "unused")}, clear=True
                ),
                patch.object(pins, "pinned", return_value=current),
                patch.object(pins, "latest", return_value=latest),
                patch.object(
                    pins.tomllib,
                    "loads",
                    return_value={
                        "harbor": {
                            "date": "2026-12-19",
                            "pin": "1",
                            "candidate": "2",
                            "reason": "test",
                        }
                    },
                ),
                redirect_stdout(output),
            ):
                self.assertEqual(pins.report(PROJECT, offline=False), 0)
            self.assertIn(f"[{status}]", output.getvalue())

    def test_only_one_matching_release_in_the_named_output(self):
        sibling = 'packages.qwen4-llama-server = f {\n  release = "other";\n};'
        block = 'packages.nano-llama-server = f {\n  # release = "old";\n  release = "b123";\n};'
        name = "nano-llama-server"
        self.assertEqual(pins.pinned(name, sibling + "\n" + block), "b123")
        for bad in (
            sibling,
            block + "\n" + block,
            block.replace("release =", "version ="),
        ):
            with self.assertRaises(ValueError):
                pins.pinned(name, bad)

    def test_unavailable_is_local_to_one_row_and_a_new_pair_needs_review(self):
        output = io.StringIO()
        replies = [
            io.BytesIO(json.dumps(doc).encode())
            for doc in (
                {"info": {"version": "9.9.9"}},
                {},
                {"version": "1.0\nunsafe"},
                {"tag_name": "b123"},
            )
        ]
        with (
            patch.object(pins.urllib.request, "urlopen", side_effect=replies),
            redirect_stdout(output),
        ):
            self.assertEqual(pins.report(PROJECT, offline=False), 1)
        self.assertEqual(output.getvalue().count("[unavailable]"), 2)
        self.assertIn("9.9.9  [review]", output.getvalue())
        self.assertIn("b123  [review]", output.getvalue())
        self.assertNotIn("\nunsafe", output.getvalue())
