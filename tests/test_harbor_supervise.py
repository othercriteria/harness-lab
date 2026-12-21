"""Exercise the detached panel launcher without starting systemd or a GPU job."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness_lab.runtime import background, ollama

LAUNCH = Path(__file__).resolve().parents[1] / "examples/harbor-terminus/supervise"


class SupervisionTests(unittest.TestCase):
    def test_whole_transaction_is_the_service_entry_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = Path(tmp, "systemd-run")
            runner.write_text("#!/usr/bin/env bash\nprintf '%s\\0' \"$@\"\n")
            runner.chmod(0o700)
            env = {"PATH": tmp + os.pathsep + os.environ["PATH"], "MY_KEY": "private"}
            command = ["wrapper", "two words", "$HOME", "--", "job"]
            output = subprocess.check_output(
                [LAUNCH, "series-1", "--", *command], env=env, stderr=subprocess.PIPE
            )
            args = output.decode().split("\0")[:-1]
            self.assertEqual(args[args.index("--") + 1 :], command)
            self.assertIn("--unit=harness-lab-panel-series-1.service", args)
            self.assertIn("--property=KillMode=mixed", args)
            self.assertIn("--expand-environment=no", args)
            self.assertNotIn("--pipe", args)
            self.assertNotIn("--scope", args)
            self.assertNotIn("--wait", args)
            self.assertNotIn("MY_KEY", str(args))
            self.assertNotIn("private", str(args))

    def test_refuse_inherited_gpu_lease_or_bad_label(self):
        for label, lease in (("ok", "5"), ("../scope", ""), ("", "")):
            with self.subTest(label=label, lease=lease):
                result = subprocess.run(
                    [LAUNCH, label, "--", "/bin/false"],
                    env={"PATH": os.environ["PATH"], "BIG_MODELS_GPU_LOCK_FD": lease},
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 2)


class RestorationTests(unittest.TestCase):
    def test_cleanup_uncertainty_leaves_original_plan_without_restarting(self):
        with tempfile.TemporaryDirectory() as tmp:
            control = Path(tmp, "control")
            control.write_text("fake")
            output = Path(tmp, "receipts")
            stopped = {unit: {"ActiveState": "inactive"} for unit in background.UNITS}
            active = stopped | {
                unit: {"ActiveState": "active"} for unit in background.UNITS[:3]
            }
            with (
                patch.object(background, "CONTROL", str(control)),
                patch.object(background, "state", side_effect=[active, active, stopped]),
                patch.object(ollama, "connections", return_value={"stdout": ""}),
                patch.object(subprocess, "run") as service,
                patch.object(
                    ollama, "run_owned", side_effect=ollama.OwnedCleanupFailed("lost")
                ),
            ):
                result = background.execute(["panel"], output, gpu_lock_fd=5)
            service.assert_called_once_with([str(control), "stop"], check=True, timeout=30)
            plan = json.loads((output / "recovery-plan.json").read_text())
            self.assertEqual(plan["restore_argv"], [str(control), "start"])
            self.assertEqual(json.loads((output / "summary.json").read_text()), result)
            self.assertTrue(result["owned_cleanup_failed"])
            self.assertFalse(result["ok"])
            self.assertFalse(result["restored"])

    def test_lost_idle_inspection_defers_restoration(self):
        save = Mock()
        with (
            patch.object(ollama, "connections", side_effect=OSError("lost")),
            self.assertRaises(ollama.RestorationDeferred),
        ):
            ollama.wait_for_restoration_idle(save, "idle", 30)
        self.assertEqual(save.call_args.args[0], "idle-001")
        self.assertIn("error", save.call_args.args[1]["inspection"])
