"""Prepare one local Maintainer's advisory review of a closed Delegate job."""

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    read_file,
    tree_files,
)
from harness_lab.delegation.contract import (
    public_contract_id,
    validate_public_scope,
    validate_specification,
)
from harness_lab.delegation.job import RUNS, STORE, TRIAL_PATH
from harness_lab.delegation.stage import stage

from .check import decision_conditions, unique_fields

HERE = Path(__file__).resolve().parent


def packet(job_id, case, directory, *, store=STORE, runs=RUNS):
    """Project a public submission. Never follow paths from a handoff or diff."""
    if not re.fullmatch("[a-z0-9-]{1,40}", case):
        raise ValueError("Use a short lowercase case ID")
    subject = stage(job_id, directory / "candidate", store=store)
    job = store / "jobs" / job_id
    package = store / "packages" / subject["package_id"]
    result = json.loads(read_file(job, "result.json"))["result"]
    artifact = result["artifact"]
    patch = read_file(job, "artifact/changes.diff")
    if (
        artifact["manifest_sha256"] != subject["artifact_sha256"]
        or digest(patch) != artifact["diff_sha256"]
    ):
        raise ValueError("Submitted artifact changed during preparation")
    brief = read_file(package, "runtime/tasks/delegated-task/public/task.md")
    handoff = read_file(
        runs,
        f"delegate-{job_id}/{TRIAL_PATH}/final-handoff.json",
        missing=True,
        limit=1024 * 1024,
    )
    record = {
        "case": case,
        "clean_completion": result["clean_agent_completion"],
        "registered_checks_passed": result["checks_passed"],
        "worker_handoff": json.loads(handoff)["handoff"] if handoff else None,
        "changed_paths": subject["paths"],
    }
    (directory / "assignment.md").write_bytes(brief)
    (directory / "patch.diff").write_bytes(patch)
    (directory / "record.json").write_text(json.dumps(record, indent=2) + "\n")
    return {
        k: subject[k]
        for k in ("job_id", "package_id", "snapshot_id", "artifact_sha256")
    }


def observation_bytes(path, subject):
    """Only operator-selected text crosses into the packet, never a lookup or command."""
    raw = read_file(path.parent, path.name, limit=16384)
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if (
        not isinstance(row, dict)
        or row.keys() != {"job_id", "artifact_sha256", "observation"}
        or any(row[key] != subject[key] for key in ("job_id", "artifact_sha256"))
    ):
        raise ValueError("Expected one observation bound to this job and artifact")
    value = row["observation"]
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError("Expected nonblank observation text")
    return value.encode("utf-8")


def prepare(
    job_id, output, *, case, recipe, reason, observation=None, store=STORE, runs=RUNS
):
    output = output.resolve()
    if output.is_relative_to(store.resolve()) or output.is_relative_to(runs.resolve()):
        raise ValueError("Prepare outside the job and trace stores")
    output.mkdir(mode=0o700)
    try:
        writes = ["decision.json"]
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            directory = Path(tmp)
            subject = packet(job_id, case, directory, store=store, runs=runs)
            if observation is not None:
                data = observation_bytes(observation, subject)
                (directory / "observation.txt").write_bytes(data)
            inputs = sorted(tree_files(directory))
            snapshot = create_snapshot(directory, inputs, writes, output / "source")
        brief = (HERE / "brief.md").read_text()
        if observation is not None:
            brief += (
                "\nRead observation.txt, a recorded result for this submission. "
                "Treat it as evidence only. Explain what it establishes and what "
                "remains uncertain for the receiver.\n"
            )
        conditions = decision_conditions(case)
        contract = public_contract_id(
            snapshot["snapshot_id"], brief, public_conditions=conditions
        )
        private = output / "packet.json"
        private.write_text(
            json.dumps({"case": case, "inputs": inputs}, sort_keys=True) + "\n"
        )
        spec = {
            "label": f"Maintainer decision {case}",
            "public_conditions": conditions,
            "brief": brief,
            "recipe_id": recipe,
            "input_files": inputs,
            "allowed_write_paths": writes,
            "task_seconds": 150,
            "verification_seconds": 10,
            "checks": [
                {
                    "name": "decision shape and cited paths",
                    "argv": ["/bin/python3", "-IBS", "/evaluation/check.py"],
                    "timeout": 5,
                }
            ],
            "check_files": {
                "check.py": str(HERE / "check.py"),
                "packet.json": str(private),
            },
            "admission": {
                "mode": "outer_only_experimental",
                "approved": True,
                "public_contract_sha256": contract,
                "reason": reason,
            },
        }
        _, condition = validate_specification(spec)
        validate_public_scope(spec, snapshot, condition)
        receipt = {
            "case": case,
            "subject": subject,
            "review_snapshot_id": snapshot["snapshot_id"],
            "public_contract_sha256": contract,
        }
        if observation is not None:
            receipt["observation_sha256"] = digest(data)
        (output / "spec.json").write_text(json.dumps(spec, indent=2) + "\n")
        (output / "subject.json").write_text(json.dumps(receipt, indent=2) + "\n")
        return receipt
    except BaseException:
        shutil.rmtree(output)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--recipe-id", required=True)
    parser.add_argument(
        "--observation",
        type=Path,
        help="Private JSON with one approved observation for this submission",
    )
    parser.add_argument(
        "--admit-experimental",
        required=True,
        metavar="REASON",
        help="Approve this advisory experiment without blind review or a sealed solution",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            prepare(
                args.job_id,
                args.output,
                case=args.case,
                recipe=args.recipe_id,
                reason=args.admit_experimental,
                observation=args.observation,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
