"""Read Harbor's pi projection without treating a session summary as a reply."""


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


def tokens(metrics, field):
    value = metrics.get(field) if isinstance(metrics, dict) else None
    return value if type(value) is int and value >= 0 else None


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
    usage = [tokens(item.get("metrics"), "completion_tokens") for item in tail]
    return {
        "kind": kind,
        "step": index + 1,
        "trailing_compactions": len(tail),
        "trailing_output_tokens": sum(usage) if None not in usage else None,
        "total_output_tokens": tokens(totals, "total_completion_tokens"),
    }
