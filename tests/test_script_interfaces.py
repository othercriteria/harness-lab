"""Exercise filename entry points from an operator's working directory."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ScriptInterfaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)

    def invoke(self, name, *args):
        return subprocess.run(
            [sys.executable, "-EBS", SCRIPTS / name, *args],
            cwd=self.cwd,
            # No service, GPU or external binary is needed for these commands.
            env=os.environ
            | {
                "PATH": str(self.cwd),
                "LOCAL_HARNESS_ROOT": str(self.cwd / "store"),
                "BIG_MODELS_ROOT": str(self.cwd / "weights"),
                "BIG_MODELS_GPU_LOCK_FD": "123",
            },
            text=True,
            capture_output=True,
            timeout=10,
        )

    def test_lab_subcommand_help_comes_from_owning_parser(self):
        for command, expected in (
            ("observe", "--harbor"),
            ("registry", "verify"),
            ("results", "--report"),
            ("session", "probe"),
            ("pilot", "--prefix-warmup-request"),
            ("doctor", "--probe-package-network"),
        ):
            with self.subTest(command=command):
                result = self.invoke("lab.py", command, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"lab.py {command}", result.stdout)
                self.assertIn(expected, result.stdout)

    def test_job_options_belong_to_their_operation(self):
        result = self.invoke("delegate_job.py", "cancel", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--reason", result.stdout)
        self.assertNotIn("--timeout", result.stdout)
        result = self.invoke("delegate_job.py", "status", "unused", "--reason", "mistake")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_relative_campaign_with_incomplete_trial(self):
        trial = self.cwd / "store/runs/campaign/experiment/trial-001"
        trial.mkdir(parents=True)
        (trial / "summary.json").write_text('{"success": false}')
        (trial.parent / "summary.json").write_text(
            json.dumps({"trials": [{"path": str(trial)}]})
        )
        result = self.invoke(
            "lab.py", "results", "store/runs/campaign", "--report", "summary.json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.cwd / "summary.json").read_text())
        self.assertEqual(len(report["campaigns"]), 1)
        (row,) = report["campaigns"][0]["trials"]
        self.assertIsNone(row["task_wall_seconds"])
        self.assertIsNone(row["parent_process_wall_seconds"])
        self.assertIn("trial-001", result.stdout)
        self.assertIn("task=unrecorded", result.stdout)

    def test_help_without_model_dependencies_or_lease(self):
        for name in ("run_trial.py", "gpu_lease.py"):
            with self.subTest(name=name):
                result = self.invoke(name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)
        for args in ((), ("--",)):
            with self.subTest(args=args):
                result = self.invoke("gpu_lease.py", *args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("supply a command", result.stderr)
        self.assertFalse((self.cwd / "weights").exists())
