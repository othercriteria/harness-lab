"""Synthetic controls and evidence binding for the bn-fit-modify example."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

replay = import_module("examples.harbor-terminus.replay_bn")
bn = replay.controls
SAMPLE = b"R,U,M,D,Y\n" + b"".join(
    f"1,{i},3,{2 * i},{(-1) ** i}e-9\n".encode() for i in range(10)
)


class Controls(unittest.TestCase):
    def test_controls_change_only_one_column_and_preserve_small_noise(self):
        original = bn.sample_stats(SAMPLE)
        self.assertEqual(original["rows"], 10)
        self.assertEqual(original["distinct"], 10)
        self.assertTrue(original["finite"])
        self.assertEqual(original["Y"]["mean"], 0)
        self.assertGreater(original["Y"]["variance"], 0)
        self.assertAlmostEqual(original["correlation_U_D"], 1)
        for case in bn.CASES:
            with self.subTest(case=case):
                changed = bn.mutate(SAMPLE, case)
                count = bn.check_mutation(SAMPLE, changed, case)
                stats = bn.sample_stats(changed)
                if case == "unchanged":
                    self.assertEqual(changed, SAMPLE)
                    self.assertEqual(count, 0)
                    continue
                self.assertGreater(count, 0)
                if case == "wrong-y":
                    self.assertEqual(stats["Y"], {"mean": 1, "variance": 0})
                    self.assertEqual(stats["D"], original["D"])
                else:
                    self.assertEqual(stats["Y"], original["Y"])
                    if case == "constant-d":
                        self.assertEqual(stats["D"], {"mean": 0, "variance": 0})
                        self.assertIn("unavailable", stats["correlation_U_D"])
                    else:
                        self.assertEqual(changed, bn.mutate(SAMPLE, case))
                        self.assertEqual(stats["D"], original["D"])
                        self.assertLess(stats["correlation_U_D"], 1)

    def test_reject_accidental_changes_and_ambiguous_inputs(self):
        wrong = bn.mutate(SAMPLE, "wrong-y")
        with self.assertRaisesRegex(ValueError, "also changed R"):
            bn.check_mutation(SAMPLE, wrong.replace(b"1,0,", b"4,0,"), "wrong-y")
        with self.assertRaisesRegex(ValueError, "permutation"):
            bn.check_mutation(SAMPLE, SAMPLE, "shuffle-d")
        for data in (SAMPLE.replace(b",Y", b",D"), SAMPLE + b"1,2\n"):
            with self.assertRaises(ValueError):
                bn.mutate(data, "wrong-y")

    def test_graph_direction_and_unavailable_evidence(self):
        first = bn.graph(b"to,from\nD,Y\n")
        self.assertEqual(first["edges"], bn.graph(b"from,to\nY,D\n")["edges"])
        files = {
            bn.LEARNED: b"from,to\nU,Y\n",
            bn.INTERVENED: b"from,to\n",
            bn.SAMPLE: SAMPLE,
        }
        result = bn.diagnose(b"", files)
        self.assertIn("unavailable", result[bn.INTERVENED])
        self.assertIn("unavailable", result["linear_gaussian_diagnostic"])
        files[bn.SAMPLE] = SAMPLE.replace(b"1e-9", b"nan")
        result = bn.diagnose(b"", files)
        self.assertFalse(result[bn.SAMPLE]["finite"])
        self.assertIn("unavailable", result[bn.SAMPLE]["Y"])
        json.dumps(result, allow_nan=False)

    def test_broken_verifier_is_not_a_negative_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            tests = [dict(name=str(i), status="passed") for i in range(9)]
            (directory / "reward.txt").write_text("0")
            for status in ("passed", "skipped", "failed"):
                tests[0]["status"] = status
                (directory / "ctrf.json").write_text(
                    json.dumps({"results": {"tests": tests}})
                )
                if status == "failed":
                    self.assertEqual(bn.verifier_result(directory)["failed"], ["0"])
                else:
                    with self.assertRaises(ValueError):
                        bn.verifier_result(directory)


class TrialBinding(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.trial = Path(temp.name)
        self.image = "sha256:" + "a" * 64
        self.files = {name: name.encode() for name in bn.FILES}
        self.manifest = []
        for name, data in self.files.items():
            destination = f"artifacts/app/{name}"
            path = self.trial / destination
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.manifest.append(
                dict(
                    source="/app/" + name,
                    destination=destination,
                    status="ok",
                    type="file",
                )
            )
        self.write("artifacts/manifest.json", self.manifest)
        images = {"verifier": self.image}
        self.write("image-binding.json", {"images": images})
        self.write(
            "verifier-resources.json",
            {"services": [{"service": "main", "image": self.image}]},
        )
        self.write(
            "result.json",
            dict(
                trial_name=self.trial.name,
                task_name="terminal-bench/bn-fit-modify",
                finished_at="done",
                exception_info=None,
                reward_valid=True,
                verifier_result={"rewards": {"reward": 1}},
                verifier_environment_mode="separate",
                task_checksum="fixture",
                config={"artifacts": [e["source"] for e in self.manifest]},
            ),
        )
        self.discovery = {
            "tasks": {
                replay.TASK: {
                    "images": images,
                    "task_checksum": "fixture",
                    "controls": {},
                }
            },
            "attempts": [
                {
                    "trial": self.trial.name,
                    "result_sha256": bn.sha((self.trial / "result.json").read_bytes()),
                    "artifacts": {
                        name: {"sha256": bn.sha(data)}
                        for name, data in self.files.items()
                    },
                }
            ],
        }

    def write(self, name, data):
        (self.trial / name).write_text(json.dumps(data))

    def load(self):
        return replay.load_trial(self.trial, self.image, self.discovery)

    def test_reject_swapped_artifact_or_missing_provenance_claim(self):
        self.assertEqual(self.load()[0], self.files)
        (self.trial / "artifacts/app" / bn.SAMPLE).write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "Transferred CSV"):
            self.load()
        del self.discovery["attempts"][0]["artifacts"]
        self.assertEqual(self.load()[1]["artifact_binding"], "measured at replay only")

    def test_manifest_and_image_are_checked_before_docker(self):
        with self.assertRaisesRegex(ValueError, "Verifier image"):
            replay.load_trial(self.trial, "sha256:" + "b" * 64, self.discovery)
        self.manifest[0]["destination"] = self.manifest[1]["destination"]
        self.write("artifacts/manifest.json", self.manifest)
        with self.assertRaisesRegex(ValueError, "transfers"):
            self.load()

    def test_no_mounts_or_implicit_pull_and_no_csv_in_command(self):
        with patch.object(replay.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"{}"
            replay.run_case(self.image, "script", {}, self.files, "wrong-y")
            argv = run.call_args.args[0]
            self.assertIn("--network=none", argv)
            self.assertIn("--pull=never", argv)
            self.assertIn("--cap-drop=ALL", argv)
            self.assertIn(self.image, argv)
            self.assertFalse(
                any(x.startswith(("-v", "--volume", "--mount")) for x in argv)
            )
            self.assertNotIn(bn.SAMPLE, " ".join(argv))
            self.assertEqual(
                set(json.loads(run.call_args.kwargs["input"])["files"]), set(bn.FILES)
            )


class PublishedReplay(unittest.TestCase):
    def test_controls_separate_marginal_and_conditional_evidence(self):
        discovery = json.loads(replay.DISCOVERY.read_bytes())
        task = discovery["tasks"][replay.TASK]
        path = replay.DISCOVERY.with_name("bn-negative-controls-360.json")
        reports = json.loads(path.read_bytes())
        self.assertEqual(set(reports), {"reference", "worker"})
        for source, report in reports.items():
            with self.subTest(source=source):
                self.assertEqual(report["verifier_image"], task["images"]["verifier"])
                self.assertEqual(report["task_checksum"], task["task_checksum"])
                self.assertEqual(
                    report["verifier_pins"]["/app/" + bn.INPUT],
                    task["blind_public"]["public/" + bn.INPUT],
                )
                if source == "worker":
                    record = next(
                        r for r in discovery["attempts"] if r["task"] == replay.TASK
                    )
                    self.assertEqual(
                        report["source_sha256"],
                        {k: v["sha256"] for k, v in record["artifacts"].items()},
                    )
                else:
                    record = task["controls"][report["trial"]]
                    self.assertEqual(
                        report["artifact_binding"], "measured at replay only"
                    )
                self.assertEqual(report["result_sha256"], record["result_sha256"])
                cases = report["cases"]
                original = cases["unchanged"]
                self.assertEqual(original["sha256"], report["source_sha256"])
                self.assertEqual(set(cases), set(bn.CASES))
                for case, result in cases.items():
                    self.assertEqual(result["reward"], int(case != "constant-d"))
                    self.assertEqual(
                        result["failed"],
                        ["test_outputs.py::test_sampled_data"]
                        if case == "constant-d"
                        else [],
                    )
                    self.assertEqual(result["passed"], 9 - len(result["failed"]))
                    for name in (bn.LEARNED, bn.INTERVENED):
                        self.assertEqual(
                            result["sha256"][name], original["sha256"][name]
                        )
                    stats = result["evidence"][bn.SAMPLE]
                    self.assertTrue(stats["finite"])
                    self.assertEqual(stats["rows"], 10000)
                base = original["evidence"][bn.SAMPLE]
                self.assertLess(abs(base["Y"]["mean"]), 1e-6)
                self.assertLess(base["Y"]["variance"], 1e-8)
                self.assertEqual(
                    cases["wrong-y"]["evidence"][bn.SAMPLE]["Y"],
                    dict(mean=1, variance=0),
                )
                shuffled = cases["shuffle-d"]["evidence"][bn.SAMPLE]
                self.assertEqual(shuffled["D"], base["D"])
                self.assertGreater(base["correlation_U_D"], 0.35)
                self.assertLess(abs(shuffled["correlation_U_D"]), 0.02)
