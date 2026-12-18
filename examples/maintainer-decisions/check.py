"""Check an advisory decision's shape and references in the isolated Verifier."""

import json
from pathlib import Path

ACTIONS = {"take", "check", "repair", "restart", "escalate"}


def decision_conditions(case):
    """Public shape check. The independent check also resolves cited paths."""
    return {
        "json-fields": {
            "path": "decision.json",
            "fields": {
                "case": {"enum": [case]},
                "action": {"enum": sorted(ACTIONS)},
                "evidence": {"min_items": 1, "max_items": 4},
                "reason": {"max_chars": 1199},
                "next": {"max_chars": 1199},
            },
        }
    }


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate field")
    return dict(pairs)


def validate(data, case, inputs):
    if len(data) > 16_384:
        raise ValueError("Oversized recommendation")
    row = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(row, dict) or row.keys() != {
        "case",
        "action",
        "evidence",
        "reason",
        "next",
    }:
        raise ValueError("Unexpected decision fields")
    for field in ("case", "action", "reason", "next"):
        text = row[field]
        if not isinstance(text, str) or not text.strip() or len(text) >= 1200:
            raise ValueError(f"Invalid {field}")
        text.encode("utf-8")
    if row["case"] != case or row["action"] not in ACTIONS:
        raise ValueError("Wrong case or unknown action")
    paths = row["evidence"]
    if (
        not isinstance(paths, list)
        or not 1 <= len(paths) <= 4
        or not all(isinstance(p, str) and p in inputs for p in paths)
        or len(set(paths)) != len(paths)
    ):
        raise ValueError("Cite distinct supplied paths")
    return row


if __name__ == "__main__":
    packet = json.loads(Path("/evaluation/packet.json").read_bytes())
    validate(
        Path("/workspace/decision.json").read_bytes(), packet["case"], packet["inputs"]
    )
    print(
        "Decision shape and supplied path names checked. Judgment awaits independent review."
    )
