import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.observatory.harbor import HarborCatalog
from harness_lab.operator.harbor_benchmark import declare


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "panel"
        self.trials = self.root / "trials"
        self.trials.mkdir(parents=True)
        self.catalog = HarborCatalog([self.root])
        self.freeze = {
            "dataset": {
                "name": "demo/python",
                "task_count": 80,
                "version": "sha256:" + "a" * 64,
            },
            "tasks": {
                "first": {
                    "task_checksum": "b" * 64,
                    "pin": "demo/first@sha256:" + "c" * 64,
                }
            },
            "cells": [
                dict(
                    task="first",
                    profile="low",
                    seed=i,
                    runner="worker",
                    label=f"group{i}",
                )
                for i in range(3)
            ],
            "private": "do not expose",
        }
        self.path = self.root / "freeze.json"
        self.path.write_text(json.dumps(self.freeze))

    def publish(self, i, reward=1):
        trial = self.trials / f"h79-first-group{i}"
        trial.mkdir()
        config = {
            "agent": {
                "import_path": "harbor_worker:Worker",
                "model_name": "model",
                "kwargs": {
                    "task_key": "first",
                    "worker_profile": "low",
                    "seed": i,
                    "control": False,
                },
            }
        }
        (trial / "config.json").write_text(json.dumps(config))
        (trial / "timing.json").write_text('{"run_monotonic_seconds":3.5}')
        result = {
            "trial_name": trial.name,
            "task_checksum": "b" * 64,
            "config": config,
            "verifier_result": {"rewards": {"reward": reward}},
            "reward_valid": True,
        }
        (trial / "result.json").write_text(json.dumps(result))
        return trial

    def report(self):
        return self.catalog.run("panel")["benchmark"]

    def test_opt_in_partial_queue_restart_and_undeclared_retry(self):
        self.publish(0, 0)
        self.publish(4)
        (self.trials / "hx-first-oracle-abcd").mkdir()
        self.assertNotIn("benchmark", self.catalog.run("panel"))
        declare(self.root, "Demo")
        first = self.report()
        self.assertEqual(first["expected"], 3)
        self.assertEqual(first["selected"], 1)
        self.assertEqual(first["counts"], {"valid": 1, "absent": 2})
        self.assertEqual(first["extra"], ["h79-first-group4"])
        self.assertEqual((first["ones"], first["zeros"]), (0, 1))
        self.assertEqual(first["timing"]["trial"], {"recorded": 1, "seconds": 3.5})
        self.assertEqual(first["timing"]["agent"]["recorded"], 0)
        self.assertNotIn("do not expose", json.dumps(first))
        self.assertIn("1/3 valid", self.catalog.run("panel", False)["state"])
        self.publish(2)
        partial = self.publish(1) / "result.json"
        full = partial.read_text()
        partial.write_text("{")
        self.assertEqual(self.report()["counts"], {"valid": 2, "unreadable": 1})
        partial.write_text(full)
        self.assertEqual(self.report()["counts"], {"valid": 3})
        self.assertEqual(self.report()["zeros"], 1)
        self.assertEqual(self.report()["entries"][1]["seed"], 1)

    def test_stops_validity_and_mismatched_receipts_are_distinct(self):
        declare(self.root, "Demo")
        for i, fields in enumerate(
            [
                {"exception_info": {"exception_type": "AgentTimeoutError"}},
                {"reward_valid": False},
                {"task_checksum": "wrong"},
            ]
        ):
            path = self.publish(i) / "result.json"
            path.write_text(json.dumps(json.loads(path.read_text()) | fields))
        report = self.report()
        self.assertEqual(report["counts"], {"valid": 1, "invalid": 1, "mismatch": 1})
        self.assertEqual(report["ones"], 1)
        self.assertEqual(sum(report["stops"].values()), 1)
        config = self.trials / "h79-first-group0/config.json"
        config.write_text(config.read_text().replace('"low"', '"high"'))
        self.assertEqual(self.report()["ones"], 0)

    def test_changed_or_invalid_declaration_fails_closed(self):
        declare(self.root, "Demo")
        with self.assertRaises(FileExistsError):
            declare(self.root, "Another")
        self.path.write_text(self.path.read_text() + " ")
        self.assertIn("error", self.report())
        self.path.rename(self.root / "other")
        self.path.symlink_to("other")
        self.assertIn("error", self.report())
        self.path.unlink()
        self.path.write_text('{"dataset":{"name":null}}')
        (self.root / "benchmark.json").unlink()
        with self.assertRaises(ValueError):
            declare(self.root, "Demo")

    def test_duplicate_slots_rejected(self):
        self.freeze["cells"].append(self.freeze["cells"][0])
        self.path.write_text(json.dumps(self.freeze))
        with self.assertRaises(ValueError):
            declare(self.root, "Demo")
