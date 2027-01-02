"""Simulated paired controller, including a loss of control between Worker calls."""

import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from harness_lab.observatory.harbor_session import Unresolved, owned_session


class DispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            cls.s = import_module("examples.harbor-terminus.suite_dispatch")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "trials/hx-setup").mkdir(parents=True)
        tasks = ["one", "two", "three", "four"]
        self.cells = [
            dict(
                task=t,
                profile="low",
                seed=21,
                label="batch-001",
                requested={"seed": 21},
            )
            for t in tasks
        ]
        self.snapshot = dict(
            settings=dict(profile="low"),
            cells=self.cells,
            tasks={
                t: dict(
                    task_checksum=t,
                    digest="digest-" + t,
                    images={"agent": "a", "verifier": "v"},
                )
                for t in tasks
            },
        )
        self.save = self.s.pair.save
        self.calls = []
        self.interrupt = 2
        self.enterContext(patch.object(self.s.pair, "run", side_effect=self.pair))

    def pair(
        self,
        root,
        session,
        first,
        runner,
        *,
        worker_profile,
        seed,
        also_worker_task,
        trial_label,
        check_trial,
    ):
        path = root / "sessions" / session
        path.mkdir(parents=True)
        schedule = [[t, runner] for t in [first, *also_worker_task]]
        self.save(
            path / "launch.json",
            dict(trial_label=trial_label, schedule=schedule, profile=worker_profile),
        )
        try:
            for t, _ in schedule:
                if len(self.calls) == self.interrupt:
                    raise KeyboardInterrupt
                self.calls.append(t)
                name = f"h79-{t}-{trial_label}"
                d = root / "trials" / name
                d.mkdir()
                (root / "warm" / name).mkdir(parents=True)
                (path / f"{name}.log").touch()
                self.save(path / f"{name}.client-time.json", dict(returncode=0))
                kwargs = dict(
                    control=False, worker_profile=worker_profile, seed=seed, task_key=t
                )
                agent = dict(import_path="harbor_worker:Worker", kwargs=kwargs)
                self.save(
                    d / "result.json",
                    dict(
                        trial_name=name,
                        task_checksum=t,
                        config=dict(agent=agent),
                        reward_valid=True,
                        verifier_result=dict(rewards=dict(reward=int(t != "one"))),
                    ),
                )
                self.save(d / "lock.json", dict(task=dict(digest="digest-" + t)))
                images = self.snapshot["tasks"][t]["images"]
                self.save(d / "image-binding.json", dict(images=images))
                for role, image in images.items():
                    self.save(
                        d / f"{role}-resources.json",
                        dict(
                            failures={},
                            remaining_containers=[],
                            services=[dict(service="main", image=image)],
                        ),
                    )
                group = dict(requested={"seed": seed})
                self.save(
                    d / "sampling.json",
                    dict(
                        schema="harbor-sampling-v1",
                        profile=worker_profile,
                        backend=dict(source=f"sessions/{session}/server.log"),
                        warmup=group,
                        scored=[group],
                    ),
                )
                check_trial(t, name, path)
        finally:
            self.save(path / "server-closed.json", dict(returncode=0))

    def remaining(self):
        return self.s.remaining(self.root, self.snapshot)

    def test_interrupted_group_keeps_zero_and_stable_trial_ids(self):
        with self.assertRaises(KeyboardInterrupt):
            self.s.dispatch(self.root, self.snapshot, self.remaining(), None)
        self.assertEqual(self.remaining(), self.cells[2:])
        self.interrupt = None
        self.s.dispatch(self.root, self.snapshot, self.remaining(), None)
        self.assertEqual(self.remaining(), [])
        self.assertEqual(self.calls, ["one", "two", "three", "four"])
        trial = self.root / "trials/h79-three-batch-001"
        _, session, launch = owned_session(trial)
        self.assertEqual(session.name, "batch-001-part-2")
        self.assertEqual(launch["schedule"], [["three", "worker"], ["four", "worker"]])
        self.save(session / "launch.json", launch | {"schedule": [["four", "worker"]]})
        with self.assertRaises(Unresolved):
            owned_session(trial)
        with self.assertRaisesRegex(ValueError, "duplicate client"):
            self.remaining()

    def test_ambiguous_start_or_extra_attempt_blocks_dispatch(self):
        self.s.dispatch(self.root, self.snapshot, self.remaining(), 1)
        self.assertEqual(self.remaining(), self.cells[1:])
        session = self.root / "sessions/batch-001"
        for path in [
            session / "h79-one-batch-001.client-time.json",
            session / "server-closed.json",
        ]:
            data = path.read_bytes()
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                self.remaining()
            path.write_bytes(data)
        for path in [
            self.root / "warm/h79-two-batch-001",
            self.root / "trials/h79-one-retry",
        ]:
            path.mkdir()
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                self.remaining()
            path.rmdir()
        trial = self.root / "trials/h79-one-batch-001"
        self.save(trial / "lock.json", dict(task=dict(digest="different")))
        with self.assertRaisesRegex(ValueError, "identity"):
            self.remaining()

    def test_changed_images_fail_before_launch(self):
        config = self.root / "prepared/one"
        config.mkdir(parents=True)
        (config / "task.toml").write_text(
            '[environment]\ndocker_image="harness078/one-agent:a"\n[verifier.environment]\ndocker_image="harness078/one-verifier:b"\n'
        )
        with (
            patch.object(self.s.subprocess, "check_output", return_value="a\nwrong\n"),
            self.assertRaisesRegex(ValueError, "Installed images"),
        ):
            self.s.images(self.root, {"one": self.snapshot["tasks"]["one"]})
        self.assertFalse(self.calls)

    def test_missing_or_changed_terminal_receipts_are_never_successes(self):
        self.s.dispatch(self.root, self.snapshot, self.remaining(), 1)
        trial = self.root / "trials/h79-one-batch-001"
        for filename, updates in [
            ("result.json", {"reward_valid": False}),
            (
                "result.json",
                {"exception_info": {"exception_type": "VerifierTimeoutError"}},
            ),
            ("verifier-resources.json", {"remaining_containers": ["active"]}),
            ("sampling.json", {"scored": [{"requested": {"seed": 42}}]}),
        ]:
            path = trial / filename
            original = self.s.read(path)
            with self.subTest(file=filename, change=updates):
                self.save(path, original | updates)
                with self.assertRaises(ValueError):
                    self.remaining()
                self.save(path, original)

    def test_duplicate_client_even_without_second_result_blocks_dispatch(self):
        self.s.dispatch(self.root, self.snapshot, self.remaining(), 1)
        session = self.root / "sessions/batch-001-part-2"
        session.mkdir()
        for name in ("launch.json", "server-closed.json"):
            self.save(session / name, self.s.read(session.parent / "batch-001" / name))
        (session / "h79-one-batch-001.log").touch()
        with self.assertRaisesRegex(ValueError, "duplicate client"):
            self.remaining()
