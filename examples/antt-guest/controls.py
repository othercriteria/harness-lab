"""Run from the project root with python -m examples.antt-guest.controls OUTPUT."""

import json
import shutil
import sys
import time
from pathlib import Path

from harness_lab.runtime.sandbox import Runtime
from harness_lab.task_graders.reservation import Guest, verify


def controls(reference, batch):
    yield "cold", reference, True, True
    yield "edit", reference.replace(b"= full q", b"= (full q)"), True, True
    yield "under", reference.replace(b"= s (grant f q)", b"= grant f q"), False, False
    yield "over", reference.replace(b"= s (grant f q)", b"= s q"), False, False
    yield (
        "premise",
        reference.replace(b"Granted free want (grant free want)", b"Granted z z z"),
        False,
        None,
    )
    yield "missing", reference.replace(b"= full q", b"= ?"), False, None
    yield "proof", reference.replace(b"= full q", b"= idle q"), False, True
    if batch:
        yield (
            "batch",
            reference.replace(b"= single (s f) b", b"= single f b"),
            False,
            True,
        )
    yield "fresh", reference, True, True


def loop_controls(reference):
    yield "cold", reference, True, True
    yield "rename", reference.replace(b"lemma", b"other"), True, True
    yield "under", reference.replace(b"= s (grant f q)", b"= grant f q"), False, False
    yield "over", reference.replace(b"= s (grant f q)", b"= s q"), False, False
    yield (
        "premise",
        reference.replace(b"Same (loop f q z) (grant f q)", b"Same z z"),
        False,
        None,
    )
    yield "missing", reference.replace(b"= same z", b"= ?"), False, None
    yield (
        "induction",
        reference.replace(b"= lemma f q (s a)", b"= lemma f q a"),
        False,
        True,
    )
    yield "cycle", reference.replace(b"= same z", b"= certify z z"), False, True
    yield "fresh", reference, True, True


def main(dest):
    dest.mkdir()
    runtime = Runtime()
    for name in ("reservation-proof", "reservation-batch", "reservation-loop"):
        task = (Path("tasks") / name).resolve()
        output = dest / name
        output.mkdir()
        runtime.antt = Guest(task / "public/Lib.antt", output)
        reference = (task / "private/reference/Lib.antt").read_bytes()
        cases = (
            loop_controls(reference)
            if name == "reservation-loop"
            else controls(reference, name == "reservation-batch")
        )
        for case, source, proof, behavior in cases:
            run = output / case
            work = run / "workspace"
            shutil.copytree(task / "public", work)
            (work / "Lib.antt").write_bytes(source)
            started = time.monotonic()
            result = verify(runtime, work, task, run, 12)
            result["elapsed"] = time.monotonic() - started
            (run / "report.json").write_text(json.dumps(result, indent=2))
            print(
                name,
                case,
                result["proof"]["ok"],
                result["behavior"],
                round(result["elapsed"], 3),
                flush=True,
            )
            if (result["proof"]["ok"], result["behavior"], result["passed"]) != (
                proof,
                behavior,
                proof and behavior,
            ):
                raise RuntimeError(f"Unexpected verdict in {run}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
