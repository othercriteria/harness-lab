"""Replay the published Event v13 reference in the isolated CPU evaluator."""

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness_lab.runtime.control import cancellation, deadline  # noqa: E402
from harness_lab.runtime.sandbox import Runtime  # noqa: E402
from harness_lab.runtime.trial import verify  # noqa: E402
from harness_lab.verification.behavioral import verify_behavior  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for replay receipts")
    output = parser.parse_args().output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    task = ROOT / "tasks/event-import-guided-v13"
    reference = output / "workspace"
    shutil.copytree(task / "public", reference)
    shutil.copytree(task / "private/reference", reference, dirs_exist_ok=True)
    runtime = Runtime()
    with cancellation(), deadline(60):
        canonical = verify(runtime, reference, task, output, 30)
        behavior = verify_behavior(
            runtime,
            reference,
            task.name,
            output / "behavioral",
            revision="event-ownership-v2",
        )
    print(
        f"Canonical: {canonical['passed']}. Behavioral: {behavior['passed']}. Receipts in {output}"
    )
    return 0 if canonical["passed"] and behavior["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
