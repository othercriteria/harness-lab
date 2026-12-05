"""Live acceptance for the outer launchers on a cgroup-v2 systemd workstation.

Run explicitly with LAB_TEST_HOST_GUARD=1. The largest test allocation is 64 MiB.
"""

import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import guarded_host

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-S", str(ROOT / "scripts/lab.py")]


class GuardValidationTests(unittest.TestCase):
    def test_refuse_payload_if_kernel_did_not_apply_group_oom(self):
        with tempfile.TemporaryDirectory() as temp:
            group = Path(temp, "probe.service")
            group.mkdir()
            for name, value in (
                ("memory.max", str(48 * 1024**2)),
                ("memory.swap.max", "0"),
                ("memory.oom.group", "0"),
            ):
                (group / name).write_text(value)
            with (
                patch.object(guarded_host, "cgroup_path", return_value=group),
                patch.object(guarded_host.os, "execv") as run,
            ):
                with self.assertRaisesRegex(RuntimeError, "Kernel resource limits"):
                    guarded_host.enter(group.name, 48, "/bin/bash", ["-s"])
                run.assert_not_called()


@unittest.skipUnless(
    os.environ.get("LAB_TEST_HOST_GUARD") == "1",
    "requires an explicitly enabled host user manager with memory delegation",
)
class GuardedHostTests(unittest.TestCase):
    def assert_unit_gone(self, stderr):
        unit = re.search(r"Using ([\w.-]+) ", stderr)[1]
        properties = subprocess.check_output(
            ["systemctl", "--user", "show", unit, "--property=ActiveState", "--value"],
            text=True,
            timeout=5,
        ).strip()
        self.assertEqual(properties, "inactive")
        hierarchy = Path("/proc/self/cgroup").read_text().split("0::/", 1)[1].strip()
        parent = Path("/sys/fs/cgroup") / hierarchy
        while parent.name != "app.slice" and parent != parent.parent:
            parent = parent.parent
        if parent.name == "app.slice":
            self.assertFalse((parent / unit).exists())

    def diagnose(self, script, *opts):
        return subprocess.run(
            [*CLI, "diagnose", *opts],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
        )

    def test_script_status_cwd_and_literal_input(self):
        p = self.diagnose("printf '%s\\n' \"$PWD\" '$HOME'\nexit 7\n")
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout.splitlines(), [str(ROOT), "$HOME"])
        self.assert_unit_gone(p.stderr)

    def test_oom_stops_parent_before_next_command(self):
        with tempfile.TemporaryDirectory() as d:
            later = Path(d, "second-command")
            ready = Path(d, "started")
            script = (
                f"touch {shlex.quote(str(ready))}\n"
                "python3 -c 'x = bytearray(64 * 1024 * 1024)'\n"
                f"touch {shlex.quote(str(later))}\n"
            )
            p = self.diagnose(script, "--memory-mib", "48")
            self.assertTrue(ready.exists(), p.stderr)
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(later.exists())
            self.assert_unit_gone(p.stderr)

    def test_timeout_and_external_stop_clear_pipe_and_parent(self):
        for stop in ("timeout", "cancel"):
            with self.subTest(stop=stop), tempfile.TemporaryDirectory() as d:
                ready = Path(d, "started")
                later = Path(d, "second-command")
                script = (
                    f"touch {shlex.quote(str(ready))}\n"
                    "sleep 10 | cat\n"
                    f"touch {shlex.quote(str(later))}\n"
                )
                p = subprocess.Popen(
                    [*CLI, "diagnose", "--seconds", "2" if stop == "timeout" else "30"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                try:
                    p.stdin.write(script)
                    p.stdin.close()
                    p.stdin = None
                    until = time.monotonic() + 5
                    while (
                        not ready.exists()
                        and p.poll() is None
                        and time.monotonic() < until
                    ):
                        time.sleep(0.02)
                    if stop == "cancel":
                        p.terminate()
                    _, err = p.communicate(timeout=10)
                    self.assertTrue(ready.exists(), err)
                    self.assertNotEqual(p.returncode, 0)
                    self.assert_unit_gone(err)
                    self.assertFalse(later.exists())
                finally:
                    if p.poll() is None:
                        p.kill()
                        p.communicate(timeout=5)
