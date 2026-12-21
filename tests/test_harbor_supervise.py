"""Exercise the detached panel launcher without starting systemd or a GPU job."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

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
