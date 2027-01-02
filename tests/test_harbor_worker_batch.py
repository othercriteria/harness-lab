"""A resident backend can serve independent, prepared Worker tasks in order."""

import sys
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch


class WorkerBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            cls.pair = import_module("examples.harbor-terminus.pair")

    def test_full_python_panel_in_pin_order(self):
        tasks = [k for k in self.pair.TASKS if k.startswith("quix-")]
        self.assertEqual(len(tasks), 40)
        self.assertEqual(tasks[0], "quix-shortest-path-length")
        for task in tasks:
            stem = task.removeprefix("quix-").replace("-", "_")
            overlay = self.pair.TASKS[task]
            self.assertEqual(overlay["artifacts"], [f"/app/fixed_{stem}.py"])
            self.assertRegex(
                overlay["package"], rf"^quixbugs/python-{stem}@sha256:[0-9a-f]{{64}}$"
            )
        self.assertEqual(
            self.pair.worker_batch(
                tasks[0], tasks[1:], "worker", self.pair.QWEN_PROFILE, "off"
            ),
            [(task, "worker") for task in tasks],
        )

    def test_batch_rejects_ambiguous_or_unprepared_tasks_before_launch(self):
        for first, extra, runner, starter in (
            ("fix-git", "fix-git", "worker", "off"),
            ("fix-git", "unknown", "worker", "off"),
            ("fix-git", self.pair.NATIVE_LAYOUT, "worker", "off"),
            ("timing", "fix-git", "worker", "off"),
            ("query-optimize", "fix-git", "worker", "async"),
            ("prove-plus-comm", "fix-git", None, "off"),
            ("prove-plus-comm", "fix-git", "pi", "off"),
        ):
            with (
                self.subTest(first=first, extra=extra, runner=runner),
                self.assertRaises(ValueError),
            ):
                self.pair.worker_batch(
                    first, [extra], runner, self.pair.QWEN_PROFILE, starter
                )

    def test_second_task_must_also_qualify_for_profile(self):
        with self.assertRaisesRegex(ValueError, "qualified task image"):
            self.pair.worker_batch(
                "chess-best-move",
                ["fix-git"],
                "worker",
                "muse-glimmer-15-int4-b13494-32k-high-dflash7-vision",
                "off",
            )
