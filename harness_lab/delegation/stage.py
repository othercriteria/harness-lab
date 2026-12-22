"""Stage a sealed Worker submission for independent inspection in a new directory."""

import argparse
import json
from pathlib import Path

from harness_lab.delegation.apply import accepted_review, closed_job, reconstruct
from harness_lab.delegation.job import STORE, read
from harness_lab.delegation.package import verify_package


def stage(identifier, destination, *, reviewed=False, store=STORE):
    destination = Path(destination)
    if destination.resolve().is_relative_to(store.resolve()):
        raise ValueError("Choose a destination outside the delegation store")
    job, state = closed_job(identifier, store)
    package_id = state["package_id"]
    if reviewed:
        review, _ = accepted_review(job, identifier, package_id)
        kind = review.get("artifact", "artifact")
        artifact_digest = review["artifact_sha256"]
    else:
        kind = "artifact"
        result = read(job / "result.json")["result"]
        if not result or not result.get("artifact"):
            raise ValueError("Job has no sealed submission")
        artifact_digest = result["artifact"]["manifest_sha256"]
    package, config = verify_package(package_id, store)
    snapshot, manifest = reconstruct(job / kind, package, artifact_digest, destination)
    return {
        "job_id": identifier,
        "package_id": package_id,
        **({"tool_profile": config["tool_profile"]} if "tool_profile" in config else {}),
        "snapshot_id": snapshot["snapshot_id"],
        "artifact": kind,
        "artifact_sha256": artifact_digest,
        "paths": [row["path"] for row in manifest["changes"]],
        "destination": str(destination.absolute()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument(
        "destination", type=Path, help="new directory under an existing parent"
    )
    parser.add_argument(
        "--reviewed",
        action="store_true",
        help="use the artifact bound by an accepted outer review",
    )
    args = parser.parse_args()
    try:
        result = stage(args.job_id, args.destination, reviewed=args.reviewed)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
