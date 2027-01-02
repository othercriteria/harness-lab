"""Exercise the offline bootstrap without Docker or a writable network policy."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

offline = import_module("examples.harbor-terminus.offline_sidecar")


class FreshSidecarTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source"
        self.compose = self.root / "compose.yaml"
        self.compose.write_text("      interval: 1s\n      timeout: 5s\n")
        self.files = {
            "Dockerfile": "FROM example\n",
            "entrypoint.sh": (
                '#!/bin/sh\nset -eu\n: > "$ALLOWLIST"\nlaunch\n'
                'case "$INITIAL_NETWORK_MODE" in\n*) exit 2;;\nesac\ntouch "$READY_FILE"\n'
            ),
            "bin/network-policy": "#!/bin/sh\nset -eu\nensure_file\nwait_reload\n",
            "allowlist.txt": "",
            "gost.yaml": "proxy",
        }
        self.assertEqual(self.files.keys(), offline.PINS.keys())
        for name, body in self.files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        pins = {
            k: hashlib.sha256(v.encode()).hexdigest() for k, v in self.files.items()
        }
        self.enterContext(patch.object(offline, "PINS", pins))
        self.enterContext(
            patch.object(
                offline,
                "COMPOSE",
                hashlib.sha256(self.compose.read_bytes()).hexdigest(),
            )
        )

    def test_unreviewed_sources_and_compose_fail_before_render(self):
        for path in [self.compose, *(self.source / k for k in self.files)]:
            with self.subTest(path=path):
                before = path.read_bytes()
                path.write_bytes(before + b"x")
                with self.assertRaisesRegex(ValueError, "Unreviewed"):
                    offline.render(self.source, self.compose, self.root)
                self.assertFalse((self.root / "sidecar").exists())
                path.write_bytes(before)

    def test_preserve_live_policy_and_gate_ready_on_initial_install(self):
        context, overlay = offline.render(self.source, self.compose, self.root)
        for k in ("bin/network-policy", "gost.yaml", "allowlist.txt"):
            self.assertEqual((context / k).read_text(), self.files[k])
        self.assertEqual(
            (context / "install-initial-policy").read_text(),
            "#!/bin/sh\nset -eu\nsetup_nftables\nnftables_enabled\n",
        )
        self.assertIn("start_interval: 250ms", overlay.read_text())
        self.assertTrue(overlay.read_text().endswith(self.compose.read_text()))
        # Simulate a listening proxy. Neither a policy mismatch nor an installer
        # failure may reach the original ready marker.
        script = (
            (context / "entrypoint.sh")
            .read_text()
            .replace("/opt/egress-sidecar/install-initial-policy", "install_test")
        )
        script = (
            """
launch() { gost_pid=$$; }
awk() { return 0; }
install_test() { return "$status"; }
"""
            + script
        )
        ready = self.root / "ready"
        for mode, hosts, status, expected in [
            ("public", "", 0, 2),
            ("no-network", "example.org", 0, 2),
            ("no-network", "", 23, 23),
            ("no-network", "", 0, 0),
        ]:
            result = subprocess.run(
                ["sh", "-c", script],
                env=dict(
                    PATH=os.environ["PATH"],
                    INITIAL_NETWORK_MODE=mode,
                    INITIAL_ALLOWED_HOSTS=hosts,
                    ALLOWLIST=str(self.root / "hosts"),
                    READY_FILE=str(ready),
                    status=str(status),
                ),
            )
            self.assertEqual(result.returncode, expected)
            self.assertEqual(ready.exists(), expected == 0)
