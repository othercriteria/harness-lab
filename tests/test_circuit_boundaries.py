"""Synthetic networks only. Real submissions stay in the isolated verifier."""

import unittest
from importlib import import_module

bounds = import_module("examples.harbor-terminus.circuit_boundaries")


class CircuitBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.wires = [f"out{i} = out{i}" for i in range(32)]

    def test_columns_keep_case_order_across_byte_boundaries(self):
        inputs = [0, 1, 2, 3, 4, 5, 0xFFFFFFFF, 0x80000000, 9]
        expected = inputs.copy()
        expected[0] ^= 7
        expected[8] ^= 1 << 31
        gates = bounds.parse("\n".join(self.wires))
        self.assertEqual(bounds.check_batch(gates, inputs, expected), (1, 257))

    def test_ordered_sweep_and_bounded_complement(self):
        # First output reads a later gate. The next two depend on earlier
        # gates in the current sweep. Unused bits in a column stay clear.
        inputs = list(range(8))
        output = [
            "out32 = out35",
            "out33 = ~out32",
            "out34 = out33 ^ out1",
            "out35 = out0 & out2",
            "out36 = out0 | out2",
            "out37 = 1",
        ]
        gates = bounds.parse(
            "\n".join(self.wires + output + [f"out{i} = 0" for i in range(38, 64)])
        )
        expected = [38, 54, 34, 50, 54, 57, 50, 61]
        self.assertEqual(bounds.check_batch(gates, inputs, expected), (3, 0))

    def test_oscillation_is_inconclusive_even_for_stable_output(self):
        gates = bounds.parse(
            "\n".join(
                self.wires + ["out32 = ~out32"] + [f"out{i} = 0" for i in range(33, 65)]
            )
        )
        self.assertEqual(bounds.check_batch(gates, [0], [0]), (None, None))

    def test_malformed_networks_are_not_scored(self):
        for line in ("out32 = out33", "out33 = 1", "out32 = ~out0 | out1", "out32 = 2"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                bounds.parse("\n".join(self.wires + [line]))
