"""Exercise command supervision with trusted fixture processes in a fresh session."""

import os
import signal
import sys
import unittest

from harness_lab.runtime.sandbox_worker import OUTPUT_BYTES, run_command


def cleanup_session(process):
    # The production callbacks require a private namespace or container. These
    # fixtures stay in the process group created by run_command.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()
    return {"verified": True}


class CommandLifetimeTests(unittest.TestCase):
    def run_fixture(self, code, timeout=2):
        return run_command(
            [sys.executable, "-ISc", code], timeout, cleanup=cleanup_session
        )

    def test_waited_descendant_cpu_survives_early_exit(self):
        result = self.run_fixture(
            "import os, time\n"
            "if os.fork() == 0:\n"
            "    while time.process_time() < .06: pass\n"
            "    os._exit(0)\n"
            "os.wait()\n"
            "time.sleep(.03)\n"
            "os._exit(124)"
        )
        self.assertGreaterEqual(result["reaped_cpu_seconds"], 0.055)
        self.assertEqual(result["returncode"], 124)
        self.assertIsNone(result["stopped_by"])

    def test_forced_stop_counts_cpu_at_cleanup(self):
        result = self.run_fixture("while True: pass", timeout=0.3)
        self.assertEqual(result["stopped_by"], "tool_wall_limit")
        self.assertGreater(result["reaped_cpu_seconds"], 0)

    def test_foreground_survives_closing_both_pipes(self):
        result = self.run_fixture(
            "import os, time; os.close(1); os.close(2); time.sleep(.05); os._exit(7)"
        )
        self.assertEqual(result["returncode"], 7)
        self.assertIsNone(result["stopped_by"])

    def test_closed_pipes_still_enforce_deadline(self):
        result = self.run_fixture(
            "import os, time; os.close(1); os.close(2); time.sleep(5)", timeout=0.2
        )
        self.assertEqual(result["stopped_by"], "tool_wall_limit")
        self.assertEqual(result["returncode"], -signal.SIGKILL)

    def test_owner_can_cancel_after_both_output_pipes_close(self):
        polls = []

        def monitor(streams):
            polls.append(bool(streams["stdout"]))
            if len(polls) >= 4:
                return "cancelled"

        result = run_command(
            [
                sys.executable,
                "-ISc",
                "import os,time; os.write(1,b'first'); os.close(1); os.close(2); time.sleep(5)",
            ],
            2,
            cleanup=cleanup_session,
            monitor=monitor,
        )
        self.assertEqual(result["stopped_by"], "cancelled")
        self.assertEqual(result["stdout"], "first")
        self.assertTrue(polls[-1])
        self.assertTrue(result["quiescence"]["verified"])

    def test_inherited_pipes_do_not_turn_shell_exit_into_timeout(self):
        result = self.run_fixture(
            "import os, time\n"
            "if os.fork() == 0:\n"
            "    time.sleep(5)\n"
            "    os._exit(0)\n"
            "os.write(1, b'ready')\n"
            "os.write(2, b'warning')\n"
            "os._exit(3)"
        )
        self.assertEqual(result["returncode"], 3)
        self.assertIsNone(result["stopped_by"])
        self.assertEqual((result["stdout"], result["stderr"]), ("ready", "warning"))

    def test_buffered_output_stays_bounded_across_both_pipes(self):
        for extra in (0, 1):
            with self.subTest(extra=extra):
                result = self.run_fixture(
                    "import os\n"
                    f"os.write(1, b'x' * {OUTPUT_BYTES - 10})\n"
                    f"os.write(2, b'y' * {10 + extra})"
                )
                self.assertEqual(
                    len(result["stdout"]) + len(result["stderr"]), OUTPUT_BYTES
                )
                self.assertEqual(
                    result["stopped_by"], "tool_output_limit" if extra else None
                )
