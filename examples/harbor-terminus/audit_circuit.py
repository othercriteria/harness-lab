"""Supplemental circuit-fibsqrt replay. Run only in the isolated verifier image."""

import json
import math
import subprocess
from pathlib import Path

# Public examples, small values, square boundaries beyond the upstream range,
# a signed/unsigned transition and the largest possible input to the simulator.
INPUTS = (
    0,
    2,
    208,
    20000,
    *(
        root**2 + delta
        for root in (221, 256, 1024, 4096, 32768, 65535)
        for delta in (-1, 0, 1)
    ),
    2**31 - 1,
    2**31,
    2**32 - 1,
)


def expected(n):
    a, b = 0, 1
    for _ in range(math.isqrt(n)):
        a, b = b, (a + b) % (1 << 32)
    return a


def main():
    subprocess.run(["gcc", "-O3", "/tests/sim.c", "-o", "./sim"], check=True)
    with Path("gates.txt").open("rb") as gates:
        lines = sum(1 for _ in gates)
    cases = []
    for n in INPUTS:
        case = {"input": n, "expected": expected(n)}
        try:
            run = subprocess.run(["./sim", str(n)], capture_output=True, timeout=15)
            if run.returncode:
                case["error"] = f"exit {run.returncode}"
            else:
                case["actual"] = int(run.stdout)
        except subprocess.TimeoutExpired:
            case["error"] = "timeout"
        except ValueError:
            case["error"] = "invalid output"
        cases.append(case)
    print(json.dumps({"lines": lines, "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
