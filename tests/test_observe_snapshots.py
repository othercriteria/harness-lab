"""Harbor previews resolve only a recorded observation in the selected trial."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

from harness_lab.observatory.harbor import HarborCatalog


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        panel = Path(tmp.name) / "panel"
        self.trial = panel / "trials" / "trial"
        self.trial.mkdir(parents=True)
        self.catalog = HarborCatalog([panel])
        self.meta, self.png = import_module("examples.harbor-terminus.vision").encode(
            dict(
                size=[1, 1],
                rgb="AQID",
                source_size=[1, 1],
                source_bytes=12,
                source_sha256="a" * 64,
            )
        )
        self.digest = self.meta["png_sha256"]

    def receipt(self, pi=False):
        agent = "harbor_pi:ExternalPi" if pi else "harbor_worker:Worker"
        (self.trial / "config.json").write_text(
            json.dumps(
                {
                    "agent": {
                        "import_path": agent,
                        "kwargs": {"task_key": "case", "control": False},
                    }
                }
            )
        )
        root = self.trial / "agent" / ("pi" if pi else "worker")
        (root / "images").mkdir(parents=True)
        self.path = root / "images" / (self.digest + ".png")
        self.path.write_bytes(self.png)
        event = "image-001" if pi else "tool-001"
        (root / (event + ".request.json")).write_text(
            json.dumps(
                {
                    "mode": "adapter-read",
                    "name": "view_image",
                    "tool_call_id": "c1",
                    "arguments": {"path": "unknown.png"},
                }
            )
        )
        self.result = root / (event + ".result.json")
        self.result.write_text(
            json.dumps({"ok": True, "visible": {"image": self.meta}})
        )
        return root

    def test_receipt_and_snapshot_must_agree(self):
        self.receipt()
        selected = ("panel", "trial", "tool-001", self.digest)
        (event,) = self.catalog.trace("panel", "trial")["events"]
        self.assertEqual(
            event["snapshots"],
            [{"event": "tool-001", "digest": self.digest, "size": [1, 1]}],
        )
        self.assertEqual(self.catalog.snapshot(*selected), self.png)
        for event, digest in [
            ("image-001", self.digest),
            ("../tool-001", self.digest),
            ("tool-001", "../file"),
        ]:
            with self.assertRaises(ValueError):
                self.catalog.snapshot("panel", "trial", event, digest)
        self.path.write_bytes(self.png + b"!")
        with self.assertRaises(ValueError):
            self.catalog.snapshot(*selected)
        self.path.unlink()
        target = self.trial / "other.png"
        target.write_bytes(self.png)
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            self.catalog.snapshot(*selected)
        self.result.write_text('{"ok":false}')
        self.assertNotIn("snapshots", self.catalog.trace("panel", "trial")["events"][0])

    def test_pi_links_only_matching_read(self):
        root = self.receipt(pi=True)
        steps = [
            {"tool_calls": [{"tool_call_id": key, "function_name": name}]}
            for key, name in [("c2", "read"), ("c1", "bash"), ("c1", "read")]
        ]
        (root.parent / "trajectory.json").write_text(json.dumps({"steps": steps}))
        events = self.catalog.trace("panel", "trial")["events"]
        self.assertEqual(["snapshots" in e for e in events], [False, False, True])
        (snapshot,) = events[-1]["snapshots"]
        self.assertEqual(
            self.catalog.snapshot(
                "panel", "trial", snapshot["event"], snapshot["digest"]
            ),
            self.png,
        )
        (root / "image-002.request.json").write_bytes(
            (root / "image-001.request.json").read_bytes()
        )
        self.assertNotIn(
            "snapshots", self.catalog.trace("panel", "trial")["events"][-1]
        )
