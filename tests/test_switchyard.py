"""Protect the matched inputs and the diagnostic split in the switchyard pair."""

import json
import random
import unittest
from pathlib import Path
from unittest.mock import Mock

from harness_lab.runtime.protocol import load_protocol
from harness_lab.task_graders import switchyard

ROOT = Path(__file__).resolve().parents[1]


class SwitchyardTests(unittest.TestCase):
    def test_matched_fixtures_and_clocks(self):
        text, visual = (
            ROOT / "tasks" / f"switchyard-{arm}" for arm in ("text", "visual")
        )
        for path in (
            "public/switchyard.py",
            "public/tests/test_public.py",
            "private/test_acceptance.py",
        ):
            self.assertEqual((text / path).read_bytes(), (visual / path).read_bytes())

        def contract(root):
            return (root / "public/task.md").read_text().split("Each state has", 1)[1]

        self.assertEqual(contract(text), contract(visual))
        config = load_protocol("switchyard-text-120-v1")
        config.update(view_image=True, protocol="switchyard-visual-120-v1")
        self.assertEqual(config, load_protocol("switchyard-visual-120-v1"))

    def test_table_matches_oracle_and_undo_keeps_source(self):
        lines = (
            (ROOT / "tasks/switchyard-text/public/routes.txt").read_text().splitlines()
        )
        self.assertEqual(lines[0].split(), ["source", "red", "blue"])
        self.assertEqual([row.split()[0] for row in lines[1:]], list("ABCDEF"))
        for line in lines[1:]:
            start, red, blue = line.split()
            for cmd, end in (("r", red), ("b", blue)):
                self.assertEqual(
                    switchyard.trace(start, cmd + "uu"), start + end + start * 2
                )
        self.assertEqual(switchyard.trace("C", "rbbru|u"), "CBDEFEEE")

    def test_edge_and_history_failures_report_separately(self):
        gate = Mock(rng=random.Random(123))
        gate.case.return_value.result = {"ok": True, "stderr": ""}

        def answers(_):
            inputs = json.loads(gate.case.call_args.args[1]["probe/inputs.json"])
            outputs = {name: switchyard.trace(*args) for name, args in inputs.items()}
            outputs["arrow-r-C"] = "CD"
            del outputs["history-B"]
            return outputs

        gate.json.side_effect = answers
        switchyard.check(gate)
        records = [c.args for c in gate.record.call_args_list]
        self.assertEqual(len(records), 24)
        self.assertEqual(
            {name: detail for name, ok, detail in records if not ok},
            {
                "arrow-r-C": {"expected": "CB", "actual": "CD"},
                "history-B": {
                    "expected": switchyard.trace("B", "rbubuuurbb|uubruu"),
                    "actual": None,
                },
            },
        )
