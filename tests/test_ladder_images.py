"""Vision is explicit, uses the live tool prefix and keeps private pixels local."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness_lab.observatory.server import Evidence
from harness_lab.runtime.ladder_images import Decoder
from harness_lab.runtime.protocol import (
    ladder_profile,
    load_protocol,
    require_task_protocol,
    validate_protocol,
)
from harness_lab.runtime.sandbox import write_json
from harness_lab.tools import vision

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "muse-glimmer-15-int4-b13494-32k-high-dflash7"


class LadderImageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_no_implicit_projector_or_unmeasured_images(self):
        limits = load_protocol("board-visual-60-v1")
        with self.assertRaisesRegex(ValueError, "delegated"):
            require_task_protocol({"kind": "delegated-repository"}, limits)
        self.assertIn("projector_artifact", ladder_profile(PROFILE, limits))
        self.assertNotIn("projector_artifact", ladder_profile(PROFILE, {}))
        with self.assertRaisesRegex(ValueError, "projector"):
            ladder_profile("qwen36-instruct", limits)
        with self.assertRaisesRegex(ValueError, "capacity"):
            ladder_profile(PROFILE, limits | {"context_capacity_tokens": 4096})
        for override in (
            dict(view_image=1),
            dict(read_file=False),
            dict(context_policy=None),
        ):
            with self.assertRaisesRegex(ValueError, "view_image"):
                validate_protocol(limits | override)
        config = self.root / "configs"
        config.mkdir()
        profile = ladder_profile(PROFILE, {})
        write_json(config / "servers.json", {PROFILE: profile})
        for projector in ({}, {PROFILE: profile["artifact"] | {"revision": "a" * 40}}):
            (config / "projectors.json").write_text(json.dumps(projector))
            with self.assertRaisesRegex(ValueError, "projector"):
                ladder_profile(PROFILE, limits, self.root)

    def test_projectors_and_placement_match_harbor(self):
        from importlib import import_module

        harbor = import_module("examples.harbor-terminus.worker_profile")
        limits = load_protocol("switchyard-visual-120-v1")
        for alias, name in harbor.VISION_PROFILES.items():
            with self.subTest(alias=alias):
                self.assertEqual(ladder_profile(name, limits), harbor.registered_profile(alias))
        for name, flag, value in (
            ("qwen4-35b-iq4xs-32k-low-mtp2-cpu8", "--n-cpu-moe", "8"),
            ("inkling-iq4nl-b13171-32k-dspark-n7-fit3072", "--fit-target", "3072"),
        ):
            text = ladder_profile(name, {})
            visual = ladder_profile(name, limits)
            projector = visual.pop("projector_artifact")
            self.assertEqual(text, visual)
            self.assertEqual(projector["revision"], text["artifact"]["revision"])
            args = text["server_args"]
            self.assertEqual(args.count(flag), 1)
            self.assertEqual(args[args.index(flag) + 1], value)

    def test_stock_inkling_challenger_changes_only_backend_and_fit(self):
        limits = load_protocol("board-visual-60-v1")
        original = ladder_profile("inkling-iq4nl-b13171-32k-dspark-n7-fit3072", limits)
        challenger = ladder_profile("inkling-iq4nl-b13895-32k-dspark-n7-fit1024", limits)
        for key in ("backend_revision", "binary", "binary_sha256"):
            self.assertNotEqual(original.pop(key), challenger.pop(key))
        args = original["server_args"]
        args[args.index("--fit-target") + 1] = "1024"
        self.assertEqual(original, challenger)

    def test_matched_tasks_require_their_own_modality_and_external_checks(self):
        for family in ("status-board", "switchyard"):
            for arm in ("visual", "text"):
                name = f"{family}-{arm}"
                metadata = json.loads((ROOT / "tasks" / name / "task.json").read_bytes())
                limits = load_protocol(f"switchyard-{arm}-120-v1")
                require_task_protocol(metadata, limits)
                with self.assertRaisesRegex(ValueError, "modality"):
                    require_task_protocol(metadata, limits | {"view_image": arm == "text"})
                with self.assertRaisesRegex(ValueError, "behavioral"):
                    require_task_protocol(metadata, limits | {"behavioral_gate": None})

    def test_reject_indirect_missing_oversized_before_decode(self):
        decoder = Decoder.__new__(Decoder)
        (self.root / "link").symlink_to(ROOT / "tasks/status-board-visual/public")
        (self.root / "final").symlink_to(self.root / "large")
        with (self.root / "large").open("wb") as stream:
            stream.truncate(16 * 1024**2 + 1)
        with patch("subprocess.run") as run:
            for path in ("absent", "link/board.png", "final", "large"):
                self.assertIn("error", decoder(self.root, {"path": path}))
            with self.assertRaises(ValueError):
                decoder(self.root, {"path": "../board.png"})
            run.assert_not_called()

    def test_ladder_preview_binds_trial_receipt_without_embedding_pixels(self):
        catalog = Evidence(self.root)
        out = self.root / "run/experiment/trial"
        out.mkdir(parents=True)
        env = Mock(output=out, agent_deadline=time.monotonic() + 60)
        action = vision.action(
            dict(id="call", function={"arguments": '{"path":"sample.png"}'})
        )
        decoder = Mock(
            return_value=dict(
                size=[1, 1],
                source_size=[1, 1],
                source_bytes=120,
                source_sha256="0" * 64,
                rgb="AQID",
            )
        )
        result = vision.inspect(env, action, out / "tool-001", 30, decoder=decoder)
        digest = result["image"]["png_sha256"]
        decoder.return_value = {"error": "bad png"}
        vision.inspect(env, action, out / "tool-002", 30, decoder=decoder)
        trace = catalog.trace("run", "trial")
        first, second = trace["events"]
        self.assertEqual(first["snapshots"][0]["digest"], digest)
        self.assertNotIn("snapshots", second)
        self.assertNotIn("data:image", json.dumps(trace))
        self.assertEqual(
            catalog.snapshot("run", "trial", "tool-001", digest),
            (out / "images" / (digest + ".png")).read_bytes(),
        )
        for event in ("tool-002", "../tool-001", "image-001"):
            with self.assertRaises(ValueError):
                catalog.snapshot("run", "trial", event, digest)
