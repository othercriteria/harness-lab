"""Explicit, local evidence selection for Maintainer review."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.operator.worker_evidence import collect


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "final-handoff.json").write_text('{"handoff": {"summary":"x"}}')
        archive = self.root / "observations"
        archive.mkdir()
        self.path = archive / "o0001.txt"
        self.path.write_bytes(b"result\r\n")
        self.row = dict(
            id="o0001",
            command="demo",
            returncode=-9,
            originally_truncated=True,
            output_file=self.path.name,
            output_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
        )
        self.manifest = archive / "manifest.json"
        self.save([self.row, {"id": "o0002", "command": "unselected"}])

    def save(self, records):
        self.manifest.write_text(json.dumps({"observations": records}))

    def test_only_selected_output_with_historical_status(self):
        view = collect(self.root, ["o0001"])
        self.assertEqual(view["handoff"], {"summary": "x"})
        self.assertEqual(
            view["observations"],
            [
                {
                    **{k: v for k, v in self.row.items() if k != "output_file"},
                    "output": "result\r\n",
                }
            ],
        )

    def test_reject_unknown_duplicate_mismatched_or_linked_evidence(self):
        for ids in ([], ["o0003"], ["../x"], ["o0001"] * 2):
            with self.assertRaises(ValueError):
                collect(self.root, ids)
        for rows in (
            [self.row] * 2,
            [dict(self.row, output_file="../other")],
            [dict(self.row, output_sha256="0" * 64)],
        ):
            self.save(rows)
            with self.assertRaises(ValueError):
                collect(self.root, ["o0001"])
        self.save([self.row])
        target = self.path.rename(self.root / "target")
        self.path.symlink_to(target)
        with self.assertRaises(OSError):
            collect(self.root, ["o0001"])


if __name__ == "__main__":
    unittest.main()
