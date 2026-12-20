"""Compatibility of the shared JSON decoder before tool-specific checks."""

import json
import math
import unittest

from harness_lab import strict_json


class LoadArgumentsTests(unittest.TestCase):
    def test_overflow_rejected_at_any_depth(self):
        for raw in ("1e999", b'{"a": [1e999]}', bytearray(b"[[[-1e999]]]")):
            with (
                self.subTest(raw=raw),
                self.assertRaisesRegex(ValueError, "^Nonfinite JSON number$") as error,
            ):
                strict_json.loads(raw)
            self.assertIs(type(error.exception), ValueError)

    def test_finite_values_keep_types_order_and_signed_zero(self):
        raw = b'{"z": [1, 1.0, -0.0, -1e-999], "a": 1.7976931348623157e308}'
        obj = strict_json.loads(raw)
        self.assertEqual(list(obj), ["z", "a"])
        integer, real, zero, underflow = obj["z"]
        self.assertIs(type(integer), int)
        self.assertIs(type(real), float)
        self.assertEqual((integer, real), (1, 1.0))
        for value in (zero, underflow):
            self.assertEqual(value, 0.0)
            self.assertEqual(math.copysign(1, value), -1)
        self.assertEqual(obj["a"], 1.7976931348623157e308)
        self.assertEqual(strict_json.loads('["1e400"]'), ["1e400"])
        self.assertEqual(strict_json.loads(bytearray(b"[1, 2]")), [1, 2])

    def test_no_extra_recursion_limit_on_decoded_arrays(self):
        # The native decoder can go deeper than a recursive Python walk.
        depth = 1024
        raw = "[" * depth + "1.0" + "]" * depth
        try:
            json.loads(raw)
        except RecursionError:
            # Preserve a lower limit on runtimes that already reject this.
            with self.assertRaises(RecursionError):
                strict_json.loads(raw)
        else:
            value = strict_json.loads(raw)
            for _ in range(depth):
                (value,) = value
            self.assertEqual(value, 1.0)

    def test_existing_rejections_take_precedence_over_overflow(self):
        for raw, message in (
            ('{"a": 1e999, "a": 2}', "Duplicate JSON field"),
            ("[1e999, NaN]", "Nonfinite JSON constant"),
            ("Infinity", "Nonfinite JSON constant"),
            ("-Infinity", "Nonfinite JSON constant"),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as error:
                strict_json.loads(raw)
            self.assertIs(type(error.exception), ValueError)
            self.assertEqual(str(error.exception), message)

    def test_extra_data_wins_over_overflow(self):
        raw = "1e999 garbage"
        with self.assertRaises(json.JSONDecodeError) as expected:
            json.loads(raw)
        with self.assertRaises(json.JSONDecodeError) as actual:
            strict_json.loads(raw)
        self.assertEqual(str(actual.exception), str(expected.exception))


if __name__ == "__main__":
    unittest.main()
