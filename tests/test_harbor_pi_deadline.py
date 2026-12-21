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

    def test_capture_stays_in_outer_record_and_requires_explicit_bash_opt_in(self):
        self.bridge.tool_seconds = 60
        self.bridge.tool_lock = Mock()
        self.bridge.calls = 7
        self.bridge.previews = 0
        result = dict(stdout="full", stderr="err", returncode=3, stopped_by=None)
        trimmed = result | dict(preview="short", capture_path="/tmp/example")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pi.time, "monotonic", return_value=10),
        ):
            self.bridge.output = Path(tmp)
            for enabled, requested in ((False, True), (True, False), (True, True)):
                self.bridge.bash_preview = enabled
                active = enabled and requested
                self.bridge.tool = Mock(return_value=trimmed if active else result)
                response = self.post(
                    "/tool", {"command": "example", "preview": requested}
                )
                reply = json.loads(response.wfile.getvalue())
                self.bridge.tool.assert_called_once_with(
                    "example", 60, **({"preview": True} if active else {})
                )
                self.assertEqual(reply["returncode"], 3)
                if active:
                    self.assertNotIn("stdout", reply)
                    self.assertNotIn("stderr", reply)
                    self.assertEqual(reply["preview"], "short")
                    receipt = self.bridge.output / "bash-preview-001.json"
                    self.assertEqual(
                        json.loads(receipt.read_bytes()),
                        trimmed | {"command": "example", "request": 7},
                    )
                else:
                    self.assertEqual(reply["stdout"], "full")
                    self.assertFalse(list(self.bridge.output.iterdir()))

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

    def test_budget_ceiling_default_and_interrupted_receipts(self):
        self.bridge.tool_lock = Mock()
        self.bridge.tool_seconds = 12
        for requested, expected in ((None, 12), (1200, 12), (0.25, 0.25)):
            with self.subTest(requested=requested):
                self.bridge.tool = Mock(
                    return_value={"stopped_by": "tool_wall_limit", "stdout": "partial"}
                )
                payload = {"command": "sleep 20"}
                if requested is not None:
                    payload["timeout"] = requested
                with patch.object(pi.time, "monotonic", return_value=20):
                    handler = self.post("/tool", payload)
                self.bridge.tool.assert_called_once_with("sleep 20", expected)
                self.assertEqual(
                    json.loads(handler.wfile.getvalue()),
                    {
                        "effective_seconds": expected,
                        "stopped_by": "tool_wall_limit",
                        "stdout": "partial",
                    },
                )
        for invalid in (-1, 0, None, True, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                pi.tool_budget(invalid)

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


class ContinuationTests(unittest.TestCase):
    def test_resume_only_empty_or_thinking_only_length(self):
        base = {"role": "assistant", "stopReason": "length", "content": []}
        self.assertTrue(pi.empty_length_stop(base))
        self.assertTrue(
            pi.empty_length_stop(
                base
                | {"content": [{"type": "thinking"}, {"type": "text", "text": " "}]}
            )
        )
        for changes in (
            {"role": "toolResult"},
            {"stopReason": "stop"},
            {"stopReason": "error"},
            {"content": [{"type": "text", "text": "partial"}]},
            {"content": [{"type": "toolCall"}]},
        ):
            self.assertFalse(pi.empty_length_stop(base | changes))

    def test_resume_uses_original_bridge_and_preserves_prefix_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            path = sessions / "one.jsonl"
            record = {
                "type": "message",
                "message": {"role": "assistant", "stopReason": "length", "content": []},
            }
            path.write_text(json.dumps(record) + "\n")
            settings = root / "settings.json"
            initial = pi.pi_settings(8192)
            settings.write_text(json.dumps(initial))
            bridge = Mock(output=root, calls=5, max_requests=5, images=None)
            bridge.remaining.return_value = 7
            with patch.object(pi, "invoke_pi") as invoke:
                pi.resume_once([], sessions, bridge)
                invoke.assert_not_called()
                self.assertFalse((root / "continuation.json").exists())
                bridge.max_requests = 6

                def append(args, prompt, output, owner):
                    self.assertIs(owner, bridge)
                    self.assertEqual(args[-2:], ["--session", "/sessions/one.jsonl"])
                    self.assertEqual(
                        json.loads(Path(args[0]).read_bytes())["compaction"][
                            "keepRecentTokens"
                        ],
                        4096,
                    )
                    with path.open("a") as f:
                        f.write(json.dumps(record) + "\n")

                invoke.side_effect = append
                pi.resume_once([str(settings)], sessions, bridge)
                invoke.assert_called_once()
                self.assertEqual(json.loads(settings.read_bytes()), initial)
                receipt = json.loads((root / "continuation.json").read_text())
                self.assertEqual(
                    (receipt["prior_calls"], receipt["seconds_remaining"]), (5, 7)
                )

    def test_recent_history_only_changes_pi_retention(self):
        profiles = import_module("examples.harbor-terminus.worker_profile")
        stock = pi.pi_settings(None)
        self.assertNotIn("compaction", stock)
        self.assertEqual(
            pi.pi_settings(8192),
            stock | {"compaction": {"keepRecentTokens": 8192}},
        )
        self.assertEqual(
            profiles.budget_arguments(
                "pi", None, None, pi_keep_recent_tokens=8192, pi_bash_preview=True
            ),
            ["--pi-bash-preview", "--pi-keep-recent-tokens", "8192"],
        )
        for runner, keep in (("pi", 0), ("pi", -1), ("worker", 8192), (None, 8192)):
            with self.subTest(runner=runner, keep=keep):
                with self.assertRaisesRegex(ValueError, "pi-keep-recent-tokens"):
                    profiles.budget_arguments(
                        runner, None, None, pi_keep_recent_tokens=keep
                    )

    def test_only_pi_can_opt_in(self):
        profiles = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(
            profiles.budget_arguments("pi", None, None, pi_continue_on_length=True),
            ["--pi-continue-on-length"],
        )
        with self.assertRaises(ValueError):
            profiles.budget_arguments("worker", None, None, pi_continue_on_length=True)

    def test_skip_compaction_is_an_explicit_pi_only_variant(self):
        profiles = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(profiles.budget_arguments("pi", None, None), [])
        self.assertEqual(
            profiles.budget_arguments("pi", None, None, pi_skip_final_compaction=True),
            ["--pi-skip-final-compaction"],
        )
        with self.assertRaises(ValueError):
            profiles.budget_arguments(
                "worker", None, None, pi_skip_final_compaction=True
            )

    def test_image_hint_requires_a_vision_pi_profile(self):
        profiles = import_module("examples.harbor-terminus.worker_profile")
        vision = next(iter(profiles.VISION_PROFILES))

        def flags(runner, profile):
            return profiles.budget_arguments(
                runner, None, None, pi_image_hint=True, profile=profile
            )

        self.assertEqual(flags("pi", vision), ["--pi-image-hint"])
        for runner, profile in [("worker", vision), ("pi", profiles.QWEN_PROFILE)]:
            with self.assertRaisesRegex(ValueError, "vision profile"):
                flags(runner, profile)


class BashPreviewTests(unittest.TestCase):
    def setUp(self):
        self.task = import_module("examples.harbor-terminus.container_tool")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def capture(self, stdout, stderr="", stop=None):
        return self.task.preview_bash(
            dict(stdout=stdout, stderr=stderr, returncode=7, stopped_by=stop),
            self.root,
        )

    def test_original_limits_and_stops(self):
        for text in ("", "x" * 8192, "a\n" * 2000, "\n" * 1999 + "x"):
            self.assertNotIn("preview", self.capture(text))
        for reason in ("tool_wall_limit", "tool_output_limit"):
            self.assertNotIn("preview", self.capture("x" * 9000, stop=reason))
        self.assertFalse(list(self.root.iterdir()))

    def test_preserve_large_capture_utf8_status_and_never_overwrite(self):
        for text in ("😀" * 3000, "a\n" * 2001, "x" * 8193, "x\0" * 65000):
            with self.subTest(size=len(text)):
                result = self.capture("start" + text, "end")
                preview = result["preview"]
                self.assertLessEqual(len(preview.encode()), 8192)
                self.assertLessEqual(len(preview.split("\n")), 2000)
                self.assertTrue(preview.startswith("start") and preview.endswith("end"))
                self.assertNotIn("�", preview)
                self.assertIn("Middle omitted", preview)
                self.assertEqual(result["returncode"], 7)
                path = Path(result["capture_path"])
                self.assertIn(str(path), preview)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.read_bytes(), ("start" + text + "end").encode())
        self.assertEqual(len(list(self.root.iterdir())), 4)

    def test_existing_link_or_storage_failure_does_not_erase_exit_status(self):
        target = self.root / "important"
        target.write_text("untouched")
        (self.root / ("pi-output-" + "00" * 8 + ".txt")).symlink_to(target)
        with patch.object(self.task.os, "urandom", return_value=bytes(8)):
            result = self.capture("x" * 9000)
        self.assertEqual(target.read_text(), "untouched")
        self.assertIsNone(result["capture_path"])
        self.assertIn("Could not save", result["preview"])
        self.assertEqual(result["returncode"], 7)

    def test_variant_requires_single_pi_runner(self):
        profiles = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(
            profiles.budget_arguments("pi", None, None, pi_bash_preview=True),
            ["--pi-bash-preview"],
        )
        for other in (None, "worker", "terminus-2"):
            with self.assertRaises(ValueError):
                profiles.budget_arguments(other, None, None, pi_bash_preview=True)
