"""Doctor access policy, using fake host commands and HTTP transports."""

import io
import json
import os
import tempfile
import tomllib
import unittest
import urllib.request
import urllib.response
from contextlib import redirect_stdout
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch

from harness_lab.operator import doctor


class DoctorTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder)
        self.enterContext(patch.object(doctor, "LAB_ROOT", self.root))
        self.enterContext(patch.dict(os.environ, clear=True))
        self.command = self.enterContext(patch.object(doctor, "command"))
        self.command.side_effect = lambda argv: dict(
            argv=argv, returncode=0, stdout="disk"
        )
        self.pypi = self.enterContext(patch("urllib.request.urlopen"))
        self.http = self.enterContext(
            patch.object(urllib.request.HTTPHandler, "http_open")
        )
        self.enterContext(
            patch("socket.create_connection", side_effect=AssertionError("live HTTP"))
        )

    def invoke(self, *args):
        report = self.root / "doctor.json"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = doctor.main(["--report", str(report), *args])
        result = json.loads(report.read_bytes())
        report.unlink()
        return code, stdout.getvalue(), result

    def test_default_skips_pypi_and_keeps_profile_specific_commands(self):
        for profile in (None, "cpu", "dedicated"):
            with self.subTest(profile=profile):
                if profile is not None:
                    os.environ["LOCAL_HARNESS_HOST_PROFILE"] = profile
                code, stdout, result = self.invoke("--require-access", "--probe-write")
                self.assertEqual(code, 0)
                self.assertIn("SKIP package_network", stdout)
                self.assertNotIn("OK package_network", stdout)
                self.assertEqual(result["host_profile"], profile)
                self.assertEqual(
                    result["observations"]["package_network"],
                    {"status": "not_requested"},
                )
                expected = {"nix_daemon", "storage_mount", "bulk_write"}
                if profile == "dedicated":
                    expected.update({"gpu", "user_services"})
                self.assertEqual(result["checks"], dict.fromkeys(expected, True))
                self.assertEqual(
                    result["observations"]["nix_daemon"]["argv"],
                    ["nix", "store", "info", "--store", "auto", "--json"],
                )
        self.pypi.assert_not_called()
        self.http.assert_not_called()

    def test_local_failure_still_gates_access_when_network_probe_skipped(self):
        self.command.side_effect = lambda argv: dict(
            argv=argv, returncode=int(argv[0] == "nix"), stdout="disk"
        )
        code, stdout, result = self.invoke("--require-access")
        self.assertEqual(code, 1)
        self.assertFalse(result["passed"])
        self.assertIn("FAIL nix_daemon", stdout)
        self.assertIn("SKIP package_network", stdout)
        self.pypi.assert_not_called()

    def test_ancestor_mount_cannot_pass_for_a_missing_store_or_file(self):
        root = self.root / "wrong"
        with patch.object(doctor, "LAB_ROOT", root):
            for kind in ("missing", "file"):
                with self.subTest(kind=kind):
                    if kind == "file":
                        root.touch()
                    code, stdout, report = self.invoke("--require-access")
                    self.assertEqual(code, 1)
                    self.assertIn(str(root), stdout)
                    self.assertIn("FAIL storage_mount", stdout)
                    self.assertFalse(report["storage"]["is_directory"])
                    self.assertFalse(report["passed"])
                    self.assertEqual(report["storage"]["mount"]["returncode"], 0)
                    if kind == "missing":
                        self.assertFalse(root.exists())

    def test_explicit_pypi_check_uses_the_project_pin(self):
        os.environ["LOCAL_HARNESS_HOST_PROFILE"] = "cpu"
        project = tomllib.loads((doctor.PROJECT / "pyproject.toml").read_text())["project"]
        self.assertIn("mini-swe-agent==" + doctor.PACKAGE_VERSION, project["dependencies"])
        self.pypi.return_value = io.BytesIO(
            json.dumps({"info": {"version": doctor.PACKAGE_VERSION}}).encode()
        )
        code, stdout, result = self.invoke(
            "--probe-package-network", "--require-access"
        )
        self.pypi.assert_called_once_with(
            f"https://pypi.org/pypi/mini-swe-agent/{doctor.PACKAGE_VERSION}/json",
            timeout=10,
        )
        self.http.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("OK package_network", stdout)
        self.assertTrue(result["checks"]["package_network"])
        self.assertEqual(result["observations"]["package_network"]["status"], "passed")

    def test_requested_failure_is_distinct_from_skip_and_exit_is_opt_in(self):
        for response in (
            OSError("offline"),
            IncompleteRead(b""),
            b'{"info": null}',
            b'{"info":{"version":"wrong"}}',
        ):
            for args in ((), ("--require-access",)):
                with self.subTest(response=response, args=args):
                    self.pypi.side_effect = [
                        io.BytesIO(response) if isinstance(response, bytes) else response
                    ]
                    code, stdout, result = self.invoke("--probe-package-network", *args)
                    self.assertEqual(code, int(bool(args)))
                    self.assertIn("FAIL package_network", stdout)
                    self.assertNotIn("SKIP package_network", stdout)
                    self.assertFalse(result["passed"])
                    self.assertFalse(result["checks"]["package_network"])
                    observation = result["observations"]["package_network"]
                    self.assertEqual(observation["status"], "failed")
                    self.assertIn("error", observation)

    def test_skaia_contacts_loopback_directly_and_rejects_redirects(self):
        os.environ.update(
            LOCAL_HARNESS_HOST_PROFILE="skaia", http_proxy="http://proxy.invalid:8080"
        )

        def response(code, headers):
            reply = urllib.response.addinfourl(
                io.BytesIO(b'{"models":[]}'), headers, doctor.OLLAMA_URL, code
            )
            reply.msg = "stub"
            return reply

        redirect = response(302, {"location": "http://elsewhere.invalid/"})
        self.http.side_effect = [
            response(200, {}),
            redirect,
            response(200, {}),
        ]
        result = doctor.doctor()
        self.pypi.assert_not_called()
        self.assertEqual(result["observations"]["ollama"]["data"], {"models": []})
        self.assertTrue(result["checks"]["services"])
        result = doctor.doctor()
        self.assertIn("error", result["observations"]["ollama"])
        self.assertTrue(redirect.closed)
        self.assertNotIn("ollama", result["checks"])
        self.assertTrue(result["passed"])
        self.pypi.assert_not_called()
        self.pypi.side_effect = OSError("offline")
        result = doctor.doctor(probe_package_network=True)
        self.assertFalse(result["checks"]["package_network"])
        self.assertEqual(result["observations"]["ollama"]["data"], {"models": []})
        self.assertEqual(self.http.call_count, 3)
        for call in self.http.call_args_list:
            request = call.args[0]
            self.assertEqual(request.host, "127.0.0.1:11434")
            self.assertEqual(request.selector, "/api/ps")


class EvidencePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index = self.root / "delegation/jobs"
        self.index.mkdir(parents=True)
        self.record = self.index / ("a" * 32)
        self.record.mkdir()
        self.marker = self.record / "request.json"
        self.marker.write_text("PRIVATE-SYNTHETIC-MARKER")
        for path in (self.root, self.index.parent, self.index, self.record):
            path.chmod(0o755)
        self.marker.chmod(0o644)

    def inventory(self):
        return doctor.privacy.inspect_path(self.root, "delegation/jobs", deep=True)

    def test_bounded_default_and_protected_ancestor(self):
        with patch("os.scandir", side_effect=AssertionError("unexpected traversal")):
            summary = doctor.privacy.audit(self.root, deep=False, extra=[self.record])
        self.assertEqual(summary["indexes"]["delegation/jobs"]["status"], "inspect")
        self.assertEqual(summary["indexes"]["runs"]["status"], "missing")
        self.assertEqual(summary["extra"][str(self.record)]["status"], "inspect")
        self.root.chmod(0o700)
        self.assertEqual(self.inventory()["counts"], {"protected_by_parent": 1})
        self.record.chmod(0o700)
        self.assertEqual(self.inventory()["counts"], {"private": 1})

    def test_open_parent_marker_and_private_sibling(self):
        other = self.index / ("b" * 32)
        other.mkdir(mode=0o700)
        with patch.object(Path, "read_bytes", side_effect=AssertionError):
            report = self.inventory()
        self.assertEqual(report["counts"], {"private": 1, "possibly_readable": 1})
        self.assertNotIn("PRIVATE-SYNTHETIC-MARKER", json.dumps(report))
        self.assertEqual(self.marker.stat().st_mode & 0o777, 0o644)
        self.marker.chmod(0o600)
        self.assertEqual(self.inventory()["counts"]["inspect"], 1)
        self.marker.unlink()
        self.marker.symlink_to("/etc/passwd")
        self.assertEqual(self.inventory()["counts"]["unknown"], 1)
        with patch.object(doctor.privacy, "LIMIT", 1):
            self.assertEqual(self.inventory()["counts"]["truncated"], 1)

    def test_alias_and_mount_boundaries(self):
        alias = self.root / "runs"
        alias.symlink_to(self.index)
        self.assertEqual(doctor.privacy.inspect_path(self.root, "runs", deep=True),
                         {"status": "unknown"})
        with patch.object(doctor.privacy, "mount_id", side_effect=["host", "other"]):
            self.assertEqual(self.inventory(), {"status": "unknown"})
        extra = self.index / ("c" * 32)
        extra.symlink_to(self.record)
        self.assertEqual(self.inventory()["counts"]["unknown"], 1)

    def test_inventory_continues_after_privacy_upgrade(self):
        keys = self.index.parent / "keys"
        keys.mkdir()
        keys.chmod(0o755)
        key = keys / ("a" * 64 + ".json")
        key.touch(mode=0o600)
        with patch.object(doctor, "LAB_ROOT", self.root), patch.object(
            doctor, "command", return_value={"returncode": 0, "stdout": "disk"}
        ), patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="cpu"):
            report = self.root / "report"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = doctor.main(["--require-access", "--evidence-inventory",
                                    "--evidence-dir", str(self.record), "--report", str(report)])
            self.assertEqual(code, 0)
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            self.assertIn("possibly_readable=1", stdout.getvalue())
            data = json.loads(report.read_bytes())["storage"]["privacy"]
            self.assertEqual(data["indexes"]["delegation/keys"]["counts"], {"private": 1})
            self.assertNotIn("PRIVATE-SYNTHETIC-MARKER", stdout.getvalue())
