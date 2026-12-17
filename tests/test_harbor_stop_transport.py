"""Installed Worker integration against a loopback stub. No containers or GPU."""

import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import import_module
from pathlib import Path
from unittest.mock import patch


class HarborStopTransportTests(unittest.TestCase):
    def test_stop_during_headers_stream_or_partial_body(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
            control = import_module("maintainer")

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(
                    self.rfile.read(int(self.headers["Content-Length"]))
                )
                if payload["stream"]:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write(
                        b'data: {"choices":[{"index":0,"delta":{"reasoning_content":"partial"}}]}\n\n'
                    )
                    self.wfile.flush()
                elif self.server.partial:
                    self.send_response(200)
                    self.send_header("Content-Length", "1000")
                    self.end_headers()
                    self.wfile.write(b'{"choices":')
                    self.wfile.flush()
                attempt = control.inspect_attempt(self.server.trial)["attempt"]
                control.inspect_attempt(
                    self.server.trial, attempt=attempt, by="test", reason="stall"
                )
                self.connection.settimeout(5)
                if not self.connection.recv(1):
                    self.server.closed.set()

        for stream, partial in [(True, False), (False, False), (False, True)]:
            with (
                self.subTest(stream=stream, partial=partial),
                tempfile.TemporaryDirectory() as tmp,
                ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
            ):
                trial = server.trial = Path(tmp) / "trial"
                server.closed = threading.Event()
                server.partial = partial
                root = trial / "agent/worker"
                root.parent.mkdir(parents=True)
                args = [
                    "worker_loop.py",
                    "model",
                    "largest-eigenval",
                    f"http://127.0.0.1:{server.server_port}",
                    "",
                    str(root),
                    "12",
                    "inkling-iq4nl-b13171-32k-dspark-n7",
                    "24026",
                    *([] if stream else ["--no-worker-reasoning-loop"]),
                ]
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    with (
                        patch.object(sys, "argv", args),
                        patch.object(sys, "stdin", io.StringIO("transport test")),
                        patch.object(
                            worker.LocalModel, "count_tokens", return_value=100
                        ),
                        patch.dict(
                            "os.environ", {"HARNESS_LAB_CANCELLATION_OWNER": ""}
                        ),
                    ):
                        worker.main()
                    self.assertTrue(server.closed.wait(2))
                finally:
                    server.shutdown()
                outcome = json.loads((root / "outcome.json").read_bytes())
                self.assertEqual(outcome["exit_status"], "MaintainerStopped")
                self.assertIsNone(outcome["output_tokens"])
                stop = outcome["maintainer_stop"]
                self.assertEqual(stop["unfinished_request"], "request-001")
                self.assertEqual(stop["accounting"]["basis"], "full_reservation")
                self.assertGreater(outcome["interrupted_token_reserve"], 0)
                self.assertEqual(
                    outcome["interrupted_token_reserve"], stop["request_completion_cap"]
                )
                if partial:
                    self.assertEqual(
                        (root / "request-001.partial.bin").read_bytes(), b'{"choices":'
                    )
                    self.assertFalse((root / "request-001.response.bin").exists())
                self.assertEqual(outcome["tool_calls"], 0)
                self.assertTrue((root / "trajectory.json").is_file())
                self.assertFalse((root / "final-handoff.json").exists())

    def test_stop_between_actions_keeps_completed_usage_and_skips_next_tool(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
            control = import_module("maintainer")

        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp) / "trial"
            root = trial / "agent/worker"
            root.mkdir(parents=True)
            env = worker.ContainerEnvironment(
                "",
                root,
                {
                    "tool_timeout_seconds": 5,
                    "tool_call_limit": 10,
                    "max_command_bytes": 1000,
                },
            )
            model = worker.HarborModel("http://127.0.0.1:1", "stub", {}, {}, root)
            model.calls = 1
            model.completion_tokens = 15
            (root / "request-001.request.json").write_text('{"max_tokens": 100}')
            (root / "request-001.response.bin").write_bytes(
                b'{"usage":{"completion_tokens":15}}'
            )
            with control.active_attempt(root) as owner:
                env.control = owner
                control.inspect_attempt(
                    trial, attempt=owner.info["attempt"], by="test", reason="enough"
                )
                with patch.object(worker.IsolatedEnvironment, "execute") as execute:
                    with self.assertRaises(worker.MaintainerStop) as stopped:
                        env.execute({"tool": "bash", "command": "true"})
                    execute.assert_not_called()
                outcome = worker.stopped_outcome(model, stopped.exception)
                self.assertNotIn("unfinished_request", outcome["maintainer_stop"])
                self.assertEqual(model.token_usage()["output_tokens"], 15)
                self.assertEqual(model.interrupted_token_reserve, 0)
                self.assertEqual(env.calls, 0)
