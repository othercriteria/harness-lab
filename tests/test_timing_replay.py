"""Offline controls for timing receipts. No Docker, NumPy, MuJoCo or submitted code."""

import json
import subprocess
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

report = import_module("examples.harbor-terminus.timing_report")
replay = import_module("examples.harbor-terminus.replay_timing")


def pytest_log(task, failed=()):
    return "".join(
        f"{'FAILED' if name in failed else 'PASSED'} ../tests/test_outputs.py::{name}\n"
        for name in sorted(report.EXPECTED[task])
    )


def row(kind, transcript, status=0):
    return dict(
        kind=kind,
        transcript=transcript,
        exit=status,
        limits={},
        truncated=False,
        transcript_sha256=replay.digest(transcript.encode()),
    )


class TimingReport(unittest.TestCase):
    def test_public_receipt_replays_offline(self):
        path = replay.RESULTS / "harbor-timing-mjcf-364.jsonl"
        with path.open() as stream:
            summary = report.summarize(stream)
        self.assertEqual(
            summary["upstream_counts"], {"passed": 2, "failed": 0, "incomplete": 0}
        )
        self.assertEqual(summary["paired"]["allclose_failed_seeds"], [])
        self.assertEqual(summary["paired"]["within_target"], 12)
        self.assertAlmostEqual(summary["paired"]["mean"], 0.48121632)
        self.assertAlmostEqual(
            summary["paired"]["max_component_error"], 3.7183e-6, places=10
        )

    def test_no_credit_or_loss_for_broken_grades(self):
        for task in (report.EIGEN, report.MJCF):
            name = sorted(report.EXPECTED[task])[0]
            good = pytest_log(task)
            bad = pytest_log(task, {name})
            self.assertEqual(report.pytest_failures(task, bad, 1), [name])
            for text, status in [
                (good + good, 0),
                (good, 1),
                (bad, 0),
                (good, 2),
                (bad.splitlines()[0], 1),
            ]:
                with self.assertRaises(ValueError):
                    report.pytest_failures(task, text, status)

    def test_schedule_and_transcript_integrity(self):
        task = report.MJCF
        raw = [
            dict(task=task, regrades_requested=3),
            row("paired", "", 1),
            row("upstream", pytest_log(task)),
            row("upstream", pytest_log(task, {"test_model_speed"}), 1),
            row("upstream", "", None),
        ]

        def read(rows):
            return report.summarize(map(json.dumps, rows))

        summary = read(raw)
        self.assertIn("incomplete", summary["paired"])
        self.assertEqual(
            summary["upstream_counts"], {"passed": 1, "failed": 1, "incomplete": 1}
        )
        for rows in [raw[:-1], raw + [raw[-1]], raw[:1] + raw[2:]]:
            with self.assertRaises(ValueError):
                read(rows)
        raw[2]["transcript"] += "changed"
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            read(raw)

    def test_eigen_median_of_ratios_and_raw_batches(self):
        rows = []
        for size in range(2, 11):
            for i in range(6):
                reference = 2 if i < 3 else 9
                candidate = 1 if i < 3 else 3
                order = ["reference", "candidate"]
                if i % 2:
                    order.reverse()
                rows.append(
                    dict(
                        size=size,
                        batch=i,
                        order=order,
                        reference=reference,
                        candidate=candidate,
                        samples_ns={
                            "reference": [reference] * 100,
                            "candidate": [candidate] * 100,
                        },
                    )
                )
        data = {
            "timings_ns": rows,
            "cases": {
                name: dict(pair=True, dominant=True, unchanged=True)
                for name in report.EIGEN_CASES
            },
        }
        data["cases"]["tie"]["pair"] = False
        data["cases"]["complex"]["unchanged"] = False
        summary = report.eigen_summary(data)
        self.assertEqual(summary["incorrect"], ["tie"])
        self.assertEqual(summary["mutations"], ["complex"])
        self.assertEqual(summary["by_size"]["2"]["median"], 2.5)
        rows[0]["candidate"] = 3
        with self.assertRaisesRegex(ValueError, "batch median"):
            report.eigen_summary(data)
        rows.pop()
        with self.assertRaisesRegex(ValueError, "batches"):
            report.eigen_summary(data)

    def test_mjcf_keeps_component_error_separate_from_relative_tolerance(self):
        rows = []
        for seed in range(12):
            order = (
                ["candidate", "reference"]
                if seed % 2 == 0
                else ["reference", "candidate"]
            )
            rows.append(
                dict(
                    seed=seed,
                    order=order,
                    seconds={
                        "candidate": 1 if seed % 2 else 3,
                        "reference": 2 if seed % 2 else 4,
                    },
                    grader=seed != 0,
                    max_abs=2e-5 if seed == 1 else 1.1e-5,
                )
            )
        result = report.mjcf_summary(rows)
        self.assertEqual(result["max_component_error"], 2e-5)
        self.assertEqual(result["allclose_failed_seeds"], [0])
        self.assertEqual(result["mean"], 0.625)
        self.assertEqual(result["within_target"], 6)
        for change in (
            dict(seed=1),
            dict(order=rows[1]["order"]),
            dict(max_abs=float("nan")),
            dict(seconds={"reference": 0, "candidate": 1}),
        ):
            with self.assertRaises(ValueError):
                report.mjcf_summary([rows[0] | change, *rows[1:]])


class TimingRunner(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = root / "eigen.py"
        self.file.write_bytes(b"fixed input")
        self.sha = replay.digest(self.file.read_bytes())

    def test_bound_inputs_before_launch(self):
        def prepare(sha, task=report.EIGEN, image=None):
            return replay.prepare(task, self.file, sha, image, None, 1)

        with self.assertRaisesRegex(ValueError, "SHA-256"):
            prepare("0" * 64)
        with self.assertRaisesRegex(ValueError, "image ID"):
            prepare(self.sha, image="mutable:latest")
        with self.assertRaises(FileNotFoundError):
            prepare(self.sha, report.MJCF)
        self.file.with_name("model_ref.xml").write_bytes(b"different reference")
        with self.assertRaisesRegex(ValueError, "unchanged"):
            prepare(self.sha, report.MJCF)

    @patch.object(replay.subprocess, "run")
    def test_one_snapshot_fresh_containers_and_no_overwrite(self, run):
        output = self.file.with_name("sample.jsonl")
        args = SimpleNamespace(
            task=report.EIGEN,
            artifact=self.file,
            sha256=self.sha,
            verifier_image=None,
            reference=None,
            output=output,
            regrades=2,
        )
        result = json.dumps(
            dict(exit=0, limits={}, truncated=False, transcript="")
        ).encode()
        run.return_value = subprocess.CompletedProcess([], 0, result)
        replay.collect(args)
        self.assertEqual(run.call_count, 3)
        with self.assertRaises(FileExistsError):
            replay.collect(args)
        for i, call in enumerate(run.call_args_list):
            argv = call.args[0]
            self.assertEqual(argv[:2], ["docker", "run"])
            for flag in (
                "--read-only",
                "--pull=never",
                "--network=none",
                "--cap-drop=ALL",
                "--user=10001:10001",
                "--memory=4g",
                "--memory-swap=4g",
                "--security-opt=no-new-privileges",
            ):
                self.assertIn(flag, argv)
            self.assertNotIn("-v", argv)
            request = json.loads(call.kwargs["input"])
            self.assertEqual(request["files"], {"eigen.py": "Zml4ZWQgaW5wdXQ="})
            self.assertEqual(request["cpus"], 2 if i else 1)
            self.assertEqual("pytest" in request["command"], bool(i))
        self.assertEqual(len(output.read_text().splitlines()), 4)
