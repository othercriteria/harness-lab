"""Rehearse a CPU queue with fake build outputs. No Docker, network or GPU."""

import json
import subprocess
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
from unittest.mock import patch

suite = import_module("examples.harbor-terminus.suite_setup")
prepare = import_module("examples.harbor-terminus.prepare")


class SuiteSetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tasks = ["quix-to-base", "quix-wrap", "quix-gcd"]
        self.calls = Counter()
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(
            patch.object(suite.subprocess, "run", side_effect=self.control)
        )

    def control(self, args, **kwargs):
        self.assertTrue(kwargs["check"])
        self.assertTrue(kwargs["pass_fds"])
        task = args[-1]
        self.calls[task] += 1
        if task == "--fetch-only":
            return
        self.assertEqual(kwargs["env"]["HARBOR_TELEMETRY"], "0")
        prepared = self.root / "prepared" / task
        prepared.mkdir(parents=True)
        for path, policy in prepare.COMPOSE_POLICY.items():
            dest = prepared / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(policy)
        kwargs["stdout"].write(b"original log")
        if task == "quix-wrap" and self.calls[task] == 1:
            raise subprocess.CalledProcessError(1, args)
        build = self.root / "build" / task
        build.mkdir(parents=True)
        images = {"agent": "sha256:" + "1" * 64, "verifier": "sha256:" + "2" * 64}
        suite.publish(build / "images.json", images)
        for role in suite.ROLES:
            path = self.root / "trials" / f"hx-{task}-{role}-123456789a"
            path.mkdir()
            agent = {"name": role}
            if role == "worker-control":
                agent = {
                    "import_path": "harbor_worker:Worker",
                    "kwargs": {"control": True},
                }
                suite.publish(
                    path / "control-transfer.json",
                    {"output": "after\n", "returncode": 0},
                )
            suite.publish(
                path / "result.json",
                {
                    "trial_name": path.name,
                    "task_name": suite.TASKS[task]["package"].split("@")[0],
                    "task_checksum": "f" * 64,
                    "config": {"task": {"path": str(prepared)}, "agent": agent},
                    "exception_info": None,
                    "reward_valid": True,
                    "verifier_result": {"rewards": {"reward": int(role == "oracle")}},
                },
            )
            suite.publish(path / "image-binding.json", {"images": images})
            for name, image in images.items():
                suite.publish(
                    path / f"{name}-resources.json",
                    {
                        "failures": {},
                        "remaining_containers": [],
                        "services": [{"image": image, "service": "main"}],
                    },
                )

    def test_failed_middle_keeps_neighbors_and_one_install(self):
        with self.assertRaisesRegex(ValueError, "quix-wrap"):
            suite.run(self.root, self.tasks, 2, False)
        middle = self.root / "preparation/quix-wrap"
        (log,) = middle.glob("*.log")
        with self.assertRaisesRegex(ValueError, "quix-wrap"):
            suite.run(self.root, self.tasks, 1, False)
        suite.run(self.root, self.tasks, 1, True)
        self.assertEqual(
            self.calls,
            {"--fetch-only": 1, "quix-wrap": 2, "quix-gcd": 1, "quix-to-base": 1},
        )
        self.assertEqual(log.read_bytes(), b"original log")
        self.assertEqual(len(list(middle.glob("*.log"))), 2)
        self.assertTrue(next(middle.glob("incomplete-*/prepared")).is_dir())
        self.assertTrue((middle / "ready.json").is_file())
        with self.assertRaisesRegex(ValueError, "Changed queue"):
            suite.run(self.root, self.tasks[::-1], 1, True)

    def test_interrupt_and_resume_from_published_receipts(self):
        tasks = [self.tasks[0], self.tasks[2]]

        original = suite.prepare_one

        def before_start(root, task, *args):
            if task == tasks[1]:
                raise KeyboardInterrupt
            return original(root, task, *args)

        with (
            patch.object(suite, "prepare_one", side_effect=before_start),
            self.assertRaises(KeyboardInterrupt),
        ):
            suite.run(self.root, tasks, 1, False)
        suite.run(self.root, tasks, 1, False)
        self.assertEqual(
            self.calls, {"--fetch-only": 1, "quix-gcd": 1, "quix-to-base": 1}
        )

    def test_invalid_evidence_cannot_be_retried_as_unfinished(self):
        tasks = self.tasks[:1]
        suite.run(self.root, tasks, 1, False)
        path = self.root / "trials/hx-quix-to-base-oracle-123456789a"
        for filename, edit in [
            ("agent-resources.json", {"remaining_containers": ["forgotten"]}),
            ("image-binding.json", {"images": {}}),
            ("result.json", {"task_checksum": "0" * 64}),
            ("result.json", {"reward_valid": False}),
            ("result.json", {"verifier_result": {"rewards": {"reward": 0}}}),
        ]:
            file = path / filename
            saved = file.read_bytes()
            file.write_text(json.dumps(json.loads(saved) | edit))
            with self.assertRaisesRegex(ValueError, "quix-to-base"):
                suite.run(self.root, tasks, 1, True)
            file.write_bytes(saved)
        (self.root / "prepared/quix-to-base/extra").touch()
        with self.assertRaisesRegex(ValueError, "quix-to-base"):
            suite.run(self.root, tasks, 1, True)
        self.assertEqual(self.calls["quix-to-base"], 1)

    def test_shared_context_is_staged_before_concurrent_lanes(self):
        with patch.object(suite.dabstep, "cache_context") as stage:

            def check_lane(*args):
                stage.assert_called_once_with(
                    self.root / "dabstep-data" / suite.dabstep.REVISION
                )
                return "prepared"

            with patch.object(suite, "prepare_one", side_effect=check_lane) as lane:
                suite.run(self.root, ["dabstep-5", "dabstep-49"], 2, False)
                self.assertEqual(lane.call_count, 2)

    def test_never_adopts_unowned_or_scored_panel(self):
        (self.root / "trials/h79-existing").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "non-control"):
            suite.run(self.root, self.tasks, 2, True)
        self.assertFalse(self.calls)
