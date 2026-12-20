"""Pure projection of scope and context event receipts.

Assumes the caller has already admitted ``name`` as a ``SCOPE_EVENT`` or
``CONTEXT_EVENT`` filename. Performs no I/O and does not mutate ``receipt``.
"""

import re


def reset_counts(measurement, context):
    """Project rendered input counts only when the post-reset request agrees."""
    if not isinstance(measurement, dict) or not isinstance(context, dict):
        return None

    before = measurement.get("input_tokens_before_reset")
    after = measurement.get("input_tokens_after_reset_and_notices")
    reclaimed = measurement.get("rendered_tokens_reclaimed")
    measurement_digest = measurement.get("wire_sha256")

    context_after = context.get("input_tokens_after")
    context_digest = context.get("wire_sha256")

    if not all(
        type(n) is int and 0 <= n < 2**53 for n in (before, after, context_after)
    ):
        return None
    if type(reclaimed) is not int or reclaimed != before - after:
        return None
    if not isinstance(measurement_digest, str) or not re.fullmatch(
        "[0-9a-f]{64}", measurement_digest
    ):
        return None
    if measurement_digest != context_digest or after != context_after:
        return None
    return dict(before=before, after=after, reclaimed=reclaimed)


def _reset_state(receipt):
    checkpoint = receipt.get("summary_checkpoint")
    if checkpoint is None:
        return "context reset / no summary"
    status = checkpoint.get("status") if isinstance(checkpoint, dict) else None
    if status == "retained":
        return "context reset / summary retained (unverified)"
    if status == "fallback_without_summary":
        return "context reset / no summary"
    return "context reset / summary status unknown"


def _context_state(name, receipt):
    status = receipt.get("status", "unknown")
    if not isinstance(status, str):
        status = "unknown"
    state = {
        "requested": "checkpoint requested",
        "valid_response": "checkpoint accepted / unverified memory",
        "rejected_response": "checkpoint rejected",
        "offered": "checkpoint repair offered",
        "skipped": "checkpoint repair skipped",
        "bypassed": "context reset bypassed",
        "refused": "context reset refused",
    }.get(status, status)
    if status == "valid_response" and receipt.get("accepted_tool") == "finish_attempt":
        state = "final handoff accepted for dispatch / unverified"
    if "-repair-" in name and status == "requested":
        state = "checkpoint repair requested"
    if name.startswith("fresh-context-") and status == "applied":
        state = _reset_state(receipt)
    return state


def project(name, at, receipt):
    reason = receipt.get("reason")
    if name == "continuation.json":
        phase = "continuation"
        state = "sealed continuation / retained workspace"
        reason = f"{receipt.get('case')} · {receipt.get('arm')} view"
    elif name.startswith("scope-"):
        phase = "scope"
        # A scope can also return into a fresh or full view.
        state = (
            "scope entry rejected"
            if name.startswith("scope-entry-rejected-")
            else "scope returned / return remains unverified"
        )
    else:
        phase = "reset" if name.startswith("fresh-context-") else "checkpoint"
        state = _context_state(name, receipt)
        reason = receipt.get("error") or reason or receipt.get("trigger")
    return {
        "id": name.removesuffix(".json"),
        "at": at,
        "kind": "context",
        "phase": phase,
        "state": state,
        "reason": reason,
        "lifecycle": receipt,
        "artifact": name,
    }
