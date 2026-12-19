import math
import unittest

from harness_lab.inference.reasoning_deadline import allocate, validate
from harness_lab.runtime.control import DeadlineExceeded

POLICY = {
    "decode_tokens_per_second": 100.0,
    "reasoning_fraction": 0.5,
    "response_reserve_seconds": 1.0,
}


class ValidateTests(unittest.TestCase):
    def test_wrong_fields_rejected(self):
        with self.assertRaises(ValueError):
            validate({"decode_tokens_per_second": 100.0, "reasoning_fraction": 0.5})
        with self.assertRaises(ValueError):
            validate({**POLICY, "extra": 1.0})
        with self.assertRaises(ValueError):
            validate(None)

    def test_non_numeric_rejected(self):
        for bad in ("100.0", None, True, [1.0]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate({**POLICY, "decode_tokens_per_second": bad})

    def test_non_finite_rejected(self):
        for bad in (math.inf, -math.inf, math.nan):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate({**POLICY, "reasoning_fraction": bad})

    def test_out_of_range_rejected(self):
        with self.assertRaises(ValueError):
            validate({**POLICY, "decode_tokens_per_second": 0})
        with self.assertRaises(ValueError):
            validate({**POLICY, "decode_tokens_per_second": 10001})
        with self.assertRaises(ValueError):
            validate({**POLICY, "reasoning_fraction": 0})
        with self.assertRaises(ValueError):
            validate({**POLICY, "reasoning_fraction": 1.5})
        with self.assertRaises(ValueError):
            validate({**POLICY, "response_reserve_seconds": -0.1})


class AllocateTests(unittest.TestCase):
    def test_full_budget_capped_by_configured_cap(self):
        # The time budget permits 450 tokens, well over the configured cap.
        policy = dict(POLICY)
        result = allocate(policy, 200, 110.0, 100.0)
        self.assertEqual(result["effective_reasoning_cap"], 200)
        self.assertEqual(result["remaining_agent_seconds"], 10.0)
        self.assertEqual(result["agent_deadline_monotonic"], 110.0)
        self.assertEqual(result["allocated_at_monotonic"], 100.0)
        self.assertEqual(result["configured_reasoning_cap"], 200)
        self.assertTrue(result["note"])
        policy["reasoning_fraction"] = 1.0
        self.assertEqual(result["policy"], POLICY)

    def test_fractional_tokens_after_reserve_are_rounded_down(self):
        # (1.375 - 1) * 100 * 0.5 = 18.75. Rounding to nearest would give 19.
        result = allocate(POLICY, 1000, 101.375, 100.0)
        self.assertEqual(result["effective_reasoning_cap"], 18)
        self.assertEqual(result["remaining_agent_seconds"], 1.375)

    def test_reserve_exceeds_remaining_caps_to_one(self):
        result = allocate(dict(POLICY), 1000, 100.5, 100.0)
        self.assertEqual(result["effective_reasoning_cap"], 1)
        self.assertEqual(result["remaining_agent_seconds"], 0.5)

    def test_expired_deadline_raises(self):
        with self.assertRaises(DeadlineExceeded):
            allocate(dict(POLICY), 100, 100.0, 100.0)
        with self.assertRaises(DeadlineExceeded):
            allocate(dict(POLICY), 100, 99.0, 100.0)

    def test_deadline_or_now_not_finite_rejected(self):
        for bad in (None, math.inf, -math.inf, math.nan):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allocate(dict(POLICY), 100, bad, 100.0)
        for bad in (math.inf, -math.inf, math.nan):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allocate(dict(POLICY), 100, 110.0, bad)

    def test_configured_cap_must_be_positive_int(self):
        for bad in (0, -1, 10.5, "10", None, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                allocate(dict(POLICY), bad, 110.0, 100.0)

    def test_allocate_rejects_incomplete_policy(self):
        with self.assertRaises(ValueError):
            allocate({"decode_tokens_per_second": 100.0}, 100, 110.0, 100.0)


if __name__ == "__main__":
    unittest.main()
