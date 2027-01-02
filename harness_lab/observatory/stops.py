"""Read-only classification of recorded Worker exits, shared by both Observatories."""

import re

from harness_lab.call_budget import MAX_CALLS


def context_limited_reply(report, limit, usage):
    """Require a strict cut below the already budgeted request, not a tie."""
    if not isinstance(report, dict) or not isinstance(usage, dict):
        return False
    # Worker applies the remaining total, per-call and optional checkpoint
    # ceilings before recording requested_completion_tokens.
    requested = report.get("requested_completion_tokens")
    capacity = report.get("capacity_tokens")
    safety = report.get("safety_tokens")
    prompt = report.get("input_tokens_after")
    if any(
        type(n) is not int or n < 0
        for n in (
            requested,
            capacity,
            safety,
            prompt,
            limit,
            report.get("effective_completion_tokens"),
            report.get("available_completion_tokens"),
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )
    ):
        return False
    return (
        0 < limit < requested
        and capacity - safety - prompt == limit
        and report["effective_completion_tokens"]
        == report["available_completion_tokens"]
        == limit
        and usage["prompt_tokens"] == prompt
        and usage["completion_tokens"] == limit
    )


def _receipt(path, read):
    """Missing or non-regular evidence cannot justify a more specific reason."""
    if path.is_symlink() or not path.is_file():
        return None
    return read(path)


def format_stop(root, end, retries, read):
    fallback = "harness", "format retries exhausted"
    # Bound the catalog read even if the archived configuration is broken.
    if (
        type(end) is not int
        or not 1 <= end <= MAX_CALLS
        or type(retries) is not int
        or not 2 <= retries <= min(end, 8)
    ):
        return fallback
    if (root / f"request-{end + 1:03d}.request.json").exists():
        return fallback
    caps = []
    bypasses = []
    cuts = 0
    for number in range(end - retries + 1, end + 1):
        request = root / f"request-{number:03d}"
        payload_path = request.with_suffix(".request.json")
        path = request.with_suffix(".response.bin")
        receipt = request.with_suffix(".repetition.json")
        if (
            any(p.is_symlink() for p in (payload_path, path, receipt))
            or not payload_path.is_file()
        ):
            return fallback
        if path.exists() and receipt.exists():
            return fallback
        if not path.exists():
            cut = _receipt(receipt, read)
            if (
                isinstance(cut, dict)
                and cut.get("event") == "reasoning_repetition_interrupted"
            ):
                cuts += 1
                continue
            return fallback
        response = _receipt(path, read)
        choices = response.get("choices") if isinstance(response, dict) else None
        if not (
            isinstance(choices, list)
            and len(choices) == 1
            and isinstance(choices[0], dict)
            and choices[0].get("finish_reason") == "length"
        ):
            return fallback
        payload = read(payload_path)
        report = _receipt(root / f"context-{number:03d}.json", read)
        if context_limited_reply(
            report,
            payload.get("max_tokens") if isinstance(payload, dict) else None,
            response.get("usage"),
        ):
            caps.append(payload["max_tokens"])
            bypasses.append(report.get("reset_bypassed"))
    if cuts == retries:
        return "harness", "reasoning loop interruptions exhausted retries"
    if cuts:
        return fallback
    if len(caps) == retries:
        reason = "reply context caps " + " → ".join(map(str, caps))
        labels = {
            "minimum remaining time": "below time floor",
            "no remaining model/tool/token allowance": "no continuation budget",
            "no allowance for checkpoint and continuation": "no checkpoint and continuation budget",
        }
        for recorded, label in labels.items():
            if all(b == recorded for b in bypasses):
                reason += f" · reset skipped ({label})"
        return "limit", reason
    return "harness", "repeated reply length stops"


def limit_reason(reason):
    if isinstance(reason, str):
        if re.fullmatch(r"Model request limit reached \(\d+/\d+\)", reason):
            return reason.lower()
        labels = {
            "Completion-token budget exhausted": "generated-token limit reached",
            "Tool-call budget exhausted": "tool-call limit reached",
            "Whole-stage wall deadline expired": "agent deadline reached",
            "Agent wall budget exhausted": "agent deadline reached",
            "No context headroom after observation policy": "context limit reached",
        }
        return labels.get(reason)


def delegated_stop(root, summary, read):
    """Explain an explicit terminal receipt independently of job and review status."""
    error = summary.get("agent_error")
    outcome = summary.get("agent_outcome")
    if isinstance(error, dict):
        status = error.get("type")
        if not isinstance(status, str) or not status:
            return None
        reason = (
            limit_reason(error.get("message")) if status == "DeadlineExceeded" else None
        )
        return {"status": status, "reason": reason}

    status = outcome.get("exit_status") if isinstance(outcome, dict) else None
    if not isinstance(status, str) or not status:
        return None
    reason = None
    if status == "RepeatedFormatError":
        usage = summary.get("usage")
        end = usage.get("calls") if isinstance(usage, dict) else None
        config = _receipt(root / "agent-config.json", read)
        retries = (
            config.get("max_consecutive_format_errors")
            if isinstance(config, dict)
            else None
        )
        _, reason = format_stop(root, end, retries, read)
    return {"status": status, "reason": reason}
