"""Declare or inspect a single frozen Harbor Worker queue without running it."""

import argparse
import hashlib
import json
from pathlib import Path

from harness_lab.observatory import benchmark
from harness_lab.observatory.harbor import HarborSource


def declare(root, scope):
    raw = benchmark.bounded(root / "freeze.json", 16 << 20)
    declaration = {
        "schema": "harbor-benchmark-v1",
        "freeze_sha256": hashlib.sha256(raw).hexdigest(),
        "scope": scope,
    }
    benchmark.queue(raw, declaration)
    with (root / "benchmark.json").open("x", encoding="utf-8") as stream:
        json.dump(declaration, stream, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--declare",
        metavar="SCOPE",
        help="Bind the current freeze once with a short selection label",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    if (root / "trials").is_symlink() or not (root / "trials").is_dir():
        parser.error("Expected a Harbor trials directory")
    if args.declare:
        try:
            declare(root, args.declare)
        except (OSError, KeyError, ValueError, TypeError, RecursionError) as e:
            parser.error(
                f"Cannot declare benchmark ({type(e).__name__}). Check freeze and existing declaration."
            )
    report = HarborSource(root / "trials").run(root.name).get("benchmark")
    if not report or "error" in report:
        parser.error("Missing or invalid benchmark declaration or freeze")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
