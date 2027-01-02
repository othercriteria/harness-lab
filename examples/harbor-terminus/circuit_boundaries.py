"""Supplemental fixed-point check for circuit-fibsqrt. Run inside the verifier.

Each bit position in a Python integer represents one independent input.
Sweep gates in ascending order, so lower-numbered wires are already updated.
Only report comparisons for groups whose entire state stopped changing.
This does not emulate the simulator's bounded event queues or replace its grade.
"""

import json
import math
import operator
import re
from pathlib import Path

BATCH = 4096
MAX_SWEEPS = 128
BINARY = {"&": operator.and_, "|": operator.or_, "^": operator.xor}
LINE = re.compile(r"out(\d+)\s*=\s*(?:([01])|(~?)out(\d+)(?:\s*([&|^])\s*out(\d+))?)")


def parse(text):
    rows = text.splitlines()
    if not 32 <= len(rows) < 32000:
        raise ValueError("unexpected number of gates")
    gates = []
    for index, row in enumerate(rows):
        match = LINE.fullmatch(row.strip())
        if not match or int(match[1]) != index:
            raise ValueError(f"unsupported gate on line {index + 1}")
        _, const, invert, left, op, right = match.groups()
        if const is not None:
            # Two extra constant wires live after all real gates.
            gates.append((operator.or_, len(rows) + int(const), len(rows)))
            continue
        if invert and op:
            raise ValueError("unsupported compound gate")
        if any(int(i) >= len(rows) for i in (left, right) if i is not None):
            raise ValueError("out-of-range source")
        if op:
            gates.append((BINARY[op], int(left), int(right)))
        else:
            gates.append((operator.xor, int(left), len(rows) + bool(invert)))
    return gates


def column(values, bit):
    packed = bytearray((len(values) + 7) // 8)
    for i, value in enumerate(values):
        packed[i // 8] |= ((value >> bit) & 1) << (i % 8)
    return int.from_bytes(packed, "little")


def check_batch(gates, inputs, expected):
    state = [0] * len(gates) + [0, (1 << len(inputs)) - 1]
    state[:32] = [column(inputs, bit) for bit in range(32)]
    for sweep in range(1, MAX_SWEEPS + 1):
        previous = state.copy()
        for i, (op, left, right) in enumerate(gates):
            state[i] = op(state[left], state[right])
        if previous == state:
            mismatch = 0
            for bit, actual in enumerate(state[-34:-2]):
                mismatch |= actual ^ column(expected, bit)
            return sweep, mismatch
    return None, None


def main():
    gates = parse(Path("gates.txt").read_text())
    fib = [0, 1]
    for _ in range(2, 65536):
        fib.append((fib[-2] + fib[-1]) & 0xFFFFFFFF)
    # Every nonempty interval has two distinct endpoints except [0, 0].
    inputs = sorted({n for k in range(65536) for n in (k * k, (k + 1) ** 2 - 1)})
    unmatched = unresolved = max_sweeps = 0
    first = None
    for i in range(0, len(inputs), BATCH):
        batch = inputs[i : i + BATCH]
        sweeps, mask = check_batch(gates, batch, [fib[math.isqrt(n)] for n in batch])
        if sweeps is None:
            unresolved += len(batch)
            continue
        max_sweeps = max(max_sweeps, sweeps)
        unmatched += mask.bit_count()
        if mask and first is None:
            first = batch[(mask & -mask).bit_length() - 1]
    print(
        json.dumps(
            dict(
                inputs=len(inputs),
                unmatched=unmatched,
                first_mismatch=first,
                unresolved=unresolved,
                max_converged_sweeps=max_sweeps,
            )
        )
    )


if __name__ == "__main__":
    main()
