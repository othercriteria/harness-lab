"""Private, synthetic viewer credentials. No sockets or real services."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness_lab.observatory.access import password_file, password_name
from harness_lab.operator import viewer


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.root)))

    def _run(self, argv, tty=False):
        """Run viewer.main capturing stdout/stderr; return (out, err, code)."""
        out = FakeTTY() if tty else io.StringIO()
        err = io.StringIO()
        with (
            mock.patch.object(viewer.sys, "stdout", out),
            mock.patch.object(viewer.sys, "stderr", err),
        ):
            try:
                viewer.main(argv)
            except SystemExit as exc:
                return out, err, exc.code
        return out, err, None

    def _status(self, argv=("status",)):
        out, _err, code = self._run(list(argv))
        assert code is None
        return out.getvalue()

    def test_password_file_rotation(self):
        passwords = []
        for _ in range(2):
            with password_file(viewer.HARBOR) as (path, _expected):
                passwords.append(path.read_text().strip())
                self.assertEqual(viewer.lookup(viewer.HARBOR), passwords[-1])
            self.assertFalse(path.exists())
        self.assertNotEqual(passwords[0], passwords[1])

    def test_status_both_ports_no_disclosure(self):
        with (
            password_file(viewer.WORKER) as (w_path, _),
            password_file(viewer.HARBOR) as (h_path, _),
        ):
            secrets = {w_path.read_text().strip(), h_path.read_text().strip()}
            output = self._status()
        self.assertIn(f"http://127.0.0.1:{viewer.WORKER}", output)
        self.assertIn(f"http://127.0.0.1:{viewer.HARBOR}", output)
        self.assertEqual(output.count("viewer holds a password file"), 2)
        for secret in secrets:
            self.assertNotIn(secret, output)

    def test_status_missing_ports_report_error_without_crashing(self):
        output = self._status()
        self.assertIn("No published password", output)
        self.assertEqual(output.count("http://127.0.0.1:"), 2)
        output = self._status(("status", "--port", "9999"))
        self.assertEqual(len(output.strip().splitlines()), 1)
        self.assertIn("9999", output)

    def test_tty_reveal_worker_default_and_harbor(self):
        with (
            password_file(viewer.WORKER) as (w_path, _),
            password_file(viewer.HARBOR) as (h_path, _),
        ):
            expected_w, expected_h = (
                w_path.read_text().strip(),
                h_path.read_text().strip(),
            )
            out, _, code = self._run(["password"], tty=True)
            self.assertIsNone(code)
            self.assertEqual(out.getvalue(), expected_w + "\n")
            out, _, code = self._run(["harbor-password"], tty=True)
            self.assertIsNone(code)
            self.assertEqual(out.getvalue(), expected_h + "\n")

    def test_tty_reveal_explicit_port(self):
        with password_file(9999) as (path, _):
            out, _, code = self._run(["password", "--port", "9999"], tty=True)
            self.assertIsNone(code)
            self.assertEqual(out.getvalue(), path.read_text().strip() + "\n")

    def test_non_tty_refusal(self):
        with password_file(viewer.WORKER) as (path, _):
            secret = path.read_text().strip()
            out, err, code = self._run(["password"])
            self.assertEqual(code, 1)
            self.assertNotIn(secret, out.getvalue())
            self.assertIn("private terminal", err.getvalue())
            # harbor-password likewise refuses, even for its default port.
            out, _, code = self._run(["harbor-password"])
            self.assertEqual(code, 1)

    def test_tty_reveal_missing_exits_1(self):
        out, _, code = self._run(["password"], tty=True)
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")

    def test_lookup_stale_unlocked(self):
        path = self.root / password_name(viewer.WORKER)
        path.write_bytes(b"A" * 32 + b"\n")
        path.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "Unlocked"):
            viewer.lookup(viewer.WORKER)

    def test_unsafe_files(self):
        port = viewer.WORKER
        with password_file(port) as (path, _):
            alias = self.root / password_name(viewer.HARBOR)
            alias.symlink_to(path)
            with self.assertRaises(ValueError):
                viewer.lookup(viewer.HARBOR)
            alias.unlink()
            os.link(path, alias)
            with self.assertRaises(ValueError):
                viewer.lookup(port)
            alias.unlink()
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                viewer.lookup(port)
            path.chmod(0o600)
            path.write_bytes(b"A" * 32 + b"\x1b\n")
            with self.assertRaises(ValueError):
                viewer.lookup(port)
            path.write_bytes(b"B" * 32 + b"\n")
            self.root.chmod(0o755)
            with self.assertRaises(ValueError):
                viewer.lookup(port)
