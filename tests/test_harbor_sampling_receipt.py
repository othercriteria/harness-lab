"""Offline coverage of the Harbor client boundary, including partial evidence."""

import json
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
with patch.dict(sys.modules), patch.object(sys, "path", [str(example), *sys.path]):
    sampling = import_module("sampling_receipt")
    profile = import_module("worker_profile")

BLOCK = b"""0.21.253.963 I slot launch_slot_: id  0 | task -1 | sampler params:
\trepeat_last_n = 64, repeat_penalty = 1.000, presence_penalty = 0.000
\ttop_k = 50, top_p = 1.000, min_p = 0.000, temp = 0.600
0.21.253.966 I slot launch_slot_: id  0 | task 1 | processing task, is_child = 0
"""
SENT = {"temperature": 0.6, "seed": 20732}


def request(path, params=SENT):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"messages": [{"content": "private prompt"}], **params}))


class SamplingReceiptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.trial = self.root / "trials/test"
        self.trial.mkdir(parents=True)
        self.warm = self.root / "warm/test"
        self.worker = self.trial / "agent/worker"
        self.log = self.root / "sessions/session/server.log"
        self.log.parent.mkdir(parents=True)
        self.log.write_bytes(BLOCK.replace(b"50", b"20"))

    def record(self, runner="worker"):
        return sampling.record_sampling(
            self.root, "test", runner, profile.INKLING_LOW_PROFILE
        )

    def read(self):
        text = (self.trial / "sampling.json").read_text()
        self.assertNotIn("private prompt", text)
        return json.loads(text)

    @patch.dict("os.environ", HARNESS_LAB_HARBOR_SESSION="session")
    def test_one_client_on_shared_server_including_graded_failure(self):
        with self.assertRaisesRegex(RuntimeError, "trial failed"), self.record():
            request(self.warm / "warmup.request.json")
            for i in range(1, 4):
                request(self.worker / f"request-{i:03d}.request.json")
            request(self.worker / "context-001.apply-template.request.json")
            with self.log.open("ab") as out:
                out.write(b"general.sampling.top_k = 20\n" + BLOCK * 4)
            raise RuntimeError("trial failed")
        data = self.read()
        self.assertEqual(data["registered"]["top_k"], 20)
        self.assertEqual(data["policy"], "temperature-only-v1")
        self.assertEqual(
            data["backend"]["byte_range"], [len(BLOCK), self.log.stat().st_size]
        )
        self.assertEqual(data["backend"]["blocks"], 4)
        self.assertEqual(data["backend"]["common_values"]["temperature"], 0.6)
        (scored,) = data["scored"]
        self.assertEqual(scored["count"], 3)
        for phase in (data["warmup"], scored):
            self.assertEqual(phase["requested"], SENT)
            self.assertEqual(
                phase["inherited"],
                {
                    "top_k": 50,
                    "top_p": 1,
                    "min_p": 0,
                    "presence_penalty": 0,
                    "repeat_penalty": 1,
                },
            )
            self.assertEqual(phase["effective_unknown"], ["frequency_penalty"])

    @patch.dict("os.environ", HARNESS_LAB_HARBOR_SESSION="session")
    def test_mini_attempt_counts_primary_requests_only(self):
        with sampling.record_sampling(self.root, "test", "mini", profile.GLIMMER_DFLASH):
            request(self.warm / "request-001.json")
            request(self.trial / "agent/mini/request-001.json")
            request(self.trial / "agent/mini/incomplete/request-001.json")
            with self.log.open("ab") as out:
                out.write(BLOCK * 2)
        data = self.read()
        self.assertTrue(data["backend"]["counts_match"])
        self.assertEqual(data["runner"], "mini")
        self.assertEqual(data["scored"][0]["requested"], SENT)

    @patch.dict("os.environ", HARNESS_LAB_HARBOR_SESSION="session")
    def test_pi_keeps_changed_captures_and_only_common_observations(self):
        with self.record("pi"):
            request(self.warm / "request-001.json")
            pi = self.trial / "agent/pi"
            request(pi / "request-001.json")
            request(pi / "request-001.http-error.json")
            request(pi / "request-002.json", SENT | {"top_k": 20})
            with self.log.open("ab") as out:
                out.write(BLOCK * 2 + BLOCK.replace(b"50", b"20"))
        data = self.read()
        self.assertTrue(data["backend"]["counts_match"])
        first, second = data["scored"]
        self.assertEqual(first["requested"], SENT)
        self.assertEqual(second["requested"]["top_k"], 20)
        self.assertIn("top_k", first["effective_unknown"])
        self.assertEqual(second["inherited"]["top_p"], 1.0)

    def test_missing_log_partial_request_or_bad_counts_never_use_registry_defaults(
        self,
    ):
        request(self.warm / "warmup.request.json")
        path = self.worker / "request-001.request.json"
        request(path)
        for log in (None, self.log):
            row = sampling.receipt(
                self.root, "test", "worker", profile.QWEN_PROFILE, {"top_k": 20}, log
            )
            self.assertFalse(row["backend"]["counts_match"])
            self.assertIn("top_k", row["warmup"]["effective_unknown"])
            self.assertEqual(row["scored"][0]["inherited"], {})
        path.write_text("{")
        self.log.write_bytes(BLOCK * 2)
        row = sampling.receipt(
            self.root, "test", "worker", profile.QWEN_PROFILE, {}, self.log
        )
        self.assertFalse(row["backend"]["counts_match"])
        self.assertEqual(row["scored"][0]["requested"], "unknown")

    def test_terminus_configuration_is_not_a_scored_request(self):
        with self.record("terminus-2"):
            (self.trial / "warmup.json").write_text(
                '{"sampling":{"temperature":0.6},"seed":20732}'
            )
        data = self.read()
        self.assertEqual(data["warmup"]["requested"], SENT)
        self.assertEqual(data["scored"][0]["requested"], "unknown")

    def test_scripted_control_has_no_model_receipt(self):
        with self.record("worker-control"):
            pass
        self.assertFalse((self.trial / "sampling.json").exists())
