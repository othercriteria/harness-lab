"""Check individual arrows and mixed histories outside the candidate process."""

import json

from ._observations import compare_observations

DRIVER = b"""import json,sys
sys.path.insert(0, "/workspace")
from switchyard import walk
results = {}
for name, args in json.load(open('probe/inputs.json')).items():
    try:
        results[name] = walk(*args)
    except Exception:
        results[name] = None
print(json.dumps(results))
"""

STATES = "ABCDEF"
ROUTES = {
    "r": dict(zip(STATES, "EABAFB")),
    "b": dict(zip(STATES, "DDFECE")),
}


def trace(start, commands):
    path = [start]
    output = [start]
    for step in commands:
        if step == "|":
            path = path[-1:]
        elif step == "u":
            if len(path) > 1:
                path.pop()
        else:
            path.append(ROUTES[step][path[-1]])
        output.append(path[-1])
    return "".join(output)


def check(gate):
    cases = {
        f"arrow-{color}-{state}": (state, color)
        for color in ROUTES
        for state in STATES
    }
    for state in STATES:
        cases[f"history-{state}"] = (state, "rbubuuurbb|uubruu")
        cases[f"mixed-{state}"] = (state, "".join(gate.rng.choices("rrbbu|", k=64)))
    probe = gate.case(
        "switchyard-routes",
        {"probe/driver.py": DRIVER, "probe/inputs.json": json.dumps(cases).encode()},
        "python -I -S probe/driver.py",
    )
    compare_observations(gate, probe, {k: trace(*args) for k, args in cases.items()})
