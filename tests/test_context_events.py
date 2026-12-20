import copy
import unittest

from harness_lab.observatory.context_events import project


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
