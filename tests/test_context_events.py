import copy
import unittest

from harness_lab.observatory.context_events import project, reset_counts


class ProjectTests(unittest.TestCase):
    def test_normal_checkpoint(self):
        receipt = {"status": "requested", "trigger": "budget"}
        event = project("context-checkpoint-request-1.json", 42.5, receipt)
        self.assertEqual(
            event,
            {
                "id": "context-checkpoint-request-1",
                "at": 42.5,
                "kind": "context",
                "phase": "checkpoint",
                "state": "checkpoint requested",
                "reason": "budget",
                "lifecycle": receipt,
                "artifact": "context-checkpoint-request-1.json",
            },
        )

    def test_repair_request(self):
        event = project(
            "context-checkpoint-repair-request-2.json", 1, {"status": "requested"}
        )
        self.assertEqual(event["state"], "checkpoint repair requested")
        self.assertEqual(event["phase"], "checkpoint")

    def test_scope_return_is_not_claimed_restored(self):
        event = project("scope-return-s0001.json", 7, {"reason": "done"})
        self.assertEqual(event["state"], "scope returned / return remains unverified")
        self.assertEqual(event["phase"], "scope")
        self.assertEqual(event["reason"], "done")

    def test_continuation_and_rejected(self):
        event = project("continuation.json", 1, {"case": "c", "arm": "a"})
        self.assertEqual(event["state"], "sealed continuation / retained workspace")
        self.assertEqual(event["reason"], "c · a view")
        event = project("scope-entry-rejected-001.json", 1, {"reason": "no"})
        self.assertEqual(event["state"], "scope entry rejected")

    def test_malformed_status_reports_unknown(self):
        for status in (123, None, True, ["requested"], {"status": "requested"}):
            with self.subTest(status=status):
                event = project(
                    "context-checkpoint-request-1.json", 1, {"status": status}
                )
                self.assertEqual(event["state"], "unknown")

    def test_reset_absent_or_null_checkpoint_is_no_summary(self):
        for receipt in (
            {"status": "applied"},
            {"status": "applied", "summary_checkpoint": None},
        ):
            with self.subTest(receipt=receipt):
                event = project("fresh-context-reset-1.json", 1, receipt)
                self.assertEqual(event["state"], "context reset / no summary")
                self.assertEqual(event["phase"], "reset")

    def test_reset_retained_and_fallback(self):
        event = project(
            "fresh-context-reset-1.json",
            1,
            {"status": "applied", "summary_checkpoint": {"status": "retained"}},
        )
        self.assertEqual(
            event["state"], "context reset / summary retained (unverified)"
        )
        event = project(
            "fresh-context-reset-1.json",
            1,
            {
                "status": "applied",
                "summary_checkpoint": {"status": "fallback_without_summary"},
            },
        )
        self.assertEqual(event["state"], "context reset / no summary")

    def test_reset_malformed_checkpoint_is_unknown(self):
        for checkpoint in (
            "retained",
            ["retained"],
            42,
            {},
            {"status": None},
            {"status": 123},
            {"status": ["retained"]},
            {"status": "other"},
        ):
            with self.subTest(checkpoint=checkpoint):
                receipt = {"status": "applied", "summary_checkpoint": checkpoint}
                event = project("fresh-context-reset-1.json", 1, receipt)
                self.assertEqual(
                    event["state"], "context reset / summary status unknown"
                )

    def test_does_not_mutate_receipt(self):
        receipt = {"status": "applied", "summary_checkpoint": {"status": "retained"}}
        snapshot = copy.deepcopy(receipt)
        project("fresh-context-reset-1.json", 1, receipt)
        self.assertEqual(receipt, snapshot)


def _pair(before=100, after=30, digest="a" * 64):
    measurement = {
        "input_tokens_before_reset": before,
        "input_tokens_after_reset_and_notices": after,
        "rendered_tokens_reclaimed": before - after,
        "wire_sha256": digest,
    }
    return measurement, {"input_tokens_after": after, "wire_sha256": digest}


class ResetCountsTests(unittest.TestCase):
    def test_positive_zero_and_negative_reclaimed(self):
        cases = [
            ((100, 30), {"before": 100, "after": 30, "reclaimed": 70}),
            ((50, 50), {"before": 50, "after": 50, "reclaimed": 0}),
            ((30, 100), {"before": 30, "after": 100, "reclaimed": -70}),
            ((0, 0), {"before": 0, "after": 0, "reclaimed": 0}),
            ((2**53 - 1, 0), {"before": 2**53 - 1, "after": 0, "reclaimed": 2**53 - 1}),
        ]
        for (before, after), expected in cases:
            with self.subTest(before=before, after=after):
                measurement, context = _pair(before, after)
                self.assertEqual(reset_counts(measurement, context), expected)

    def test_extra_metadata_is_ignored_and_inputs_not_mutated(self):
        measurement, context = _pair(10, 4)
        measurement["extra"] = {"nested": [1]}
        context["extra"] = "ignored"
        snapshot = copy.deepcopy((measurement, context))
        self.assertEqual(
            reset_counts(measurement, context),
            {"before": 10, "after": 4, "reclaimed": 6},
        )
        self.assertEqual((measurement, context), snapshot)

    def test_inconsistent_after_digest_or_reclaimed(self):
        measurement, context = _pair(100, 30)
        context["input_tokens_after"] = 31
        self.assertIsNone(reset_counts(measurement, context))
        measurement, context = _pair(100, 30)
        context["wire_sha256"] = "b" * 64
        self.assertIsNone(reset_counts(measurement, context))
        measurement, context = _pair()
        measurement["rendered_tokens_reclaimed"] = 69
        self.assertIsNone(reset_counts(measurement, context))

    def test_malformed_counts_and_digests(self):
        for bad in (True, 1.0, "1", None, -1, 2**53, [1]):
            with self.subTest(value=bad):
                measurement, context = _pair(1, 0)
                for field in ("input_tokens_before_reset", "rendered_tokens_reclaimed"):
                    self.assertIsNone(
                        reset_counts(dict(measurement, **{field: bad}), context)
                    )
                measurement, context = _pair(2, 1)
                self.assertIsNone(
                    reset_counts(measurement, dict(context, input_tokens_after=bad))
                )
                self.assertIsNone(
                    reset_counts(
                        dict(measurement, input_tokens_after_reset_and_notices=bad),
                        context,
                    )
                )
        self.assertIsNone(reset_counts(*_pair(-1, 0)))
        self.assertIsNone(reset_counts(*_pair(2**53, 0)))
        for bad_digest in ("A" * 64, "g" * 64, "a" * 63, "a" * 65, "", 123, None, True):
            with self.subTest(digest=bad_digest):
                self.assertIsNone(reset_counts(*_pair(digest=bad_digest)))
        # Non-dict inputs and missing keys.
        self.assertIsNone(reset_counts(None, {}))
        self.assertIsNone(reset_counts({}, None))
        self.assertIsNone(reset_counts([], {}))
        measurement, context = _pair()
        del measurement["wire_sha256"]
        self.assertIsNone(reset_counts(measurement, context))
        measurement, context = _pair()
        del context["input_tokens_after"]
        self.assertIsNone(reset_counts(measurement, context))
