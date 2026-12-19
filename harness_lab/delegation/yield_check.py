"""One receiver-authorized, isolated check between two independent reviews.

The caller owns the private plan, the locked journal directory and the exact
candidate projection. The only model-controlled operation is a menu choice.
"""

import re
import time

from harness_lab.delegation.artifacts import digest, encoded, read_file
from harness_lab.delegation.job import atomic, read
from harness_lab.evidence.contract import bounded_text, require_fields
from harness_lab.runtime.sandbox import Runtime

# Includes sandbox setup, its 5 s supervision margin and ordinary cleanup.
CHECK_SLOT = 15
CHECK_TIMEOUT = 4


def menu(plan):
    entries = plan["checks"]
    if not isinstance(entries, dict) or not 1 <= len(entries) <= 16:
        raise ValueError("Expected 1 to 16 receiver checks")
    descriptions = {}
    for name, check in entries.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name) or name == "none":
            raise ValueError("Invalid check name")
        require_fields(check, ("description", "sha256", "audience"), "check")
        bounded_text(check["description"], 1024, "description")
        if not re.fullmatch("[0-9a-f]{64}", check["sha256"]):
            raise ValueError("Invalid checker digest")
        if check["audience"] not in ("receiver", "return"):
            raise ValueError("Unknown audience")
        descriptions[name] = check["description"]
    return descriptions


def outcome(result):
    """Only a reserved exit code means a negative observation."""
    if result is None:
        return "missing"
    if (
        result.get("stopped_by") is not None
        or result.get("final_quiescence", {}).get("verified") is not True
        or type(result.get("returncode")) is not int
    ):
        return "checker_error"
    if result["returncode"] == 0 and result.get("ok") is True:
        return "passed"
    if result["returncode"] == 10 and result.get("ok") is False:
        return "failed"
    return "checker_error"


def observe(root, plan, first, tree, check_dir, latest_start):
    """At most one dispatch. Never guess whether an interrupted launch happened."""
    request = first["report"]
    if request["candidate"] != plan["subject"]["artifact_sha256"]:
        raise ValueError("Request concerns another candidate")
    key = request["check"]
    check = plan["checks"].get(key)
    binding = digest(
        encoded(
            dict(subject=plan["subject"], files=plan["files"], first=first, check=check)
        )
    )
    path = root / "observation.json"
    saved = read(path) if path.exists() else None
    if saved and (saved["binding"] != binding or saved["check"] != key):
        raise ValueError("Stale observation")
    intent = root / "check-intent.json"
    prefix = root / "check"
    if intent.exists():
        if read(intent)["binding"] != binding:
            raise ValueError("Stale check intent")
    else:
        if saved:
            if saved["outcome"] not in ("declined", "denied", "insufficient_time"):
                raise ValueError("Observation without dispatch")
            return saved
        if key == "none":
            reason = "declined"
        elif not check or check["audience"] != "return":
            reason = "denied"
        elif time.monotonic() > latest_start:
            reason = "insufficient_time"
        else:
            reason = None
        if reason:
            receipt = dict(binding=binding, check=key, outcome=reason, seconds=0)
            atomic(path, receipt)
            return receipt
        # Resolve only a validated receiver key, never an argument or path
        # supplied in the question or predictions.
        menu(plan)
        code = read_file(check_dir, key + ".py", limit=65536)
        if digest(code) != check["sha256"]:
            raise ValueError("Checker changed")
        private = root / "evaluation"
        private.mkdir(exist_ok=True)
        (private / "check.py").write_bytes(code)
        runtime = Runtime()
        start = time.monotonic()
        if start > latest_start:
            raise TimeoutError("No time for check with return reserved")
        atomic(
            intent, dict(binding=binding, started=start, reserved_seconds=CHECK_SLOT)
        )
        try:
            runtime.sandbox(
                tree,
                dict(
                    mode="grade",
                    argv=["/bin/python3", "-IBS", "/evaluation/check.py"],
                    timeout=CHECK_TIMEOUT,
                ),
                prefix,
                evaluation=(private, "/evaluation"),
            )
        except (RuntimeError, OSError, ValueError) as exc:
            # Transport failure is independent of the candidate. Require
            # verified cleanup below before returning even this coarse status.
            atomic(root / "transport.json", dict(error=type(exc).__name__))
        atomic(root / "elapsed.json", time.monotonic() - start)

    # Runtime finalizes the scope before it writes the optional process result.
    # After a crash only those durable files can establish what finished.
    cleanup = (
        read(prefix.with_suffix(".cleanup.json"))
        if prefix.with_suffix(".cleanup.json").exists()
        else {}
    )
    if (
        cleanup.get("verified") is not True
        or cleanup.get("owned_process_reaped") is not True
        or cleanup.get("finalization_errors") != []
    ):
        raise RuntimeError(
            "Unverified check cleanup. Reconcile the scope before return"
        )
    result_path = prefix.with_suffix(".result.json")
    result = read(result_path, limit=4 * 1024 * 1024) if result_path.exists() else None
    elapsed = root / "elapsed.json"
    receipt = dict(
        binding=binding,
        check=key,
        outcome="checker_error"
        if (root / "transport.json").exists()
        else outcome(result),
        seconds=read(elapsed) if elapsed.exists() else None,
        result_sha256=digest(result_path.read_bytes()) if result is not None else None,
        cleanup_sha256=digest(encoded(cleanup)),
        checker_sha256=check["sha256"],
    )
    if saved is not None:
        if saved != receipt:
            raise ValueError("Observation differs from archived check")
        return saved
    atomic(path, receipt)
    return receipt
