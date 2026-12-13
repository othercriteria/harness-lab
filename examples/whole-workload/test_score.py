import unittest

from score import score


class WorkloadScoreTests(unittest.TestCase):
    def test_full_workload_stops_at_last_required_verdict(self):
        episode = {
            "quotas": {"a": 2, "b": 1},
            "budget_s": 10,
            "observed_s": 10,
            "attempts": [
                {"task": task, "passed": passed, "verdict_s": index}
                for index, (task, passed) in enumerate(
                    [("a", False), ("b", True), ("b", True), ("a", True), ("a", True)],
                    start=1,
                )
            ],
        }
        result = score(episode)
        self.assertEqual(result["time_to_quota_s"], 5)
        self.assertEqual(result["deficits"], {"a": 0, "b": 0})

    def test_failing_and_late_verdicts_leave_deficit(self):
        episode = {
            "quotas": {"a": 1, "b": 1},
            "budget_s": 10,
            "observed_s": 12,
            "attempts": [
                {"task": "b", "passed": False, "verdict_s": 2},
                {"task": "a", "passed": True, "verdict_s": 10},
                {"task": "b", "passed": True, "verdict_s": 12},
            ],
        }
        result = score(episode)
        self.assertIsNone(result["time_to_quota_s"])
        self.assertEqual(result["deficits"], {"a": 0, "b": 1})
        self.assertEqual(result["observed_s"], 12)
