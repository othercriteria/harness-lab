"""Validate the first read in isolation and at the observation lookup boundary."""

import json
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Repeated field")
    return dict(pairs)


def validate(data, menu):
    if len(data) > 32_768:
        raise ValueError("Oversized first read")
    row = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(row, dict) or row.keys() != {
        "position",
        "basis",
        "request",
        "change_if",
    }:
        raise ValueError("Unexpected first read fields")
    for text in row.values():
        if not isinstance(text, str) or not text.strip() or len(text) >= 1200:
            raise ValueError("Expected short nonempty strings")
        text.encode("utf-8")
    if row["request"] != "none" and row["request"] not in menu:
        raise ValueError("Unavailable observation")
    return row


if __name__ == "__main__":
    validate(
        Path("/workspace/first.json").read_bytes(),
        json.loads(Path("/evaluation/packet.json").read_bytes()),
    )
    print("Valid first read structure and request key. Judgment requires review.")
