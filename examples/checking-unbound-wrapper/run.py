"""Run the independent wrapper check on a single Makefile in the Lab evaluator."""

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from harness_lab.delegation.artifacts import read_file  # noqa: E402
from harness_lab.runtime.sandbox import Runtime  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="directory containing the Makefile")
    parser.add_argument(
        "output", type=Path, help="new directory for inputs and results"
    )
    args = parser.parse_args()
    data = read_file(args.source, "Makefile")
    out = args.output.resolve()
    out.mkdir(exist_ok=False)
    workspace = out / "workspace"
    workspace.mkdir()
    (workspace / "Makefile").write_bytes(data)
    evaluation = out / "evaluation"
    evaluation.mkdir()
    (evaluation / "check.py").write_bytes((HERE / "check.py").read_bytes())
    print("Makefile SHA-256", hashlib.sha256(data).hexdigest(), flush=True)
    result, _ = Runtime(gnu_make=True).sandbox(
        workspace,
        {
            "mode": "grade",
            "argv": ["/bin/python3", "-IBS", "/evaluation/check.py"],
            "timeout": 25,
        },
        out / "wrapper",
        evaluation=(evaluation, "/evaluation"),
    )
    print(result["stdout"], end="")
    print(result["stderr"], end="", file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
