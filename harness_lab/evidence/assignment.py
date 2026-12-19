"""Read one receiver-maintained assignment against an explicitly supplied receipt."""

import argparse
import json
import math
import re
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded
from harness_lab.evidence.contract import bounded_text, require_fields


class ReplayError(ValueError):
    """A consistency failure with a fixed, terminal-safe explanation."""


def require(condition, message):
    if not condition:
        raise ReplayError(message)


def identifier(value, length=64):
    require(
        isinstance(value, str) and re.fullmatch(rf"[a-f0-9]{{{length}}}", value),
        "Invalid receipt identifier",
    )
    return value


def seconds(value):
    if value is not None:
        require(
            type(value) in (int, float) and math.isfinite(value) and value >= 0,
            "Invalid duration",
        )
    return value


def total(values):
    return None if None in values else math.fsum(values)


def _links(job, parent, previous, source):
    """The commissioning job and the input artifact need not be the same."""
    subject = job.get("subject")
    require(
        parent == job.get("commissioned_by", job.get("resumes_job")), "Wrong parent"
    )
    if "commissioned_by" in job:
        require(
            parent == job["commissioned_by"]
            and parent in previous
            and job["commission_sha256"] == previous[parent]["artifact"],
            "Stale commission",
        )
    if "starting_job" in job:
        require(
            job["starting_job"] == source["job_id"]
            and job["starting_artifact_sha256"] == source["artifact_sha256"],
            "Stale starting artifact",
        )
        subject = source
    if "resumes_job" in job:
        require(subject["job_id"] in previous, "Missing child")
        child = previous[subject["job_id"]]
        require(
            parent == job["resumes_job"]
            and parent in previous
            and child["state"] == "closed"
            and child["parent"] == parent
            and subject
            == {
                "job_id": child["job_id"],
                "package_id": child["package_id"],
                "snapshot_id": child["input"],
                "artifact_sha256": child["artifact"],
            },
            "Return does not match commissioned work",
        )
    elif subject is not None:
        require(subject == source, "Wrong starting subject")
    return subject


def _checks(job):
    """Keep producer claims out of independent verification results."""
    if "check_sha256" in job:
        # The archived summary is free text. It has no structured pass flag.
        return [
            dict(
                name="focused suite",
                passed=None,
                result_sha256=identifier(job["check_sha256"]),
            )
        ]
    checks = []
    for check in job.get("checks", []):
        passed = check.get("passed", check.get("ok"))
        require(passed is None or type(passed) is bool, "Invalid check outcome")
        bounded_text(check["name"], 256, "check name")
        checks.append(
            dict(
                name=check["name"],
                passed=passed,
                result_sha256=identifier(
                    check.get("result_sha256", check.get("sha256"))
                ),
            )
        )
    return checks


def _step(slot, receipt, previous):
    require_fields(
        slot,
        (
            "purpose",
            "parent",
            "reserved_seconds",
            "job",
            "job_id",
            "evidence",
            "allocation",
        ),
        "step",
    )
    bounded_text(slot["purpose"], 512, "purpose")
    key = slot["job"]
    bounded_text(key, 256, "job key")
    parent = slot["parent"]
    if parent is not None:
        require(
            parent in previous and previous[parent]["state"] == "closed",
            "Missing or open parent",
        )
    row = dict(
        job=key,
        allocation=slot["allocation"],
        purpose=slot["purpose"],
        parent=parent,
        reserved_seconds=seconds(slot["reserved_seconds"]),
        job_id=slot["job_id"],
        state="pending",
        input=None,
        artifact=None,
        dispatch_seconds=None,
        checks=[],
        advice=None,
        review=None,
    )
    allocation = slot["allocation"]
    plan = receipt["plan"]
    require("limits" not in plan or allocation is not None, "Missing allocation")
    if allocation is not None:
        require(
            allocation in plan.get("limits", {})
            and plan["limits"][allocation][0] == row["reserved_seconds"],
            "Plan reservation mismatch",
        )
    if slot["job_id"] is None:
        require(
            key in plan.get("order", plan.get("jobs", {}))
            and key not in receipt["jobs"]
            and slot["evidence"] is None,
            "Pending job conflicts with plan or receipt",
        )
        return row
    require(key in receipt["jobs"], "No job receipt")
    job = receipt["jobs"][key]
    jid = identifier(job["job_id"], 32)
    require(jid == slot["job_id"] and jid not in previous, "Wrong or duplicate job")
    if allocation is not None:
        if "commissioned_by" in job:
            role = "child"
        elif "resumes_job" in job:
            role = "return"
        else:
            role = "direct" if "starting_job" in job else "parent"
        require(allocation == role, "Wrong plan allocation for this action")
    spec = plan.get("jobs", {}).get(key, {})
    request = job.get("request", {})
    package = identifier(job["package_id"])
    require(
        spec.get("package", package) == request.get("package_id", package) == package,
        "Wrong package",
    )
    row.update(
        package_id=package,
        recipe=job.get("recipe_id", plan.get("recipe")),
        input=identifier(job.get("snapshot_id", spec.get("snapshot"))),
        public_contract=identifier(
            job.get("public_contract_sha256", spec.get("contract"))
        ),
        writes=job.get("allowed_write_paths", spec.get("writes")),
        subject=_links(job, parent, previous, plan.get("source")),
        idempotency_key=job.get("idempotency_key", request.get("idempotency_key")),
    )
    limit = row["reserved_seconds"]
    require(
        request.get("total_seconds", limit) == limit, "Dispatch reservation mismatch"
    )
    if "starting_job" in job:
        start = receipt["work_snapshot"]
        require(
            row["input"] == start["snapshot_id"]
            and row["writes"] == start["contract"]["allowed_write_paths"],
            "Changed work snapshot or scope",
        )
    require(type(job["cleanup"]) is bool, "Invalid cleanup state")
    if not job["cleanup"]:
        require(slot["evidence"] is None, "Cannot credit an unfinished job")
        row["state"] = "running"
        return row
    duration = seconds(job["seconds"].get("dispatch"))
    require(
        limit is None or duration is None or duration <= limit,
        "Dispatch exceeds reservation",
    )
    checks = _checks(job)
    artifact = identifier(job["artifact_sha256"])
    require(
        slot["evidence"]
        == dict(
            artifact=artifact,
            candidate=job["sealed_candidate_sha256"],
            results=[c["result_sha256"] for c in checks],
        ),
        "Stale or substituted check evidence",
    )
    review = job.get("review", job.get("outer_review", {}))
    if "job_id" in review:
        require(
            review["job_id"] == jid and review["package_id"] == package,
            "Wrong review subject",
        )
        if review["artifact"] == "artifact":
            require(review["artifact_sha256"] == artifact, "Stale review")
    row.update(
        state="closed",
        dispatch_seconds=duration,
        task_seconds=seconds(job["seconds"].get("task")),
        verification_within_task_seconds=seconds(
            job["seconds"].get("verification_within_task")
        ),
        artifact=artifact,
        candidate=identifier(job["sealed_candidate_sha256"]),
        checks=checks,
        advice=(job.get("decision") or {}).get("action"),
        supplied_observation=job.get("observation"),
        review=review.get("decision", review.get("disposition")),
        reviewed_artifact=review.get("artifact_sha256"),
        claim=(job.get("handoff") or {}).get("summary"),
        limitations=(job.get("handoff") or {}).get("unverified"),
        review_note=review.get("notes", review.get("note")),
    )
    return row


def _integration(link, receipt, steps):
    """Check the test-file projection, including each original seal before joining."""
    require_fields(
        link,
        ("name", "contributors", "paths", "applied", "result_sha256"),
        "integration",
    )
    group = receipt["integration"][link["name"]]
    result = group["original"]
    require(
        link["result_sha256"] == identifier(result["sha256"]),
        "Stale integration evidence",
    )
    require(
        type(result["passed"]) is bool and type(link["applied"]) is bool,
        "Invalid integration state",
    )
    paths = link["paths"]
    require(
        set(paths) == set(group["tests"])
        and len(set(paths.values())) == len(paths)
        and paths,
        "Invalid integration paths",
    )
    files = {paths[k]: identifier(v) for k, v in group["tests"].items()}
    contributors = link["contributors"]
    covered = set()
    for jid in contributors:
        require(
            jid in steps and steps[jid]["state"] == "closed",
            "Unknown or unfinished contributor",
        )
        step = steps[jid]
        writes = set(step["writes"])
        require(
            writes and writes <= files.keys() and not writes & covered,
            "Overlapping or missing writes",
        )
        covered.update(writes)
        if not link["applied"]:
            inputs = receipt["plan"]["inputs"] | {p: files[p] for p in writes}
            tree = {p: dict(sha256=h, executable_bits=0) for p, h in inputs.items()}
            require(
                digest(encoded(tree)) == step["candidate"], "Changed contributor tree"
            )
    require(covered == files.keys(), "Incomplete integrated tree")
    if link["applied"]:
        journal = receipt["application"]
        require(
            contributors == [journal["job_id"]]
            and journal["applied"] is True
            and journal["state"] == "applied"
            and steps[journal["job_id"]]["review"]
            in ("accepted", "accepted_with_repairs")
            and journal["artifact_sha256"]
            == steps[journal["job_id"]]["reviewed_artifact"]
            and len(journal["paths"]) == len(files)
            and files
            == {item["path"]: item["after_sha256"] for item in journal["paths"]},
            "Applied tree differs from checked revision",
        )
    return dict(
        name=link["name"],
        contributors=contributors,
        applied=link["applied"],
        passed=result["passed"],
        result_sha256=result["sha256"],
        files=len(files),
        file_hashes=files,
        sandbox_seconds=seconds(group.get("sandbox_seconds")),
    )


def _unique(items):
    result = dict(items)
    require(len(result) == len(items), "Duplicate JSON key")
    return result


def reconstruct(record, receipt_bytes):
    """Resolve explicit links only. Record and receipt are data, never authority."""
    require_fields(
        record,
        ("objective", "receipt_sha256", "steps", "integrations", "decision_jobs"),
        "assignment",
    )
    bounded_text(record["objective"], 512, "objective")
    require(digest(receipt_bytes) == record["receipt_sha256"], "Wrong receipt digest")
    receipt = json.loads(receipt_bytes, object_pairs_hook=_unique)
    rows = []
    previous = {}
    keys = set()
    allocations = set()
    for slot in record["steps"]:
        row = _step(slot, receipt, previous)
        require(row["job"] not in keys, "Duplicate job slot")
        keys.add(row["job"])
        if row["allocation"] is not None:
            require(row["allocation"] not in allocations, "Duplicate allocation")
            allocations.add(row["allocation"])
        rows.append(row)
        if row["job_id"] is not None:
            previous[row["job_id"]] = row
    require(rows, "Empty assignment")
    require(
        all(
            s["state"] == "closed" or t["state"] == "pending"
            for s, t in zip(rows, rows[1:], strict=False)
        ),
        "Dispatch after unfinished work",
    )
    integrations = [
        _integration(link, receipt, previous) for link in record["integrations"]
    ]
    require(
        len({i["name"] for i in integrations}) == len(integrations),
        "Repeated integration",
    )
    # The split receipt records a single application across two assignments.
    # Only the one containing that job can claim it, with the amended checks.
    applied = receipt.get("applied")
    if "landing_job" in receipt:
        landing = receipt["landing_job"]
        require(landing == receipt["application"]["job_id"], "Wrong landing job")
        applied = landing in previous
        require(
            [i["contributors"] for i in integrations if i["applied"]]
            == ([[landing]] if applied else []),
            "Missing or duplicated landing checks",
        )
    unresolved = [s for s in rows if s["state"] != "closed"]
    decisions = record["decision_jobs"]
    require(
        isinstance(decisions, list)
        and len(set(decisions)) == len(decisions)
        and all(
            not unresolved and jid in previous and previous[jid]["advice"] is None
            for jid in decisions
        ),
        "Cannot resolve receiving decision",
    )
    reviews = {previous[jid]["review"] for jid in decisions}
    disposition = (
        None
        if not reviews or None in reviews
        else (next(iter(reviews)) if len(reviews) == 1 else "mixed")
    )
    return dict(
        objective=record["objective"],
        receipt_sha256=record["receipt_sha256"],
        steps=rows,
        integrations=integrations,
        decision_jobs=decisions,
        disposition=disposition,
        applied=applied,
        dispatch_seconds=total(
            [s["dispatch_seconds"] for s in rows if s["state"] != "pending"]
        ),
        reserved_seconds=total([s["reserved_seconds"] for s in rows]),
        remaining_seconds=None
        if any(s["state"] == "running" for s in rows)
        else total([s["reserved_seconds"] for s in unresolved]),
    )


def main():
    from harness_lab.evidence.assignment_view import render

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assignment", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument(
        "--json", action="store_true", help="show full identities and links"
    )
    args = parser.parse_args()
    try:
        report = reconstruct(
            json.loads(args.assignment.read_bytes(), object_pairs_hook=_unique),
            args.receipt.read_bytes(),
        )
        print(
            json.dumps(report, indent=2, allow_nan=False)
            if args.json
            else render(report)
        )
    except ReplayError as exc:
        parser.error(str(exc))
    except (
        IndexError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        ValueError,
        OverflowError,
        RecursionError,
    ) as exc:
        parser.error(f"Cannot replay assignment ({type(exc).__name__})")


if __name__ == "__main__":
    main()
