"""Read a private Worker handoff and selected historical outputs as JSON."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from harness_lab import strict_json
from harness_lab.tools.read_file import read_bytes


def collect(root: Path, ids: list[str]) -> dict:
    if (
        not 1 <= len(ids) <= 16
        or len(set(ids)) != len(ids)
        or any(not re.fullmatch(r"o[0-9]{4}", key) for key in ids)
    ):
        raise ValueError("Select 1 to 16 distinct observation IDs such as o0001")

    def load(name):
        return strict_json.loads(read_bytes(root, name, maximum=4 << 20))

    handoff = load("final-handoff.json")["handoff"]
    records = load("observations/manifest.json")["observations"]
    selected = []
    for key in ids:
        (record,) = [row for row in records if row["id"] == key]
        name = key + ".txt"
        if record["output_file"] != name:
            raise ValueError("Unexpected observation filename")
        data = read_bytes(root, "observations/" + name, maximum=128 << 10)
        if hashlib.sha256(data).hexdigest() != record["output_sha256"]:
            raise ValueError("Observation output digest mismatch")
        selected.append(
            {
                **{
                    k: record[k]
                    for k in (
                        "id",
                        "command",
                        "returncode",
                        "originally_truncated",
                        "output_sha256",
                    )
                },
                "output": data.decode("utf-8"),
            }
        )
    return {"handoff": handoff, "observations": selected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="Attempt directory containing final-handoff.json"
    )
    parser.add_argument("ids", nargs="+", help="Observation IDs in display order")
    args = parser.parse_args()
    try:
        result = collect(args.root, args.ids)
        print(json.dumps(result, indent=2))
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.error(
            "Check the handoff, manifest and 1 to 16 distinct IDs for intact bounded outputs"
        )


if __name__ == "__main__":
    main()
