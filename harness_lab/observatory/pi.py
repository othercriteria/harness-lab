"""Read Harbor's pi projection without treating a session summary as a reply."""

import json
import math


def extra(step):
    fields = step.get("extra") if isinstance(step, dict) else None
    return fields if isinstance(fields, dict) else {}


def compaction(step):
    return extra(step).get("pi_event_type") == "compaction"


def last_message_index(steps):
    """Only skip explicitly marked summaries. Never search past a later turn."""
    for index in reversed(range(len(steps))):
        if not compaction(steps[index]):
            return index
    return None


def stop_reason(step):
    fields = extra(step)
    if (
        isinstance(step, dict)
        and step.get("source") == "agent"
        and not step.get("is_copied_context")
        and not fields.get("pi_event_type")
    ):
        return fields.get("stop_reason")
    return None


def count(metrics, field):
    value = metrics.get(field) if isinstance(metrics, dict) else None
    return value if type(value) is int and value >= 0 else None


def rejected_prompt(receipt):
    """llama.cpp reports both counts on a rejected prompt, before generation."""
    if not isinstance(receipt, dict) or receipt.get("status") != 400:
        return None
    try:
        error = json.loads(receipt.get("body"))["error"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    if not isinstance(error, dict) or error.get("type") != "exceed_context_size_error":
        return None
    size = count(error, "n_prompt_tokens")
    limit = count(error, "n_ctx")
    if size and limit and size > limit:
        return f"prompt exceeds context window ({size:,} > {limit:,} tokens)"
    return None


def continuation(steps, receipt):
    """Locate a recorded reopen. Request counts aren't trajectory indices."""
    if not isinstance(receipt, dict) or receipt.get("trigger") != "empty_length_stop":
        return None
    prompt = receipt.get("prompt")
    prior = count(receipt, "prior_calls")
    limit = count(receipt, "max_calls")
    seconds = receipt.get("seconds_remaining")
    if (
        not isinstance(prompt, str)
        or not prompt.strip()
        or not prior
        or not limit
        or prior >= limit
        or type(seconds) not in (int, float)
        or not 0 < seconds < math.inf
    ):
        return None
    matches = [
        i
        for i, s in enumerate(steps)
        if s.get("source") == "user"
        and s.get("message") == prompt
        and not s.get("is_copied_context")
    ]
    if len(matches) != 1:
        return None
    resume = matches[0]
    cutoff = last_message_index(steps[:resume])
    if cutoff is None or stop_reason(steps[cutoff]) != "length":
        return None
    return {
        "cutoff_step": cutoff + 1,
        "prompt_step": resume + 1,
        "calls_left": limit - prior,
        "seconds_left": seconds,
    }


def ending(steps, totals):
    """Describe a recorded ending independently of process exit or grade."""
    index = last_message_index(steps)
    if index is None:
        return None
    step = steps[index]
    reason = stop_reason(step)
    text = step.get("message")
    if (
        reason == "stop"
        and isinstance(text, str)
        and text.strip()
        and not step.get("tool_calls")
    ):
        kind = "answer"
    elif reason == "length":
        kind = "length"
    else:
        return None
    tail = steps[index + 1 :]
    usage = [count(item.get("metrics"), "completion_tokens") for item in tail]
    return {
        "kind": kind,
        "step": index + 1,
        "trailing_compactions": len(tail),
        "trailing_output_tokens": sum(usage) if None not in usage else None,
        "total_output_tokens": count(totals, "total_completion_tokens"),
    }
