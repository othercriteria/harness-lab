"""Prepare a receiving assignment or operate a registered Worker job."""

import argparse
import json
import subprocess
from importlib.util import find_spec
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    prepare_cmd = operations.add_parser("prepare", help="Prepare an assignment from a manifest")
    prepare_cmd.add_argument("value", metavar="MANIFEST")
    prepare_cmd.add_argument("--source-project", required=True, type=Path)
    prepare_cmd.add_argument("--output", required=True, type=Path, help="new assignment directory")
    register = operations.add_parser("register", help="Register a Worker package")
    register.add_argument("value", metavar="MANIFEST")
    register.add_argument("--source-project", type=Path)
    submit = operations.add_parser("submit", help="Dispatch a registered package")
    submit.add_argument("value", metavar="REQUEST")
    for name, help_text in (
        ("status", "Show job status"),
        ("result", "Read the result envelope"),
        ("recover", "Reconcile an interrupted job"),
        ("_worker", "Run the internal job process"),
    ):
        operations.add_parser(name, help=help_text).add_argument("value", metavar="JOB_ID")
    wait = operations.add_parser("wait", help="Wait for job status with a deadline")
    wait.add_argument("value", metavar="JOB_ID")
    wait.add_argument("--timeout", type=float, metavar="SECONDS", default=30,
                      help="observation deadline (default 30, 0 for one observation)")
    cancel = operations.add_parser("cancel", help="Request cancellation of a job")
    cancel.add_argument("value", metavar="JOB_ID")
    cancel.add_argument("--reason", default="Outer caller requested cancellation")
    args = parser.parse_args()
    # Receiver checkouts and frozen jobs contain different subsets of this CLI.
    required = {"prepare": "prepare", "register": "package"}.get(args.operation, "job")
    if find_spec(f"harness_lab.delegation.{required}") is None:
        parser.error(
            "Run this operation from a full operator checkout outside the frozen job. "
            "In a sparse clone, run git sparse-checkout disable."
        )
    if args.operation == "prepare":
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
        from harness_lab.delegation.job import run_operation

        if args.operation == "wait":
            try:
                result = run_operation(args)
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
        else:
            result = run_operation(args)
    print(json.dumps(result, ensure_ascii=True))
