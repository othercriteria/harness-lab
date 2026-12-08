"""Prepare a receiving assignment or operate a registered Worker job."""

import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=[
            "prepare",
            "register",
            "submit",
            "status",
            "result",
            "cancel",
            "recover",
            "_worker",
        ],
    )
    parser.add_argument("value")
    parser.add_argument(
        "--source-project", type=Path, help="source checkout for prepare or register"
    )
    parser.add_argument(
        "--output", type=Path, help="new assignment directory for prepare"
    )
    parser.add_argument("--reason", default="Outer caller requested cancellation")
    args = parser.parse_args()
    if args.source_project is not None and args.operation not in {
        "prepare",
        "register",
    }:
        parser.error("--source-project applies to prepare or register")
    if args.output is not None and args.operation != "prepare":
        parser.error("--output applies to prepare")
    if args.operation == "prepare":
        if args.source_project is None or args.output is None:
            parser.error("prepare requires --source-project and --output")
        from harness_lab.delegation.prepare import prepare

        try:
            result = prepare(Path(args.value), args.source_project, args.output)
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            subprocess.CalledProcessError,
        ) as exc:
            parser.error(str(exc))
    else:
        try:
            from harness_lab.delegation.job import run_operation
        except ModuleNotFoundError as exc:
            if exc.name != "harness_lab.delegation.job":
                raise
            parser.error(
                "This operation requires the full operator checkout. In a sparse clone, run git sparse-checkout disable."
            )
        result = run_operation(args)
    print(json.dumps(result, ensure_ascii=True))
