"""Standalone campaign and trial inventories for the first scoped graders."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.runtime import campaign, trial
from harness_lab.runtime.sources import copy_package, manifest

ROOT = Path(__file__).resolve().parents[1]
MAINTENANCE = "tabreport-maintenance"
DIFF = "tabreport-diff"


class GraderFreezeTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)

    def assert_graders(self, inputs, *expected):
        package = inputs / "harness_lab"
        inventory = (package / "runtime-files.txt").read_text().splitlines()
        self.assertEqual(
            set(inventory), set(manifest(package)["files"]) - {"runtime-files.txt"}
        )
        self.assertEqual(
            {path for path in inventory if path.startswith("task_graders/")},
            {"task_graders/__init__.py", *("task_graders/" + m for m in expected)},
        )

    def test_campaign_union_and_trial_refreeze(self):
        output = self.root / "campaign"
        args = [
            "lab",
            "--profile",
            "qwen36-instruct",
            "--tasks",
            DIFF,
            MAINTENANCE,
            DIFF,
            "--output",
            str(output),
        ]
        with (
            patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated"),
            patch.object(sys, "argv", args),
            patch.object(campaign, "RUNS_ROOT", self.root),
            patch.object(os, "execv") as launch,
        ):
            campaign.main()
        launch.assert_called_once()
        inputs = output / "inputs"
        self.assert_graders(inputs, "tabreport.py", "tabreport_diff.py")
        self.assertEqual(
            json.loads((output / "inputs.json").read_bytes()), manifest(inputs)
        )

        def snapshot(label, name):
            dest = self.root / label
            dest.mkdir()
            with patch.object(trial, "PROJECT", inputs):
                frozen = trial.freeze(dest, inputs / "tasks" / name, task_name=name)
            self.assertEqual(manifest(frozen / "task"), manifest(ROOT / "tasks" / name))
            return manifest(frozen)["sha256"]

        before = snapshot("diff", DIFF), snapshot("maintenance", MAINTENANCE)
        self.assert_graders(self.root / "diff/inputs", "tabreport_diff.py")
        self.assert_graders(self.root / "maintenance/inputs", "tabreport.py")
        with (inputs / "harness_lab/task_graders/tabreport.py").open("a") as stream:
            stream.write("\n# change the maintenance grader\n")
        self.assertEqual(snapshot("diff2", DIFF), before[0])
        self.assertNotEqual(snapshot("maintenance2", MAINTENANCE), before[1])

    def test_status_board_pair_shares_only_the_required_grader_modules(self):
        copy_package(ROOT, self.root, task_names=["status-board-text", "status-board-visual"])
        self.assert_graders(self.root, "status_board.py", "_observations.py")

    def test_switchyard_pair_shares_only_the_required_grader_modules(self):
        copy_package(ROOT, self.root, task_names=["switchyard-text", "switchyard-visual"])
        self.assert_graders(self.root, "switchyard.py", "_observations.py")

    def test_proofs_share_the_checker_and_isolated_probe_only(self):
        copy_package(ROOT, self.root, task_names=["reservation-proof", "reservation-batch"])
        self.assert_graders(self.root, "reservation.py", "reservation_probe.py")

    def test_loop_proof_also_carries_the_clause_guard(self):
        copy_package(ROOT, self.root, task_names=["reservation-loop"])
        self.assert_graders(
            self.root, "reservation.py", "reservation_loop.py", "reservation_probe.py"
        )

    def test_selected_copy_rejects_an_unavailable_grader(self):
        copy_package(ROOT, self.root, task_names=["release-channel"])
        self.assert_graders(self.root, "release_channel.py")
        dest = self.root / "other"
        dest.mkdir()
        with self.assertRaisesRegex(ValueError, "Missing required graders"):
            copy_package(self.root, dest, task_names=[DIFF])

    def test_mixed_batch_keeps_unqualified_dependencies(self):
        copy_package(ROOT, self.root, task_names=[DIFF, "event-import-guided-v13"])
        # Include filename-loaded probes as well as normal Python imports.
        graders = ROOT / "harness_lab/task_graders"
        self.assert_graders(
            self.root,
            *(p.relative_to(graders).as_posix() for p in graders.rglob("*.py")),
        )
        subprocess.run(
            [
                sys.executable,
                "-EBS",
                "-c",
                "from harness_lab.task_graders import event_import, tabreport_diff; "
                "from pathlib import Path; "
                "Path(event_import.__file__).with_name('event_ownership_probe.py').read_bytes()",
            ],
            cwd=self.root,
            check=True,
            timeout=10,
        )
