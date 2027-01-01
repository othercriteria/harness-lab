"""Live Observatory access controls, including unauthorized bootstrap and refresh."""

import base64
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from harness_lab.observatory import access, server
from tests.test_observe_example import request


class ReaderAccess(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_RUNTIME_DIR=str(self.root)))

    def serve(self, arguments, check):
        output = io.StringIO()
        with (
            patch.object(server, "Viewer") as bind,
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            viewer = bind.return_value
            viewer.server_port = 8765

            def inspect():
                path = self.root / "harness-lab-observe-8765.password"
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                password = path.read_bytes().strip()
                encoded = base64.b64encode(b"lab:" + password).decode()
                header = "Authorization: Basic " + encoded
                check(viewer, header)
                self.assertNotIn(password.decode(), output.getvalue())
                self.assertNotIn(encoded, output.getvalue())
                self.assertNotIn("PRIVATE-MARKER", output.getvalue())

            viewer.serve_forever.side_effect = inspect
            server.main(arguments)
            viewer.serve_forever.assert_called_once()
            self.assertFalse((self.root / "harness-lab-observe-8765.password").exists())

    def test_every_live_source_requires_auth_before_lookup(self):
        panel = self.root / "panel"
        (panel / "trials").mkdir(parents=True)
        registry = self.root / "registry.json"
        registry.write_text(json.dumps([str(panel)]))
        previous = []

        def check(viewer, header):
            self.assertFalse(viewer.public_example)
            if viewer.harbor_registry:
                self.enterContext(
                    patch.object(
                        viewer.harbor_registry, "current", side_effect=AssertionError
                    )
                )
            for path in (
                "/",
                "/app.js",
                "/style.css",
                "/api/runs",
                "/api/run",
                "/api/trace",
                "/api/snapshot",
                "/api/artifact",
                "/api/interrupted-reasoning",
                "/unknown",
            ):
                for headers in (
                    [],
                    ["Authorization: Basic invalid"],
                    [header, header],
                    previous,
                ):
                    response, body = request(
                        viewer, path + "?run=PRIVATE-MARKER", headers
                    )
                    self.assertIn(b"401 Unauthorized", response)
                    self.assertIn(b"WWW-Authenticate: Basic", response)
                    self.assertIn(b"Cache-Control: no-store", response)
                    self.assertEqual(body, b"Observatory sign-in required")
            for bad in (
                "Host: localhost:8765",
                "Origin: http://localhost:1234",
                "Sec-Fetch-Site: cross-site",
                "Sec-Fetch-Site: same-site",
            ):
                response, _ = request(viewer, "/", [header, bad])
                self.assertIn(b"403 Forbidden", response)
            response, _ = request(
                viewer, "/?run=PRIVATE-MARKER", [header, "Sec-Fetch-Site: none"]
            )
            self.assertIn(b"200 OK", response)
            self.assertIn(b"Referrer-Policy: no-referrer", response)
            previous[:] = [header]

        for args in (
            [],
            ["--harbor", str(panel)],
            ["--harbor-registry", str(registry)],
        ):
            with self.subTest(args=args):
                self.serve(args, check)

    def test_private_marker_and_simultaneous_public_example(self):
        copy = self.root / "copy"
        shutil.copytree(server.EXAMPLE_ROOT.parent, copy)
        private = server.Evidence(copy / "campaigns")
        (run,) = private.root.iterdir()
        (trial,) = (run / "experiment").glob("trial-*")
        marker = b"PRIVATE-MARKER"
        (trial / "changes.diff").write_bytes(b"+" + marker)
        key = urlencode(dict(run=run.name, trial=trial.name))
        trace = "/api/trace?" + key
        raw = "/api/artifact?" + key + "&name=changes.diff"

        def check(viewer, header):
            viewer.evidence = private
            # Opening the demo must never repoint the live listener, or vice versa.
            with patch.object(server, "Viewer") as bind:
                demo = bind.return_value
                demo.server_port = 9123
                server.main(["--example"])
                self.assertTrue(demo.public_example)
                for path in (trace, raw):
                    head, body = request(demo, path)
                    self.assertIn(b"200 OK", head)
                    self.assertNotIn(marker, body)
            for path in (trace, raw, trace):
                head, body = request(
                    viewer, path, [header, "Sec-Fetch-Site: same-origin"]
                )
                self.assertIn(b"200 OK", head)
                self.assertIn(marker, body)
                self.assertNotIn(marker, request(viewer, path)[1])
            head, _ = request(viewer, "/api/run?run=PRIVATE-MARKER", [header])
            self.assertIn(b"400 Bad Request", head)

        self.serve([], check)

    def test_untrusted_runtime_uses_a_fresh_owner_only_file(self):
        self.root.chmod(0o755)
        with access.password_file(8765) as (path, _):
            self.assertNotEqual(path.parent, self.root)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(path.exists())

    def test_failure_to_publish_credentials_never_serves(self):
        with (
            patch.object(server, "Viewer") as bind,
            patch.object(access, "password_file", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            server.main([])
        bind.return_value.serve_forever.assert_not_called()
        bind.return_value.server_close.assert_called_once()

    def test_public_demo_rejects_redirected_catalog(self):
        alias = self.root / "campaigns"
        alias.symlink_to(server.EXAMPLE_ROOT)
        with (
            patch.object(server, "EXAMPLE_ROOT", alias),
            patch.object(server, "Viewer") as bind,
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            server.main(["--example"])
        bind.assert_not_called()
