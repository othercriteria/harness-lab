"""Portable coverage for the host half of Harbor's isolated PNG observation."""

import base64
import hashlib
import json
import sys
import tempfile
import time
import unittest
import zlib
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from harness_lab.inference.serve_trial import (
    verified_model_args,
    verify_profile_weights,
)
from harness_lab.observatory.harbor import HarborCatalog

vision = import_module("examples.harbor-terminus.vision")
profiles = import_module("examples.harbor-terminus.worker_profile")
pi = import_module("examples.harbor-terminus.pi_runner")


def image_result():
    return dict(
        rgb=base64.b64encode(b"\xf0\x11\x00").decode(),
        source_sha256="a" * 64,
        source_size=[1, 1],
        size=[1, 1],
        source_bytes=85,
    )


def call(path="sample.png", **extra):
    return vision.action(
        {"id": "x", "function": {"arguments": json.dumps(dict(path=path, **extra))}}
    )


class TextModel:
    calls = 1

    def request_body(self, data):
        return json.dumps(data).encode()

    def count_tokens(self, *args, **kwargs):
        return 42


class Model(vision.ImageRequests, TextModel):
    pass


class VisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trial = self.root / "trials" / "vision-a"
        self.output = self.trial / "agent" / "worker"
        self.output.mkdir(parents=True)
        self.history = vision.ImageHistory(
            self.output, {"mode": "none"}, expose_ids=True
        )
        self.model = Model()
        self.model.output = self.output
        self.env = SimpleNamespace(
            output=self.output,
            agent_deadline=time.monotonic() + 60,
            remote=Mock(return_value=image_result()),
        )

    def view(self, n):
        result = vision.inspect(self.env, call(), self.output / f"tool-{n:03d}", 50)
        msg = {"role": "tool", "content": json.dumps(result)}
        self.history.record(msg, call()["command"], plain_text=True)
        return msg

    def test_paths_and_budget(self):
        for bad in (
            "../a",
            "/etc/passwd",
            "/workspace/../a",
            "/workspace//a",
            "",
            None,
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                call(bad)
        with self.assertRaises(ValueError):
            call(start_line=1)
        self.assertEqual(call("/workspace/a.png")["arguments"], {"path": "a.png"})
        too_late = vision.inspect(self.env, call(), self.output / "tool-001", 4)
        self.assertIn("Insufficient time", too_late["output"])
        self.env.remote.assert_not_called()
        for n in range(2, 68):
            result = vision.inspect(self.env, call(), self.output / f"tool-{n:03d}", 50)
            self.assertEqual(result["returncode"], 0)
            self.assertNotIn("remaining_image_views", result)
        self.assertEqual(len(list((self.output / "images").iterdir())), 1)

    def test_harbor_brief_can_name_the_actual_workdir(self):
        def view(path, root="/app"):
            return vision.action(
                {"id": "x", "function": {"arguments": json.dumps({"path": path})}},
                workdir=root,
            )["arguments"]

        for path in ("code.png", "/app/code.png", "/workspace/code.png"):
            self.assertEqual(view(path), {"path": "code.png"})
        for path in ("/app", "/app/", "/app/../x", "/app//x", "/apple/x", "/tmp/x"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                view(path)
        with self.assertRaises(ValueError):
            view("/app/x", root="/app/subdir")

    def test_untrusted_pixels_and_encoding(self):
        meta, png = vision.encode(image_result())
        self.assertEqual(hashlib.sha256(png).hexdigest(), meta["png_sha256"])
        self.assertEqual(zlib.decompress(png[41:-16]), b"\0\xf0\x11\x00")
        for change in (
            {"rgb": "!!xx"},
            {"rgb": "AQ=="},
            {"size": [True, 1]},
            {"size": [769, 1]},
            {"source_size": [10000, 900]},
            {"source_sha256": "../outside"},
            {"source_bytes": 17000000},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                vision.encode(image_result() | change)

    def test_latest_visible_id_only_and_no_resurrection(self):
        first = self.view(1)
        self.env.remote.return_value = {"error": "missing"}
        failure = self.view(2)
        self.assertIn("image_ref", self.history.wire([first, failure])[0])
        self.env.remote.return_value = image_result()
        second = self.view(3)
        # Identical bytes and tool call IDs still refer to distinct observations.
        before = [first, failure, second]
        wire = self.history.wire(before)
        self.assertEqual(
            [m["image_ref"]["observation_id"] for m in wire if "image_ref" in m],
            ["o0003"],
        )
        self.assertNotIn("image_ref", json.dumps(before))
        self.assertNotIn("image_ref", json.dumps(self.history.wire([first])))
        self.history.masked.add("o0003")
        self.assertNotIn("image_ref", json.dumps(self.history.wire(before)))
        self.assertNotIn(
            "image_ref",
            json.dumps(self.history.wire([{"role": "user", "content": "reset"}])),
        )

    def test_count_and_completion_use_same_local_bytes(self):
        payload = {"messages": self.history.wire([self.view(1)])}
        self.model.context_post = Mock(return_value={"input_tokens": 4321})
        self.assertEqual(self.model.count_tokens(payload, "before"), 4321)
        self.model.context_post.assert_called_once_with(
            "v1/chat/completions/input_tokens", payload, "context-002.before"
        )
        self.assertEqual(self.model.count_tokens({"messages": []}, "before"), 42)
        self.model.context_post.return_value = {"input_tokens": False}
        with self.assertRaises(ValueError):
            self.model.count_tokens(payload, "after")
        body = json.loads(self.model.request_body(payload))
        self.assertNotIn("image_ref", body["messages"][0])
        url = body["messages"][0]["content"][1]["image_url"]["url"]
        self.assertTrue(url.startswith("data:image/png;base64,"))
        self.assertNotIn("data:image", json.dumps(payload))
        (path,) = (self.output / "images").iterdir()
        self.assertEqual(base64.b64decode(url.split(",")[1]), path.read_bytes())
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.model.request_body(payload)

    def test_catalog_displays_receipt_without_media(self):
        msg = self.view(1)
        payload = {"messages": self.history.wire([msg])}
        (self.output / "request-002.request.json").write_text(json.dumps(payload))
        agent = {
            "import_path": "harbor_worker:Worker",
            "kwargs": {"control": False, "task_key": "chess-best-move"},
            "model_name": "inkling",
        }
        (self.trial / "config.json").write_text(json.dumps({"agent": agent}))
        trace = HarborCatalog([self.root]).trace(self.root.name, self.trial.name)
        events = {e["id"]: e for e in trace["events"]}
        self.assertTrue(events["tool-001"]["read_only"])
        self.assertEqual(events["tool-001"]["state"], "read returned")
        self.assertEqual(
            events["request-002"]["image_refs"][0]["observation_id"], "o0001"
        )
        self.assertNotIn("data:image", json.dumps(trace))
        self.assertNotIn("images/", json.dumps(trace["artifacts"]))

    def test_pi_reads_bounded_snapshots_and_archives_only_references(self):
        tool = Mock(side_effect=[image_result(), {"error": "Missing file"}])
        images = pi.PiImages(self.output, "/app", tool)
        with patch.dict(sys.modules, vision=vision):
            for path in ("/tmp/other.png", "../other.png", "/app/../other.png"):
                self.assertIn("error", images.read(path, "bad", 60, turn=1))
            tool.assert_not_called()
            reply = images.read("/app/sample.png", "a", 60, turn=1)
            same_turn = images.read("second.png", "second", 60, turn=1)
            self.assertIn("next turn", same_turn["error"])
            self.assertEqual(images.image_attempts, 1)
            tool.assert_called_once_with({"path": "sample.png"}, 5, image=True)
            self.assertIn("error", images.read("missing.png", "b", 60, turn=2))
        part = {
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64," + reply["data"]},
        }
        path = self.output / "request-002.json"
        request = {"messages": [{"role": "user", "content": [part]}]}
        expected = json.dumps(request)
        self.assertEqual(pi.archive_request(path, request, images), expected)
        self.assertNotIn(reply["data"], path.read_text())
        receipt = json.loads(path.with_suffix(".media.json").read_bytes())
        self.assertEqual(
            receipt["wire_sha256"], hashlib.sha256(expected.encode()).hexdigest()
        )
        self.assertEqual(
            receipt["attachments"],
            [
                {
                    "receipt": "image-001",
                    "png_sha256": reply["visible"]["image"]["png_sha256"],
                }
            ],
        )
        for state, role, parts in [
            (None, "user", [part]),
            (images, "tool", [part]),
            (images, "user", [part, part]),
            (images, "user", [part | {"image_url": {"url": "file:///tmp/sample.png"}}]),
        ]:
            fresh = self.output / "bad.json"
            with self.assertRaisesRegex(ValueError, "Unexpected pi media"):
                pi.archive_request(
                    fresh, {"messages": [{"role": role, "content": parts}]}, state
                )
            self.assertFalse(fresh.exists())

    def test_pi_control_and_vision_share_sampling(self):
        with patch.dict(sys.modules, worker_profile=profiles):
            for name, base in profiles.VISION_PROFILES.items():
                control = pi.pi_options(base, 123)
                self.assertFalse(control["vision_enabled"])
                self.assertEqual(
                    pi.pi_options(name, 123), control | {"vision_enabled": True}
                )
                self.assertEqual(
                    control["sampling"],
                    profiles.registered_profile(base)["sampling"]
                    | {"cache_prompt": True, "seed": 123},
                )

    def test_projector_is_separate_verified_artifact(self):
        for name, base in profiles.VISION_PROFILES.items():
            profile = profiles.registered_profile(name)
            projector = profile.pop("projector_artifact")
            expected = profiles.registered_profile(base)
            if name == profiles.QWEN4_VISION:
                expected["server_args"].extend(["--n-cpu-moe", "6"])
            self.assertEqual(expected, profile)
            self.assertEqual(
                name in profiles.RECOVERY_PROFILES, base in profiles.RECOVERY_PROFILES
            )
            self.assertEqual(projector["revision"], profile["artifact"]["revision"])
            for runner in ("worker", "pi"):
                for task in (
                    "chess-best-move",
                    "gcode-to-text",
                    "code-from-image",
                    "extract-moves-from-video",
                    "video-processing",
                    "path-tracing",
                    "financial-document-processor",
                ):
                    profiles.validate_runner(name, runner, task=task)
                with self.assertRaisesRegex(ValueError, "qualified task image"):
                    profiles.validate_runner(name, runner, task="query-optimize")
            with self.assertRaises(ValueError):
                profiles.validate_runner(name, "terminus-2")
            with self.assertRaises(ValueError):
                verify_profile_weights(
                    profile | {"projector_artifact": {"files": []}}, mode="metadata"
                )
            with self.assertRaises(ValueError):
                verify_profile_weights(
                    profile | {"server_args": ["--mmproj=x"]}, mode="metadata"
                )
        weights = {role: [{"path": role}] for role in ("target", "draft", "projector")}
        self.assertEqual(
            verified_model_args(weights),
            [
                "--model",
                "target",
                "--spec-draft-model",
                "draft",
                "--mmproj",
                "projector",
            ],
        )
