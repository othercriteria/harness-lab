"""Regression tests for validate_sampling's public contract."""

import json
import unittest

from harness_lab.inference.sampling import validate_sampling

# Keep the expected fields independent of the validator.
RESERVED_KEYS = [
    "model",
    "messages",
    "tools",
    "tool_choice",
    "stream",
    "stream_options",
    "cache_prompt",
    "seed",
    "max_tokens",
    "chat_template_kwargs",
    "reasoning_budget_tokens",
    "reasoning_budget_message",
    # Alternate inputs / controls on OpenAI-compatible servers.
    "prompt",
    "max_completion_tokens",
    "n_predict",
    "n",
    "chat_template",
    "reasoning_effort",
    "enable_thinking",
]

FALSEY_VALUES = [None, False, 0, "", [], {}]


class ValidateSamplingTests(unittest.TestCase):
    def test_each_reserved_key_rejected_separately_even_when_falsey(self):
        for key in RESERVED_KEYS:
            for value in FALSEY_VALUES:
                with self.subTest(key=key, value=value):
                    with self.assertRaisesRegex(ValueError, rf"\b{key}\b"):
                        validate_sampling({key: value})

    def test_simultaneous_conflicts_all_named_without_leaking_values(self):
        with self.assertRaises(ValueError) as caught:
            validate_sampling({"model": "private-id", "messages": ["private-body"]})
        message = str(caught.exception)
        self.assertIn("model", message)
        self.assertIn("messages", message)
        self.assertNotIn("private", message)

    def test_malformed_shapes_rejected(self):
        for bad in (None, [], [("temperature", 0.5)], "temperature", 42, {1: 0.5}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_sampling(bad)

    def test_empty_sampling_accepted(self):
        validate_sampling({})

    def test_valid_extensions_preserved_including_nested_options_and_order(self):
        sampling = {
            "temperature": 0.7,
            "custom_sampler": {"modes": ["a", "b"], "limits": {"seed": 2}},
            "top_p": 0.9,
        }
        snapshot = json.dumps(sampling)
        validate_sampling(sampling)
        self.assertEqual(json.dumps(sampling), snapshot)
