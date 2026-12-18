"""Find matching public contracts using small local receipts, never trial traces."""

import json
import re
from functools import lru_cache
from typing import NamedTuple

from harness_lab.delegation.artifacts import digest, encoded, read_file
from harness_lab.delegation.job import validate_session_id
from harness_lab.observatory.costs import number
from harness_lab.observatory.jobs import delivery_record, review_label

DELEGATE = re.compile(r"delegate-([0-9a-f]{32})")
SHA = re.compile(r"[0-9a-f]{64}")
UNAVAILABLE = (OSError, ValueError, TypeError, RecursionError)


class Job(NamedTuple):
    label: str | None
    package: str | None
    request_hash: str | None


def _read(store, path):
    data = json.loads(read_file(store, path, limit=1024 * 1024))
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    return data


def _sha(value):
    return value if isinstance(value, str) and SHA.fullmatch(value) else None


def _stamp(store, path):
    # Check directory aliases even on cache hits. read_file also opens every
    # component without following links on misses.
    target = store / path
    if (
        store.is_symlink()
        or target.parent.parent.is_symlink()
        or target.parent.is_symlink()
    ):
        raise ValueError("Aliased registry directory")
    s = target.lstat()
    return s.st_dev, s.st_ino, s.st_ctime_ns, s.st_mtime_ns, s.st_size


@lru_cache(maxsize=4096)
def _job(store, identifier, stamp):
    state = _read(store, f"jobs/{identifier}/state.json")
    if state.get("job_id") != identifier:
        raise ValueError("Job identity mismatch")
    label = state.get("label")
    return Job(
        label if isinstance(label, str) and 0 < len(label) <= 120 else None,
        _sha(state.get("package_id")),
        _sha(state.get("request_sha256")),
    )


def lookup(store, name):
    match = DELEGATE.fullmatch(name)
    if match:
        try:
            return _job(store, match[1], _stamp(store, f"jobs/{match[1]}/state.json"))
        except UNAVAILABLE:
            pass
    return None


@lru_cache(maxsize=4096)
def _package(store, package, stamp):
    # Authenticate the package record itself. Do not traverse its runtime,
    # consult the current recipe registry or cache the private file manifest.
    record = _read(store, f"packages/{package}/package.json")
    if digest(encoded(record)) != package:
        raise ValueError("Package identity mismatch")
    admission = record.get("admission")
    if not isinstance(admission, dict) or admission.get("approved") is not True:
        raise ValueError("Missing admission")
    contract = admission.get("public_contract_sha256")
    if not _sha(contract):
        raise ValueError("Invalid public contract")
    profile = record.get("profile")
    return contract, profile if isinstance(profile, str) and len(
        profile
    ) <= 256 else None


def _identity(store, job):
    if job and job.package:
        try:
            path = f"packages/{job.package}/package.json"
            return _package(store, job.package, _stamp(store, path))
        except UNAVAILABLE:
            pass
    return None, None


def _session(store, identifier, job):
    try:
        request = _read(store, f"jobs/{identifier}/request.json")
        if (
            request.get("package_id") == job.package
            and digest(encoded(request)) == job.request_hash
        ):
            validate_session_id(request.get("session_id"))
            return request["session_id"]
    except UNAVAILABLE:
        pass
    return None


def _attempt(store, name, job, profile):
    identifier = name.removeprefix("delegate-")
    try:
        record = _read(store, f"jobs/{identifier}/result.json")
    except UNAVAILABLE:
        record = {}
    result = record.get("result")
    result = result if isinstance(result, dict) else {}
    clean = result.get("clean_agent_completion")
    # Artifact collection may fail after a recorded Worker handoff.
    evidence = record.get("trial_evidence")
    if clean is None and isinstance(evidence, dict):
        clean = evidence.get("clean_agent_completion")
    review = review_label(name, store)
    delivery = None
    if review and review.endswith(" · applied to checkout"):
        receipt = delivery_record(store / "jobs" / identifier)
        if receipt and "error" not in receipt:
            delivery = {k: receipt[k] for k in ("pr", "state", "observed_at")}
            delivery["head_changed"] = receipt["head"] != receipt["revision"]
    return {
        "run": name,
        "label": job.label,
        "profile": profile,
        "session_id": _session(store, identifier, job),
        "worker_seconds": number(result.get("worker_task_seconds")),
        "clean": clean if type(clean) is bool else None,
        "review": review,
        "delivery": delivery,
    }


def related(store, name, index):
    """Equality of admitted public contracts says nothing about retry intent."""
    contract, _ = _identity(store, lookup(store, name))
    if not contract:
        return None
    matches = []
    for other, _ in sorted(index, key=lambda item: (-item[1], item[0])):
        job = lookup(store, other)
        candidate, profile = _identity(store, job)
        if candidate == contract:
            matches.append((other, job, profile))
    if len(matches) < 2 or not any(row[0] == name for row in matches):
        return None
    return {
        "public_contract_sha256": contract,
        "attempts": [_attempt(store, *row) for row in matches],
    }
