"""Run inside the independent GNU Make evaluator, with the selected Makefile at /workspace."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

# The evaluator supplies /bin/python3, GNU Make, pwd and sh. Its PATH has no real nix.
NIX_STUB = """#!/bin/python3
import json
import os
import sys

args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as log:
    print(json.dumps(args), file=log)
if args[:1] == ["build"]:
    if os.environ["FAIL"] == "generation":
        sys.exit(41)
    print("/generated/unbound.conf")
elif args[:1] == ["shell"]:
    sys.exit(42 if os.environ["FAIL"] == "validation" else 0)
else:
    sys.exit(43)
"""


def check(directory, failure, override):
    log = directory / "calls.jsonl"
    log.write_text("")
    command = ["make", "check-unbound"]
    if override:
        command.append(f"HOST={override}")
    host = override or "skaia"
    env = {"PATH": f"{directory}:/bin", "CALLS": str(log), "FAIL": failure}
    result = subprocess.run(
        command, cwd="/workspace", env=env, capture_output=True, text=True, timeout=5
    )
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    lines = result.stdout.splitlines() + result.stderr.splitlines()
    success_messages = [
        line for line in lines if line.startswith("unbound-checkconf passed for ")
    ]
    attribute = f'.#nixosConfigurations.{host}.config.environment.etc."unbound/unbound.conf".source'
    stages = [["build"]] if failure == "generation" else [["build"], ["shell"]]
    expected_success = not failure
    passed = (
        (result.returncode == 0) == expected_success
        and success_messages
        == ([f"unbound-checkconf passed for {host}"] if expected_success else [])
        and [args[:1] for args in calls] == stages
        and attribute in calls[0]
        and (
            failure == "generation"
            or calls[1][-3:] == ["-c", "unbound-checkconf", "/generated/unbound.conf"]
        )
    )
    print(
        f"{'PASS' if passed else 'FAIL'} {failure or 'success'} HOST={host}, make exit {result.returncode}"
    )
    if not passed:
        print(f"  calls={calls!r} stdout={result.stdout!r} stderr={result.stderr!r}")
    return passed


def main():
    with tempfile.TemporaryDirectory() as scratch:
        directory = Path(scratch)
        nix = directory / "nix"
        nix.write_text(NIX_STUB)
        nix.chmod(0o755)
        cases = [
            ("generation", None),
            ("validation", None),
            ("", None),
            ("", "test-host"),
        ]
        outcomes = [check(directory, failure, override) for failure, override in cases]
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
