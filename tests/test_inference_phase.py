import types
import unittest

from harness_lab.inference import phase


def controller(trigger="first_submission", decision="applied", boundary=4):
    return types.SimpleNamespace(trigger=trigger, decision=decision, boundary=boundary)


def valid_limits(**overrides):
    limits = {
        "review_reasoning_only": True,
        "fresh_context": {"trigger": "first_submission", "continuation_mode": "review"},
        "structured_finalization": True,
        "reasoning_budget_tokens": 128,
        "reasoning_deadline": {
            "decode_tokens_per_second": 75,
            "reasoning_fraction": 0.75,
            "response_reserve_seconds": 15,
        },
    }
    limits.update(overrides)
    return limits


class ValidateTests(unittest.TestCase):
    def test_disabled_or_absent_flag_is_allowed(self):
        phase.validate({})
        phase.validate({"review_reasoning_only": False})

    def test_non_boolean_flag_rejected(self):
        for bad in (1, "yes", 0, None):
            with self.subTest(flag=bad), self.assertRaises(ValueError):
                phase.validate(valid_limits(review_reasoning_only=bad))

    def test_enabled_requires_first_submission_review(self):
        with self.assertRaises(ValueError):
            phase.validate(
                valid_limits(
                    fresh_context={"trigger": "other", "continuation_mode": "review"}
                )
            )
        with self.assertRaises(ValueError):
            phase.validate(
                valid_limits(
                    fresh_context={
                        "trigger": "first_submission",
                        "continuation_mode": "draft",
                    }
                )
            )
        with self.assertRaises(ValueError):
            phase.validate(valid_limits(fresh_context=None))
        with self.assertRaises(ValueError):
            phase.validate(valid_limits(fresh_context="first_submission"))

    def test_enabled_requires_structured_finalization_and_bounds(self):
        for key in (
            "structured_finalization",
            "reasoning_budget_tokens",
            "reasoning_deadline",
        ):
            limits = valid_limits()
            if key == "structured_finalization":
                limits[key] = False
            else:
                del limits[key]
            with self.assertRaises(ValueError, msg=key):
                phase.validate(limits)

    def test_enabled_valid_config_passes(self):
        phase.validate(valid_limits())


class SelectTests(unittest.TestCase):
    def test_none_controller_rejected(self):
        with self.assertRaises(ValueError):
            phase.select(None)

    def test_non_first_submission_trigger_rejected(self):
        with self.assertRaises(ValueError):
            phase.select(controller(trigger="other"))

    def test_applied_with_boundary_is_committed_review(self):
        info = phase.select(controller(decision="applied", boundary=4))
        self.assertEqual(info["phase"], "review")
        self.assertTrue(info["enable_thinking"])
        self.assertEqual(info["review_decision"], "applied")
        self.assertEqual(info["boundary_messages"], 4)

    def test_uncommitted_decisions_stay_in_draft(self):
        for decision in ("pending", "refused", "bypassed"):
            with self.subTest(decision=decision):
                info = phase.select(controller(decision=decision, boundary=None))
                self.assertEqual(info["phase"], "draft")
                self.assertFalse(info["enable_thinking"])
                self.assertEqual(info["review_decision"], decision)
                self.assertIsNone(info["boundary_messages"])

    def test_inconsistent_state_rejected(self):
        # Applied but no boundary.
        with self.assertRaises(ValueError):
            phase.select(controller(decision="applied", boundary=None))
        # Boundary present but decision not applied.
        with self.assertRaises(ValueError):
            phase.select(controller(decision="pending", boundary=4))


if __name__ == "__main__":
    unittest.main()
