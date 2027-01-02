"""Measure repeated observation text across Worker resets in a saved attempt."""

import argparse
import hashlib
import json
from pathlib import Path

WINDOW = 8
MIN_SPAN_BYTES = 128
MAX_FINGERPRINTS = 32768
MIN_OVERLAP_BYTES = 8192


def _compare(outputs, previous, retained, limit):
    current = {}
    complete = True
    total = adjacent = historical = 0
    for data in outputs:
        total += len(data)
        lines = data.splitlines(keepends=True)
        start = end = adjacent_end = historical_end = 0
        for i, line in enumerate(lines):
            end += len(line)
            if i < WINDOW - 1:
                continue
            if end - start >= MIN_SPAN_BYTES:
                key = hashlib.sha256(data[start:end]).digest()
                if len(current) < limit:
                    current[key] = None
                elif key not in current:
                    complete = False
                if key in previous:
                    adjacent += end - max(adjacent_end, start)
                    adjacent_end = end
                if key in retained:
                    historical += end - max(historical_end, start)
                    historical_end = end
            start += len(lines[i - WINDOW + 1])
    return current, complete, total, adjacent, historical


def compare(outputs, previous):
    """Count each covered byte once per observation, never across output boundaries."""
    current, _, total, matched, _ = _compare(
        outputs, previous, previous, MAX_FINGERPRINTS
    )
    return set(current), total, matched


def compare_windows(windows, *, limit=MAX_FINGERPRINTS):
    """Compare successive groups of visible byte strings without loading a trace.

    Keep up to limit distinct spans, newest windows first and then in
    encounter order within a window. The pending window gets its own
    equally bounded buffer. Report any history loss on affected comparisons.
    """
    if type(limit) is not int or limit < 1:
        raise ValueError("fingerprint limit must be a positive integer")
    previous = ()
    retained = {}
    previous_complete = history_complete = True
    for observations in windows:
        current, complete, total, adjacent, historical = _compare(
            observations, previous, retained, limit
        )
        yield {
            "output_bytes": total,
            "previous_context_overlap_bytes": adjacent,
            "history_overlap_bytes": historical,
            "older_only_bytes": historical - adjacent,
            "previous_complete": previous_complete,
            "history_complete": history_complete,
        }
        previous = set(current)
        previous_complete = complete
        history_complete = history_complete and complete
        for key in retained:
            if key in current:
                continue
            if len(current) == limit:
                history_complete = False
                break
            current[key] = None
        retained = current


def outputs(directory, records, start, end):
    for i in range(start, end):
        name = f"o{i + 1:04d}"
        record = records[i]
        data = (directory / f"{name}.txt").read_bytes()
        if (
            record["id"] != name
            or hashlib.sha256(data).hexdigest() != record["output_sha256"]
        ):
            raise ValueError(f"Observation mismatch at {name}")
        yield data


def replay(worker):
    archive = worker / "observations"
    records = json.loads((archive / "manifest.json").read_bytes())["observations"]
    previous = set()
    tree = None
    start = streak = 0
    for i, path in enumerate(sorted(worker.glob("fresh-context-reset-*.json")), 1):
        reset = json.loads(path.read_bytes())
        end = reset["tool_calls"]
        if path.name != f"fresh-context-reset-{i:03d}.json" or not start <= end <= len(
            records
        ):
            raise ValueError(f"Inconsistent reset sequence at {path.name}")
        facts = reset.get("resumption_digest") or {}
        current = facts.get("current_tree_sha256")
        if facts.get("file_comparison") != "captured" or facts.get("starter_job"):
            current = None
        if not current or current != tree:
            previous.clear()
            streak = 0
        tree = current
        if tree:
            previous, total, matched = compare(
                outputs(archive, records, start, end), previous
            )
            repeated = matched >= MIN_OVERLAP_BYTES and matched * 2 >= total
            streak = streak + 1 if repeated else 0
            yield {
                "reset": i,
                "output_bytes": total,
                "previous_context_overlap_bytes": matched,
                "consecutive_matches": streak,
                "would_advise": streak >= 2,
            }
            if streak >= 2:
                return
        start = end


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "worker", type=Path, help="Trusted local Worker trace directory"
    )
    print(json.dumps(list(replay(parser.parse_args().worker)), indent=2))
