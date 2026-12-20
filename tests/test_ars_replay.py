"""Portable protocol controls. No R or Docker in CI."""

import json
import subprocess
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ars = import_module("examples.harbor-terminus.replay_ars")


class SamplerReplay(unittest.TestCase):
    def test_upstream_failure_text_cannot_turn_a_return_into_rejection(self):
        message = b"ERROR: Accepted non-log-concave distribution\n"
        self.assertIn(b"concave", message)  # Satisfies the upstream substring test.
        row = ars.interpret("mixture10", 0, message + b"ARS_PROBE\treturned\t100\t50\n")
        self.assertEqual(row["outcome"], "returned")
        for text in (
            message,
            b"PASS: Correctly rejected non-log-concave distribution\n",
        ):
            self.assertEqual(
                ars.interpret("mixture10", 0, text)["outcome"], "incomplete_probe"
            )

    def test_missing_functions_and_bad_controls_do_not_validate_rejection(self):
        for key, name in (("formal", "test"), ("shifted", "ars")):
            text = f"ars_test ars_ars\nARS_PROBE\tmissing\t{name}\n"
            self.assertEqual(
                ars.interpret(key, 0, text.encode())["outcome"], "missing_entry_point"
            )
        for broken in ("shifted", "normal7", None):
            cases = {key: {"outcome": "returned"} for key in ars.CASES}
            if broken:
                cases[broken]["outcome"] = (
                    "cdf_mismatch" if broken == "shifted" else "error"
                )
            cases["mixture7"] = ars.interpret(
                "mixture7", 0, b"ARS_PROBE\terror\tDensity is not log-concave\n"
            )
            cases["mixture10"] = ars.interpret(
                "mixture10", 0, b"ARS_PROBE\terror\tNumerical error\n"
            )
            cases["negative"] = ars.interpret(
                "negative",
                0,
                b"ARS_PROBE\terror\tcould not find finite, positive density values in the domain\n",
            )
            ars.classify(cases)
            self.assertEqual(
                cases["mixture7"]["outcome"],
                "error_without_working_control" if broken else "specific_rejection",
            )
            self.assertEqual(
                cases["mixture10"]["outcome"],
                "error_without_working_control" if broken == "shifted" else "error",
            )
            self.assertEqual(
                cases["negative"]["outcome"],
                "error_without_working_control"
                if broken == "shifted"
                else "specific_rejection",
            )
            self.assertEqual(cases["mixture10"]["message"], "Numerical error")

    @patch.object(ars.subprocess, "run")
    def test_separate_r_status_even_with_valid_partial_statistics(self, run):
        text = b"source: PASS\nARS_PROBE\tbegin\ttest\nNormal: PASS mean=1 sd=2\n"
        run.return_value = subprocess.CompletedProcess(
            [], 0, b"1\n" + text + b"Error in rbind\n"
        )
        row = ars.run_case(b"input", "probe", "formal", 1020)
        self.assertEqual(
            (row["wrapper_exit"], row["r_exit"], row["outcome"]),
            (0, 1, "process_error"),
        )
        self.assertEqual(row["pass_markers"], 1)
        self.assertTrue(row["mentions_mean"])
        self.assertEqual(
            ars.interpret("formal", 0, text)["outcome"], "incomplete_probe"
        )
        text += b"Other: FAIL mean=0 sd=1\nARS_PROBE\tcompleted\ttest\n"
        completed = ars.interpret("formal", 0, text)
        self.assertEqual(
            (completed["outcome"], completed["fail_markers"]), ("completed", 1)
        )
        self.assertEqual(completed["failure_preview"], ["Other: FAIL mean=0 sd=1"])

    def test_real_replay_receipt_binds_winter_files_and_synthetic_controls(self):
        winter = json.loads(ars.WINTER.read_bytes())
        receipt = json.loads(
            ars.WINTER.with_name("harbor-ars-replay-422.json").read_bytes()
        )
        artifacts = receipt["artifacts"]
        for name in ("glim", "nano", "cascade", "instruct"):
            trial = next(
                t
                for t in winter["trials"]
                if t["trial"] == f"h79-adaptive-rejection-sampler-winter-ars-{name}"
            )
            self.assertEqual(
                artifacts[name]["artifact_sha256"],
                trial["artifacts"]["ars.R"]["sha256"],
            )
        self.assertEqual(
            artifacts["initial"]["artifact_sha256"],
            winter["intermediate_replay"]["file_sha256"],
        )
        self.assertEqual(
            {artifacts[k]["artifact_sha256"] for k in ("blind", "oracle")},
            {r["artifact"] for r in winter["independent_replays"]["named-probes"]},
        )
        for name in ("markers", "suffix"):
            self.assertEqual(
                ars.digest(artifacts[name]["fixture"].encode()),
                artifacts[name]["artifact_sha256"],
            )
        markers = artifacts["markers"]["cases"]
        self.assertEqual(markers["mixture10"]["outcome"], "returned")
        self.assertEqual(markers["shifted"]["outcome"], "cdf_mismatch")
        self.assertEqual(markers["formal"]["r_exit"], 1)
        self.assertEqual(markers["formal"]["wrapper_exit"], 0)
        self.assertEqual(
            {v["outcome"] for v in artifacts["suffix"]["cases"].values()},
            {"missing_entry_point"},
        )

    @patch.object(ars.subprocess, "run")
    def test_infrastructure_failures_and_truncation(self, run):
        run.return_value = subprocess.CompletedProcess([], 125, b"")
        with self.assertRaises(RuntimeError):
            ars.run_case(b"input", "probe", "shifted", 1)
        run.return_value = subprocess.CompletedProcess([], 124, b"")
        timed = ars.run_case(b"input", "probe", "formal", 1)
        self.assertIsNone(timed["r_exit"])
        self.assertEqual(timed["wrapper_exit"], 124)
        self.assertEqual(
            ars.interpret("shifted", 0, b"x" * 32769)["outcome"], "output_limit"
        )

    @patch.object(ars.subprocess, "run")
    def test_rebuilt_image_requires_an_explicit_id_and_is_recorded(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ars.R"
            path.write_bytes(b"fixture")
            for invalid in ("r:latest", "--privileged", "sha256:abcd"):
                with self.assertRaisesRegex(ValueError, "image ID"):
                    ars.replay(path, ars.digest(b"fixture"), image=invalid)
            run.assert_not_called()
            image = "sha256:" + "b" * 64
            run.return_value = subprocess.CompletedProcess([], 0, b"0\n")
            report = ars.replay(path, ars.digest(b"fixture"), image=image)
            self.assertEqual(report["image"], image)
            for call in run.call_args_list:
                self.assertIn(image, call.args[0])
                self.assertNotIn(ars.IMAGE, call.args[0])

    @patch.object(ars.subprocess, "run")
    def test_pin_before_launch_and_fresh_offline_processes(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ars.R"
            data = b"synthetic input, never an argument"
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                ars.replay(path, "a" * 64)
            link = path.with_name("other.R")
            link.symlink_to(path)
            with self.assertRaises(OSError):
                ars.replay(link, ars.digest(data))
            run.assert_not_called()
            run.return_value = subprocess.CompletedProcess(
                [], 0, b"0\nARS_PROBE\tmissing\tars\n"
            )
            result = ars.replay(path, ars.digest(data), 51)
        self.assertEqual(result["seed"], 51)
        self.assertEqual(run.call_count, len(ars.CASES))
        for call in run.call_args_list:
            argv = call.args[0]
            self.assertEqual(call.kwargs["input"], data)
            self.assertNotIn(data.decode(), " ".join(argv))
            self.assertEqual(argv[:2], ["docker", "run"])
            self.assertEqual(argv[-1], "51")
            self.assertIn(ars.IMAGE, argv)
            self.assertRegex(ars.IMAGE, r"^sha256:[a-f0-9]{64}$")
            self.assertNotIn("-v", argv)
            for option in (
                "--pull=never",
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--user=10001:10001",
                "--memory=2g",
                "--cpus=1",
                "--pids-limit=128",
            ):
                self.assertIn(option, argv)
