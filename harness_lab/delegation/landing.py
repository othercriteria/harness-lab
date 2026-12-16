"""Print recorded facts for a Worker landing after reviewed application."""

import argparse
import json
import re

from harness_lab.delegation.apply import accepted_review, closed_job
from harness_lab.delegation.artifacts import (
    MAX_METADATA_BYTES,
    digest,
    encoded,
    read_file,
)
from harness_lab.delegation.job import STORE, read
from harness_lab.delegation.package import verify_package


def landing_facts(identifier, store=STORE):
    job, state = closed_job(identifier, store)
    package_id = state["package_id"]
    package, registration = verify_package(package_id, store)
    request = read(job / "request.json")
    if (
        request["package_id"] != package_id
        or digest(encoded(request)) != state["request_sha256"]
        or registration["snapshot_id"] != state["snapshot_id"]
    ):
        raise ValueError("Job, request and frozen registration disagree")

    review, review_digest = accepted_review(job, identifier, package_id)
    selected = review.get("artifact", "artifact")
    application = read(job / "application.json")
    result = read(job / "result.json")["result"]
    original = result["artifact"]["manifest_sha256"]
    manifests = {}
    for kind in {"artifact", selected}:
        data = read_file(job / kind, "artifact.json", limit=MAX_METADATA_BYTES)
        manifests[kind] = json.loads(data), digest(data)
    manifest, selected_digest = manifests[selected]
    if (
        manifests["artifact"][1] != original
        or selected_digest != review["artifact_sha256"]
        or any(
            record["snapshot_id"] != state["snapshot_id"]
            for record, _ in manifests.values()
        )
    ):
        raise ValueError("Landing manifest differs from recorded evidence")
    expected_paths = [
        {"path": change["path"], "after_sha256": change["after_sha256"]}
        for change in manifest["changes"]
    ]
    if not (
        application["state"] == "applied"
        and application["applied"] is True
        and application["job_id"] == identifier
        and application["paths"] == expected_paths
        and application["review_sha256"] == review_digest
        and application["artifact_sha256"] == review["artifact_sha256"]
    ):
        raise ValueError("Completed application bound to this review required")

    recipe = registration["recipe_source"]
    profile = registration["profile"]
    servers = read(package / "runtime/configs/servers.json")
    return {
        "job_id": identifier,
        "package_id": package_id,
        "snapshot_id": registration["snapshot_id"],
        **(
            {"recipe_id": recipe["id"]}
            if "id" in recipe
            else {"recipe_task": recipe["task"]}
        ),
        "profile": profile,
        "target_files": servers[profile]["artifact"]["files"],
        "seed": request["seed"],
        "task_ceiling_seconds": registration["task_seconds"],
        "worker_seconds": result["worker_task_seconds"],
        **({"read_usage": result["read_usage"]} if "read_usage" in result else {}),
        "dispatch_seconds": state["dispatch_seconds"],
        "clean_completion": result["clean_agent_completion"],
        "frozen_check_passed": result["checks_passed"],
        "cleanup_verified": state["cleanup_verified"],
        "original_artifact_sha256": original,
        "review": review,
        "application": application,
    }


def disclosure_preview(facts):
    """Construct a small post-application receipt from validated landing facts."""
    identities = {
        "snapshot_sha256": facts["snapshot_id"],
        "submitted_artifact_sha256": facts["original_artifact_sha256"],
        "applied_artifact_sha256": facts["application"]["artifact_sha256"],
    }
    if not all(
        isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
        for value in identities.values()
    ):
        raise ValueError("Invalid identity in disclosure preview")
    decision = facts["review"]["decision"]
    checked = facts["frozen_check_passed"]
    if decision not in ("accepted", "accepted_with_repairs"):
        raise ValueError("Expected an accepted outer review")
    if checked is not None and type(checked) is not bool:
        raise ValueError("Invalid original check outcome")
    return {
        "format": "applied-proposal-v1",
        **identities,
        "outer_decision": decision,
        "submitted_artifact_frozen_checks_passed": checked,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument(
        "--disclosure-preview",
        action="store_true",
        help="print only artifact identities, outer decision and submitted check outcome",
    )
    args = parser.parse_args()
    facts = landing_facts(args.job_id)
    print(
        json.dumps(
            disclosure_preview(facts) if args.disclosure_preview else facts, indent=2
        )
    )


if __name__ == "__main__":
    main()
