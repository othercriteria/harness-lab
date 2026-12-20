"""Compare changed board selections without giving the candidate expected answers."""

import json

from ._observations import compare_observations

DRIVER = b"""import json,sys
sys.path.insert(0, "/workspace")
from board import render
results = {}
for name, rows in json.load(open('probe/inputs.json')).items():
    entries = [tuple(pair) for pair in rows]
    before = entries.copy()
    output = render(entries)
    ok = (type(output) is list and output is not entries and entries == before
          and all(type(pair) is tuple for pair in output))
    results[name] = output if ok else None
print(json.dumps(results))
"""


def check(gate):
    glyphs = dict(
        paused="diamond", busy="triangle", ready="square", idle="plus", offline="circle"
    )
    states = list(glyphs)
    cases = {"empty": []}
    for offset in range(len(states)):
        group = states[offset:] + states[:offset]
        entries = [(state, gate.token()) for state in group[: offset + 1] * 3]
        gate.rng.shuffle(entries)
        entries.append(entries[0])
        cases[f"selection-{offset}"] = entries
    expected = {
        name: [
            [glyphs[state], label]
            for state, label in sorted(rows, key=lambda pair: states.index(pair[0]))
        ]
        for name, rows in cases.items()
    }
    probe = gate.case(
        "board-selections",
        {"probe/driver.py": DRIVER, "probe/inputs.json": json.dumps(cases).encode()},
        "python -I -S probe/driver.py",
    )
    compare_observations(gate, probe, expected)
