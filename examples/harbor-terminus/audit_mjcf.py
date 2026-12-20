"""Run in the pinned tune-mjcf verifier. Pair the upstream simulator by seed."""

import json
import sys
import time

import numpy as np


def main():
    sys.path.insert(0, "/tests")
    import test_outputs as suite

    models = {
        role: suite.mujoco.MjModel.from_xml_path(path)
        for role, path in (("candidate", "model.xml"), ("reference", "model_ref.xml"))
    }
    for seed in range(12):
        order = list(models)
        if seed % 2:
            order.reverse()
        states, seconds = {}, {}
        for role in order:
            start = time.perf_counter()
            states[role] = suite.simulate_model(models[role], seed)
            seconds[role] = time.perf_counter() - start
        candidate, reference = states["candidate"], states["reference"]
        if candidate.shape != reference.shape:
            raise ValueError(f"Different state shapes at seed {seed}")
        print(
            json.dumps(
                {
                    "seed": seed,
                    "order": order,
                    "seconds": seconds,
                    "max_abs": float(np.max(np.abs(candidate - reference))),
                    "grader": bool(np.allclose(candidate, reference, atol=suite.atol)),
                },
                allow_nan=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
