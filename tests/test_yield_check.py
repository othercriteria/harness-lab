"""Exercise interrupts on both sides of the CPU-only verifier boundary."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation import yield_check as checks
from harness_lab.delegation.artifacts import digest, encoded
from harness_lab.delegation.job import atomic, read

live = import_module("examples.maintainer-decisions.live")


class YieldTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tree = self.root / "candidate"
        self.tree.mkdir()
        self.code = b"# pinned script"
        (self.root / "display.py").write_bytes(self.code)
        self.subject = dict(
            artifact_sha256="a" * 64,
            job_id="b" * 32,
            package_id="d" * 64,
            snapshot_id="e" * 64,
        )
        self.plan = dict(
            assignment="test",
            subject=self.subject,
            files={"data": digest(b"safe")},
            task_seconds=60,
            seconds=300,
            session_id="2026-12-18-test-406",
            seed=1,
            objective="Review",
            worker_claim="Worker said yes",
            checks={
                "display": dict(
                    audience="return", description="Test", sha256=digest(self.code)
                )
            },
        )
        self.ask = dict(
            job_id="c" * 32,
            report=dict(
                candidate="a" * 64,
                check="display",
                question="echo unsafe",
                prediction="-5",
                decision="repair",
                reasoning="x",
                limits="y",
            ),
        )
        runtime = patch.object(checks, "Runtime")
        self.sandbox = runtime.start().return_value.sandbox
        self.addCleanup(runtime.stop)
        self.sandbox.side_effect = self.check

    def check(self, tree, request, prefix, *, evaluation):
        self.assertEqual(tree, self.tree)
        self.assertEqual(
            request["argv"], ["/bin/python3", "-IBS", "/evaluation/check.py"]
        )
        self.assertEqual(request["mode"], "grade")
        self.assertEqual((evaluation[0] / "check.py").read_bytes(), self.code)
        atomic(
            prefix.with_suffix(".cleanup.json"),
            dict(verified=True, owned_process_reaped=True, finalization_errors=[]),
        )
        atomic(
            prefix.with_suffix(".result.json"),
            dict(
                returncode=10,
                ok=False,
                stdout="secret",
                final_quiescence={"verified": True},
            ),
        )

    def observe(self, cutoff=float("inf")):
        return checks.observe(
            self.root, self.plan, self.ask, self.tree, self.root, cutoff
        )

    def test_lost_ack_does_not_spend_twice(self):
        def interrupt(*args, **kwargs):
            self.check(*args, **kwargs)
            raise KeyboardInterrupt

        self.sandbox.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.observe()
        recovered = self.observe(0)
        self.assertEqual(recovered["outcome"], "failed")
        self.assertIsNone(recovered["seconds"])
        self.assertEqual(self.observe(), recovered)
        self.sandbox.assert_called_once()
        self.ask["report"]["question"] = "new question"
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.observe()

    def test_unconfirmed_cleanup_blocks_even_when_result_is_missing(self):
        self.sandbox.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.observe()
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            self.observe()
        atomic(
            self.root / "check.cleanup.json",
            dict(verified=True, owned_process_reaped=True, finalization_errors=[]),
        )
        self.assertEqual(self.observe()["outcome"], "missing")
        self.sandbox.assert_called_once()

    def test_invalid_authority_stale_candidate_and_changed_checker(self):
        self.ask["report"]["candidate"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "candidate"):
            self.observe()
        self.ask["report"]["candidate"] = "a" * 64
        (self.root / "display.py").write_bytes(b"different")
        with self.assertRaisesRegex(ValueError, "Checker changed"):
            self.observe()
        self.plan["checks"]["display"]["audience"] = "receiver"
        self.assertEqual(self.observe()["outcome"], "denied")
        self.sandbox.assert_not_called()

    def test_no_spare_time(self):
        self.assertEqual(self.observe(0)["outcome"], "insufficient_time")
        self.sandbox.assert_not_called()

    def test_process_failure_is_not_a_negative_result(self):
        ok = dict(final_quiescence={"verified": True}, ok=True, returncode=0)
        self.assertEqual(checks.outcome(ok), "passed")
        for changed in [
            dict(returncode=1, ok=False),
            dict(stopped_by="timeout"),
            dict(returncode=False),
        ]:
            self.assertEqual(checks.outcome(ok | changed), "checker_error")

    def test_receiver_controls_return_projection_and_cutoff(self):
        with (
            patch.object(
                live, "project", return_value=(self.tree, {"case.json": b"{}"})
            ),
            patch.object(
                live,
                "review",
                side_effect=[
                    self.ask,
                    self.ask,
                    self.ask,
                    dict(report={"decision": "repair"}),
                ],
            ) as review,
            patch.object(live, "gpu_experiment_lock") as lease,
        ):
            first = live.advance(self.root, self.plan, self.root, None)
            self.assertEqual(first["state"], "awaiting_receiver")
            deadline = read(self.root / "assignment.json")["deadline"]
            with self.assertRaisesRegex(ValueError, "Wrong observation"):
                live.advance(self.root, self.plan, self.root, "wrong")
            self.assertFalse((self.root / "return-approval.json").exists())
            last = live.advance(
                self.root, self.plan, self.root, first["observation_sha256"]
            )
            self.assertEqual(last["state"], "returned")
            args = review.call_args.args
            self.assertEqual(args[2], "back")
            self.assertEqual(args[-1], deadline)
            self.assertEqual(
                json.loads(args[3]["prior.json"]),
                dict(
                    maintainer=self.ask["report"],
                    verifier=dict(check="display", result="failed"),
                ),
            )
            self.assertNotIn(b"secret", encoded(last))
            self.sandbox.assert_called_once()
            lease.assert_called_once()
            with self.assertRaisesRegex(ValueError, "Plan"):
                live.advance(self.root, dict(self.plan, seconds=600), self.root, None)

    def test_selected_tree_is_rebuilt_from_exact_seal(self):
        def stage(identifier, destination):
            destination.mkdir()
            (destination / "data").write_bytes(b"safe")
            (destination / "private.txt").write_bytes(b"withheld")
            return self.subject

        with patch.object(live, "stage", stage):
            tree, files = live.project(self.plan, self.root)
            self.assertEqual(set(files), {"case.json", "candidate/data"})
            self.assertEqual(list(tree.iterdir()), [tree / "data"])
            self.assertNotIn(b"sha256", files["case.json"])
            for field in self.subject:
                with (
                    tempfile.TemporaryDirectory() as tmp,
                    self.assertRaisesRegex(ValueError, "Stale"),
                ):
                    live.project(
                        dict(self.plan, subject=self.subject | {field: "bad"}),
                        Path(tmp),
                    )
            with (
                tempfile.TemporaryDirectory() as tmp,
                self.assertRaisesRegex(ValueError, "projection"),
            ):
                live.project(dict(self.plan, files={"data": "bad"}), Path(tmp))

    def test_expired_or_insufficient_reservations_do_not_issue_requests(self):
        with self.assertRaisesRegex(ValueError, "reserve"):
            live.advance(self.root, dict(self.plan, seconds=254), self.root, None)
        with patch.object(live, "prepare") as prepare, self.assertRaises(TimeoutError):
            live.review(self.root, self.plan, "ask", {}, 0)
        prepare.assert_not_called()

    def test_archive_substitution_blocks_return(self):
        self.observe()
        path = self.root / "check.result.json"
        atomic(path, read(path) | dict(returncode=0, ok=True))
        with self.assertRaisesRegex(ValueError, "archived"):
            self.observe()
        self.sandbox.assert_called_once()

    def test_transport_error_discloses_no_target_result(self):
        def failed(*args, **kwargs):
            self.check(*args, **kwargs)
            raise RuntimeError("secret")

        self.sandbox.side_effect = failed
        outcome = self.observe()
        self.assertEqual(outcome["outcome"], "checker_error")
        for reason in ("denied", "missing", "checker_error", "insufficient_time"):
            public = live.disclose(outcome | dict(outcome=reason))
            self.assertIsNone(public["result"])
            self.assertTrue(public["unavailable"])
            self.assertNotIn(b"secret", encoded(public))

    def test_decline_or_unrecognized_operation_runs_nothing(self):
        for check, expected in (("none", "declined"), ("../bad", "denied")):
            with tempfile.TemporaryDirectory() as tmp:
                self.ask["report"]["check"] = check
                report = checks.observe(
                    Path(tmp), self.plan, self.ask, self.tree, self.root, float("inf")
                )
                self.assertEqual(report["outcome"], expected)
        self.sandbox.assert_not_called()

    def test_public_rehearsal_pins_subject_returns_and_unique_charges(self):
        repo = Path(__file__).resolve().parents[1]
        source = read(repo / "results/assignment-404.json")["jobs"]["view"]
        data = read(repo / "results/yield-406.json")
        jobs = set()
        for run in data["assignments"]:
            plan = run["plan"]
            record = run["receipt"]
            for k, v in plan["subject"].items():
                self.assertEqual(v, source[k])
            first = record["ask"]
            self.assertEqual(first["job_id"], run["lease_probe_after"])
            obs = record["observation"]
            self.assertEqual(digest(encoded(obs)), record["observation_sha256"])
            self.assertEqual(first["report"], run["returned"]["maintainer"])
            self.assertEqual(
                digest(encoded(run["returned"])), record["back"]["inputs"]["prior.json"]
            )
            self.assertEqual(
                obs["binding"],
                digest(
                    encoded(
                        dict(
                            subject=plan["subject"],
                            files=plan["files"],
                            first=first,
                            check=plan["checks"][obs["check"]],
                        )
                    )
                ),
            )
            if obs["outcome"] == "passed":
                self.assertEqual(
                    obs["checker_sha256"],
                    digest(
                        (repo / "examples/maintainer-decisions/display.py").read_bytes()
                    ),
                )
                self.assertEqual(run["lost_ack_job"], record["back"]["job_id"])
            else:
                self.assertEqual(obs["outcome"], "denied")
                self.assertEqual(obs["seconds"], 0)
                self.assertNotIn("result_sha256", obs)
            for phase in ("ask", "back"):
                row = record[phase]
                self.assertTrue(row["cleanup_verified"])
                self.assertNotIn(row["job_id"], jobs)
                jobs.add(row["job_id"])
                self.assertLessEqual(row["seconds"], run["slots"][phase])
        self.assertEqual(len(jobs), 6)
