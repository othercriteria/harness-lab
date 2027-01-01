"""Append a receiver-supplied deployment observation to a reviewed delivery, offline."""

import argparse
import fcntl
import json
import re
from datetime import datetime
from pathlib import Path

from harness_lab.delegation.artifacts import (
    MAX_METADATA_BYTES,
    digest,
    encoded,
    read_file,
)
from harness_lab.delegation.delivery import validate
from harness_lab.delegation.job import STORE, atomic, job_path
from harness_lab.delegation.landing import landing_facts

HISTORY = "deployments.json"
LIMIT = 256 * 1024
IDENTITY = ("job_id", "review_sha256", "pr", "revision", "tree")
COMMON = {"environment", "deployment", "observed_at", "scope", "evidence"}
ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")


def _check(entry, files):
    if not isinstance(entry, dict) or set(entry) not in (
        COMMON | {"attestation"},
        COMMON | {"path", "sha256"},
    ):
        raise ValueError("Supply one attestation or one path and SHA-256")
    for field in COMMON:
        value = entry[field]
        if (
            field == "deployment"
            and value is None
            and entry.get("attestation") == "unavailable"
        ):
            continue
        if (
            not isinstance(value, str)
            or not value.strip()
            or not value.isprintable()
            or len(value) > 256
        ):
            raise ValueError(f"Invalid {field}")
        if field in ("environment", "deployment") and not ALIAS.fullmatch(value):
            raise ValueError(f"Use a short alias for {field}")
    if datetime.fromisoformat(entry["observed_at"]).tzinfo is None:
        raise ValueError("Observation time must include an offset")
    if "attestation" in entry:
        if entry["attestation"] not in ("passed", "failed", "unavailable"):
            raise ValueError("Invalid receiver attestation")
        return entry
    path = entry["path"]
    if not isinstance(path, str) or not files.get(path):
        raise ValueError("Expected a changed file present in the reviewed artifact")
    if not isinstance(entry["sha256"], str) or not re.fullmatch(
        "[0-9a-f]{64}", entry["sha256"]
    ):
        raise ValueError("Invalid receiver file digest")
    # Recompute at read time. The receiver supplies the measurement, never the verdict.
    return entry | {"matches": files[path] == entry["sha256"]}


def _history(root, delivery, raw):
    binding = {field: delivery[field] for field in IDENTITY}
    history = (
        json.loads(raw)
        if raw is not None
        else {"delivery": binding, "observations": []}
    )
    if (
        not isinstance(history, dict)
        or set(history) != {"delivery", "observations"}
        or history["delivery"] != binding
        or not isinstance(history["observations"], list)
    ):
        raise ValueError("Invalid history or delivery changed")
    review_raw = read_file(root, "review.json", limit=1024 * 1024)
    validate(delivery, root.name, digest(review_raw))
    review = json.loads(review_raw)
    artifact = review.get("artifact", "artifact")
    if artifact not in ("artifact", "reviewed-artifact"):
        raise ValueError("Invalid reviewed artifact")
    manifest = read_file(root, artifact + "/artifact.json", limit=MAX_METADATA_BYTES)
    if digest(manifest) != review["artifact_sha256"]:
        raise ValueError("Reviewed artifact changed")
    files = {c["path"]: c["after_sha256"] for c in json.loads(manifest)["changes"]}
    return history, files


def observations(root, delivery):
    """Project only local history. No delivery refresh, host probes or inference of currency."""
    try:
        raw = read_file(root, HISTORY, missing=True, limit=LIMIT)
        if raw is None:
            return []
        history, files = _history(root, delivery, raw)
        rows = [_check(entry, files) for entry in history["observations"]]
        return sorted(rows, key=lambda row: datetime.fromisoformat(row["observed_at"]))
    except (AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError):
        return {"error": "Deployment history needs reconciliation"}


def record(job_id, receipt, store=STORE):
    root = job_path(job_id, store)
    with (root / "delivery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        facts = landing_facts(job_id, store)
        delivery = validate(
            json.loads(read_file(root, "delivery.json", limit=32 * 1024)),
            job_id,
            facts["application"]["review_sha256"],
        )
        if not isinstance(receipt, dict) or any(
            receipt.get(key) != delivery[key] for key in ("pr", "revision")
        ):
            raise ValueError("Receipt must identify the checked PR and revision")
        entry = {k: v for k, v in receipt.items() if k not in ("pr", "revision")}
        raw = read_file(root, HISTORY, missing=True, limit=LIMIT)
        history, files = _history(root, delivery, raw)
        entries = history["observations"]
        for prior in entries:
            _check(prior, files)
        result = _check(entry, files)
        if entry not in entries:
            entries.append(entry)
            if len(encoded(history)) + 1 > LIMIT:
                raise ValueError("Deployment history full")
            atomic(root / HISTORY, history)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("receipt", type=Path, help="Receiver JSON file")
    args = parser.parse_args()
    try:
        data = read_file(args.receipt.parent, args.receipt.name, limit=8192)
        result = record(args.job, json.loads(data))
    except (
        AttributeError,
        KeyError,
        OSError,
        TypeError,
        ValueError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))
    if "matches" in result:
        print(
            "Recorded file comparison:", "match" if result["matches"] else "different"
        )
    else:
        print("Recorded receiver attestation:", result["attestation"])


if __name__ == "__main__":
    main()
