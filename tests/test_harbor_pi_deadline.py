"""Exercise pi bridge admission without a live CLI, GPU or container."""

import io
import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch

pi = import_module("examples.harbor-terminus.pi_runner")


class BridgeDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.bridge = pi.Bridge.__new__(pi.Bridge)
        self.bridge.deadline = 100
        self.bridge.error = None

    def post(self, path, data):
        body = json.dumps(data).encode()
        handler = Mock(
            server=self.bridge,
            path=path,
            headers={"Content-Length": str(len(body))},
            rfile=io.BytesIO(body),
            wfile=io.BytesIO(),
        )
        pi.Handler.do_POST(handler)
        return handler

    def test_tool_budget_after_queueing(self):
        for admitted_at, allowed in [(50, 10), (99.75, 0.25), (100, None)]:
            with self.subTest(admitted_at=admitted_at):
                self.bridge.error = None
                self.bridge.tool_seconds = 60
                self.bridge.tool = Mock(return_value={})
                self.bridge.tool_lock = Mock()
                with patch.object(pi.time, "monotonic", side_effect=[40, admitted_at]):
                    handler = self.post("/tool", {"command": "pwd", "timeout": 10})
                self.bridge.tool_lock.acquire.assert_called_once_with(timeout=60)
                self.bridge.tool_lock.release.assert_called_once_with()
                if allowed is None:
                    self.bridge.tool.assert_not_called()
                    handler.send_error.assert_called_once_with(502, "TimeoutError")
                else:
                    self.bridge.tool.assert_called_once_with("pwd", allowed)
                    handler.send_response.assert_called_once_with(200)

    def test_tool_lock_times_out(self):
        self.bridge.tool_seconds = 60
        self.bridge.tool = Mock()
        self.bridge.tool_lock = Mock()
        self.bridge.tool_lock.acquire.return_value = False
        with patch.object(pi.time, "monotonic", return_value=99.75):
            handler = self.post("/tool", {"command": "pwd"})
        self.bridge.tool_lock.acquire.assert_called_once_with(timeout=0.25)
        self.bridge.tool_lock.release.assert_not_called()
        self.bridge.tool.assert_not_called()
        handler.send_error.assert_called_once_with(502, "TimeoutError")

    def test_model_transport_uses_remaining_budget(self):
        self.bridge.calls = 1
        self.bridge.port = 1234
        self.bridge.model = "test"
        self.bridge.sampling = {}
        self.bridge.warm = False
        self.bridge.max_tokens = 8192
        self.bridge.max_requests = 128
        with tempfile.TemporaryDirectory() as tmp:
            self.bridge.output = Path(tmp)
            for now in (99.75, 100):
                with (
                    self.subTest(now=now),
                    patch.object(pi.time, "monotonic", return_value=now),
                    patch.object(pi.http.client, "HTTPConnection") as connection,
                ):
                    response = connection.return_value.getresponse.return_value
                    response.status = 200
                    response.read1.return_value = b""
                    handler = self.post("/v1/chat/completions", {"model": "test"})
                    if now < self.bridge.deadline:
                        connection.assert_called_once_with(
                            "127.0.0.1", 1234, timeout=0.25
                        )
                        handler.send_response.assert_called_once_with(200)
                    else:
                        connection.assert_not_called()
                        handler.send_error.assert_called_once_with(502, "TimeoutError")
