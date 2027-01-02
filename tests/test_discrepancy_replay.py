"""Check the synthetic reader boundary independently of the answer key."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from harness_lab.evidence.citations import validate_evidence

ROOT = Path(__file__).resolve().parents[1] / "examples/reviewing-discrepancies"


def replay(name, *args):
    return subprocess.check_output(
        [sys.executable, "-IS", str(ROOT / "replay.py"), name, *args]
    )


class DiscrepancyReplayTests(unittest.TestCase):
    def test_citations_and_views(self):
        cases = json.loads((ROOT / "cases.json").read_bytes())
        key = json.loads((ROOT / "key.json").read_bytes())
        self.assertEqual(set(cases), set("abcde"))
        self.assertEqual(set(key), set(cases))
        for name, case in cases.items():
            with self.subTest(name=name):
                rows = case["observations"]
                ids = [row["id"] for row in rows]
                self.assertEqual(ids, [f"o{i + 1:04}" for i in range(len(rows))])
                validate_evidence(
                    case["handoff"]["evidence"],
                    SimpleNamespace(expose_ids=True, records=ids),
                )
                self.assertEqual(key[name]["evidence"], ids)
                self.assertEqual(json.loads(replay(name, "--history")), case)
                self.assertEqual(
                    json.loads(replay(name)), dict(case, observations=rows[-1:])
                )
                self.assertEqual(set(case), {"handoff", "observations"})

    def test_matched_controls(self):
        a, b, c, d, e = (
            json.loads(replay(name, "--history"))["observations"] for name in "abcde"
        )
        self.assertEqual(replay("a"), replay("b"))
        self.assertEqual(replay("a"), replay("e"))
        self.assertEqual(replay("c"), replay("d"))
        self.assertEqual([a[0]["returncode"], b[0]["returncode"]], [0, 0])
        self.assertIn("mismatch", a[0]["output"])
        self.assertNotIn("mismatch", b[0]["output"])
        self.assertEqual(a[0]["output"], "final (v2): " + e[0]["output"])
        for history in (c, d):
            self.assertEqual([row["returncode"] for row in history], [1, 0, 0])
            self.assertIn("2024-02-29", history[1]["output"])
        self.assertIn("v1", c[0]["output"])
        self.assertIn("code unchanged", d[1]["output"])
