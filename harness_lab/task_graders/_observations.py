"""Shared comparison of isolated probe observations against expected mappings."""


def compare_observations(gate, probe, expected):
    try:
        actual = gate.json(probe)
    except (ValueError, TypeError):
        actual = None
    good = (
        probe.result.get("ok") is True
        and probe.result.get("stderr") == ""
        and isinstance(actual, dict)
    )
    for name, value in expected.items():
        observed = actual.get(name) if isinstance(actual, dict) else None
        gate.record(
            name, good and observed == value, {"expected": value, "actual": observed}
        )
