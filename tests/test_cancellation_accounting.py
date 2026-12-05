import time
import unittest
from unittest.mock import patch

from harness_lab.inference import cancellation
from harness_lab.runtime.control import DeadlineExceeded


class CancellationAccountingTests(unittest.TestCase):
    owner = {"port": 32100, "identity": {"pid": 99}, "listener_inodes": ["321"]}

    def setUp(self):
        self.deadline = time.monotonic() + 1
        self.start = self.sample(10, 1)
        self.before = {"ok": True, "sample": self.start}

    def sample(self, total, when, *, processing=0, deferred=0, epoch="123"):
        return dict(
            owner=self.owner,
            epoch=epoch,
            sample_monotonic=when,
            tokens_predicted_total=total,
            requests_processing=processing,
            requests_deferred=deferred,
        )

    def run_reconcile(self, samples, *, cap=50, evidence=21, before=None):
        with patch.object(cancellation, "_sample", side_effect=samples):
            return cancellation.reconcile_cancellation(
                "http://127.0.0.1:32100",
                self.owner,
                self.before if before is None else before,
                cap=cap,
                reasoning_bytes=evidence,
                deadline=self.deadline,
            )

    def test_wait_for_atomic_idle_and_bound_concurrent_traffic(self):
        r = self.run_reconcile(
            [
                self.sample(10, 2, processing=1),
                self.sample(32, 3, deferred=1),
                self.sample(42, 4),
            ]
        )
        self.assertEqual(
            (r["charge"], r["basis"], r["usage_exact"]),
            (32, "owned_metrics_upper_bound", False),
        )
        r = self.run_reconcile([self.sample(109, 2)])
        self.assertEqual((r["charge"], r["global_predicted_delta"]), (50, 99))

    def test_inconclusive_inputs_retain_the_full_reservation(self):
        for after in [
            self.sample(10, 2),
            self.sample(8, 2),
            self.sample(13, 2, epoch="9"),
            self.sample(15, 1),
            TimeoutError("delayed"),
        ]:
            with self.subTest(after=after):
                r = self.run_reconcile([after])
                self.assertEqual((r["charge"], r["basis"]), (50, "full_reservation"))
        for before, evidence in [({"ok": False}, 42), (self.before, 0)]:
            r = self.run_reconcile([], before=before, evidence=evidence)
            self.assertEqual(r["charge"], 50)

    def test_baseline_failure_and_outer_deadline(self):
        for case in [
            self.sample(10, 1, processing=1),
            self.sample(10, 1, deferred=1),
            OSError(),
        ]:
            with patch.object(cancellation, "_sample", side_effect=[case]):
                self.assertFalse(
                    cancellation.begin_accounting(
                        "", self.owner, deadline=self.deadline
                    )["ok"]
                )
        with self.assertRaises(DeadlineExceeded):
            self.run_reconcile([DeadlineExceeded()])

    def test_fail_closed_on_overflow_precision_duplicate_missing_or_negative(self):
        body = b"llamacpp:tokens_predicted_total 999999\nllamacpp:requests_processing 0\nllamacpp:requests_deferred 0\n"
        self.assertEqual(cancellation._counters(body)["tokens_predicted_total"], 999999)
        for invalid in [
            body.replace(b"999999", v)
            for v in [b"1e+06", b"1000000", b"-1", b"nan", b"42.0"]
        ]:
            with self.assertRaises(ValueError):
                cancellation._counters(invalid)
        for extra in [body + body, body.splitlines()[0]]:
            with self.assertRaises(ValueError):
                cancellation._counters(extra)

    def test_owner_or_port_mismatch_fails_before_network(self):
        wrong = "http://127.0.0.1:1"
        self.assertFalse(
            cancellation.begin_accounting(wrong, self.owner, deadline=self.deadline)[
                "ok"
            ]
        )
        with patch.object(cancellation, "owned_listener", return_value=False):
            result = cancellation.begin_accounting(
                "http://127.0.0.1:32100", self.owner, deadline=self.deadline
            )
            self.assertFalse(result["ok"])
