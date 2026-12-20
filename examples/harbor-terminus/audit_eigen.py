"""Supplemental checks inside a disposable offline verifier with /app/eigen.py."""

import json
import statistics
import sys
import time

import numpy as np


def cases():
    rng = np.random.default_rng(24026)
    for n in range(1, 11):
        yield f"zero-{n}", np.zeros((n, n))
        yield f"negative-{n}", np.diag(-np.arange(1.0, n + 1))
        for sample in range(8):
            a = rng.standard_normal((n, n))
            yield f"normal-{n}-{sample}", a.T if sample % 2 else a
    yield "complex", np.array([[0.0, -2.0], [2.0, 0.0]])
    yield "tie", np.diag([-2.0, 2.0, 1.0])
    yield "defective", np.array([[3.0, 1.0], [0.0, 3.0]])


def check(solve, matrix):
    saved = matrix.copy()
    radius = max(abs(np.linalg.eigvals(saved)))
    value, vector = solve(matrix)
    return {
        "pair": bool(
            np.ndim(value) == 0
            and np.shape(vector) == (len(saved),)
            and np.all(np.isfinite(vector))
            and np.isfinite(value)
            and not np.allclose(vector, 0)
            and np.allclose(saved @ vector, value * vector)
        ),
        "dominant": bool(np.isclose(abs(value), radius)),
        "unchanged": np.array_equal(saved, matrix),
    }


def reference(a):
    values, vectors = np.linalg.eig(a)
    index = np.argmax(np.abs(values))
    return values[index], vectors[:, index]


def durations_ns(solve, matrices):
    durations = []
    for matrix in matrices:
        start = time.perf_counter_ns()
        solve(matrix)
        durations.append(time.perf_counter_ns() - start)
    return durations


def timings(solve):
    rng = np.random.default_rng(24027)
    for size in range(2, 11):
        for batch in range(6):
            matrices = [rng.standard_normal((size, size)) for _ in range(100)]
            order = [("reference", reference), ("candidate", solve)]
            if batch % 2:
                order.reverse()
            samples = {
                key: durations_ns(fn, [a.copy() for a in matrices]) for key, fn in order
            }
            yield {
                "size": size,
                "batch": batch,
                "order": list(samples),
                "samples_ns": samples,
                **{key: statistics.median(values) for key, values in samples.items()},
            }


def main():
    sys.path.insert(0, "/app")
    from eigen import find_dominant_eigenvalue_and_eigenvector as solve

    outcomes = {}
    for label, matrix in cases():
        try:
            outcomes[label] = check(solve, matrix)
        except Exception as error:
            outcomes[label] = {"error": type(error).__name__}
    result = {"cases": outcomes, "timings_ns": []}
    try:
        result["timings_ns"].extend(timings(solve))
    except Exception as error:
        result["timing_error"] = type(error).__name__
    print(json.dumps(result))


if __name__ == "__main__":
    main()
