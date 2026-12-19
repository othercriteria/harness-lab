"""Focused portable tests for pure score/project helpers."""

import unittest

from harness_lab.observatory.workload import project, score


def attempt(**fields):
    return {
        "task": "t",
        "dispatch_offset_s": 0,
        "pilot_return_offset_s": 1,
        "verdict_s": 2,
        "passed": True,
        **fields,
    }


def episode(attempts, **fields):
    return {
        "name": "example",
        "clock": "s",
        "quotas": {"t": 1},
        "budget_s": 10,
        "observed_s": 5,
        "attempts": attempts,
        **fields,
    }


def projection(attempts, **fields):
    packet = {"episodes": [episode(attempts, **fields)]}
    return project(packet, lambda value: value.startswith("ok-"))["episodes"][0]


class ScoreTests(unittest.TestCase):
    def test_repeated_run_trial_identity_rejected(self):
        attempts = [
            attempt(run="ok-run", trial="ok-trial", verdict_s=2),
            attempt(run="ok-run", trial="ok-trial", verdict_s=3),
        ]
        with self.assertRaises(ValueError):
            score(episode(attempts, quotas={"t": 2}))

    def test_distinct_trials_same_run_accepted(self):
        attempts = [
            attempt(run="ok-run", trial="ok-t1", verdict_s=2),
            attempt(run="ok-run", trial="ok-t2", verdict_s=3),
        ]
        result = score(episode(attempts, quotas={"t": 2}))
        self.assertEqual(result["verdicts_in_budget_through_stop"], 2)
        self.assertEqual(result["accepted_toward_quota"], {"t": 2})
        self.assertEqual(result["time_to_quota_s"], 3)

    def test_inconsistent_phase_clocks_rejected(self):
        attempts = [attempt(dispatch_offset_s=2, pilot_return_offset_s=1, verdict_s=3)]
        with self.assertRaises(ValueError):
            score(episode(attempts))

    def test_pending_work_contributes_nothing(self):
        attempts = [{"task": "t", "dispatch_offset_s": 0}]
        result = score(episode(attempts))
        self.assertIsNone(result["time_to_quota_s"])
        self.assertEqual(result["verdicts_in_budget_through_stop"], 0)
        self.assertEqual(result["deficits"], {"t": 1})

    def test_success_exactly_at_deadline_counts(self):
        result = score(episode([attempt(verdict_s=10)], observed_s=12))
        self.assertEqual(result["time_to_quota_s"], 10)
        self.assertEqual(result["accepted_toward_quota"], {"t": 1})


class ProjectTests(unittest.TestCase):
    def test_completed_quota_then_more_verdicts(self):
        result = projection([attempt(), attempt(verdict_s=3, passed=False)])
        self.assertEqual(result["time_to_quota_s"], 2)
        self.assertEqual(result["verdicts_in_budget_through_stop"], 1)
        self.assertEqual(result["accepted_toward_quota"], {"t": 1})
        self.assertEqual(result["deficits"], {"t": 0})
        self.assertEqual(result["state"], "quotas filled")
        self.assertEqual(
            [row["state"] for row in result["attempts"]], ["accepted", "rejected"]
        )

    def test_late_acceptance_visible_without_credit(self):
        result = projection([attempt(verdict_s=12)], observed_s=12)
        self.assertEqual(result["state"], "budget expired")
        self.assertEqual(result["attempts"][0]["state"], "accepted after deadline")
        self.assertIsNone(result["time_to_quota_s"])
        self.assertEqual(result["verdicts_in_budget_through_stop"], 0)
        self.assertEqual(result["accepted_toward_quota"], {"t": 0})
        self.assertEqual(result["deficits"], {"t": 1})

    def test_pending_work_states(self):
        pending = {"task": "t", "dispatch_offset_s": 0}
        dispatched = projection([pending])
        self.assertEqual(dispatched["attempts"][0]["state"], "dispatched")
        self.assertEqual(dispatched["state"], "running")
        awaiting = projection([{**pending, "pilot_return_offset_s": 1}])
        self.assertEqual(awaiting["attempts"][0]["state"], "awaiting review")
        self.assertEqual(awaiting["state"], "awaiting review")
        self.assertEqual(awaiting["verdicts_in_budget_through_stop"], 0)

    def test_queued_state(self):
        self.assertEqual(projection([])["state"], "queued")

    def test_invalid_run_and_trial_ids_rejected(self):
        with self.assertRaises(ValueError):
            projection([attempt(run="bad", trial="ok-t")])
        with self.assertRaises(ValueError):
            projection([attempt(run="ok-r", trial="bad")])

    def test_completion_receipt_with_unfilled_quotas_rejected(self):
        with self.assertRaises(ValueError):
            projection([attempt(passed=False)], stop_reason="all_quotas_filled")

    def test_rejected_review_reason_surfaced(self):
        attempts = [
            attempt(
                passed=False,
                review={
                    "full_acceptance": False,
                    "raw_summary_sha256": "abc",
                    "rationale": "nope",
                },
                raw_summary_sha256="abc",
            )
        ]
        row = projection(attempts)["attempts"][0]
        self.assertEqual(row["state"], "rejected")
        self.assertEqual(row["review_reason"], "nope")


if __name__ == "__main__":
    unittest.main()
