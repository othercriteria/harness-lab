"""The host checker accounts for fixtures it cannot execute."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from harness_lab.runtime.protocol import admit_tasks, tasks
from harness_lab.verification import fixtures as check_fixtures


class FixtureScopeTests(unittest.TestCase):
    def test_admit_from_the_selected_tree_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder, name in (("tasks", "live"), ("archive", "retired")):
                target = root / folder / name
                target.mkdir(parents=True)
                (target / "task.json").write_text('{"split":"reserved"}')
            self.assertEqual(tasks(root), ["live"])
            admit_tasks(["live"], "reserved", root)
            with self.assertRaisesRegex(ValueError, "is reserved"):
                admit_tasks(["live"], "development", root)
            for name in ("retired", "config-overlay", "../archive/retired"):
                with (
                    self.subTest(name=name),
                    self.assertRaisesRegex(ValueError, "Unknown task"),
                ):
                    admit_tasks([name], "reserved", root)

    def test_unknown_policy_is_an_error(self):
        for metadata in (
            {"origin": "unknown"},
            {"fixture_validation": "unknown"},
            {"kind": "contract-triage"},
        ):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                check_fixtures.separate_evaluation(metadata)

    def test_deferred_only_inventory_has_no_pass_and_never_executes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, metadata in {
                "imported": {"origin": "imported"},
                "isolated": {"fixture_validation": "isolated-only"},
                "triage": {
                    "kind": "contract-triage",
                    "requires_outer_adjudication": True,
                },
            }.items():
                task = root / "tasks" / name
                task.mkdir(parents=True)
                (task / "task.json").write_text(json.dumps(metadata))
            report = root / "report.json"
            with (
                patch.object(check_fixtures, "ROOT", root),
                patch.object(check_fixtures, "run_suite", side_effect=AssertionError),
                patch.object(
                    sys, "argv", ["check", "--host-eligible", "--report", str(report)]
                ),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(check_fixtures.main(), 1)
                with self.assertRaisesRegex(ValueError, "host execution refused"):
                    check_fixtures.check_task(root / "tasks" / "imported")
            result = json.loads(report.read_bytes())
            self.assertFalse(result["passed"])
            self.assertEqual(result["tasks"], [])
            self.assertEqual(
                result["requires_separate_evaluation"],
                {
                    "imported": "separate isolated evaluator",
                    "isolated": "isolated-only validation",
                    "triage": "outer adjudication",
                },
            )

    def test_parallel_checks_keep_report_order_and_propagate_failure(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("bravo", "alpha", "private"):
            task = root / "tasks" / name
            task.mkdir(parents=True)
            metadata = (
                {"fixture_validation": "isolated-only"} if name == "private" else {}
            )
            (task / "task.json").write_text(json.dumps(metadata))
        both_running = Barrier(2, timeout=5)

        def check(task):
            self.assertIn(task.name, {"alpha", "bravo"})
            both_running.wait()
            return {"task": task.name, "valid": task.name == "bravo"}

        report = root / "report.json"
        with (
            patch.object(check_fixtures, "ROOT", root),
            patch.object(check_fixtures, "check_task", check),
            patch.object(
                sys,
                "argv",
                ["check", "--host-eligible", "-j", "2", "--report", str(report)],
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(check_fixtures.main(), 1)
        result = json.loads(report.read_bytes())
        self.assertEqual([row["task"] for row in result["tasks"]], ["alpha", "bravo"])
        self.assertFalse(result["passed"])
        self.assertEqual(
            result["requires_separate_evaluation"],
            {"private": "isolated-only validation"},
        )
