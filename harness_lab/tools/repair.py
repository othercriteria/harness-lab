"""Shared validation feedback; rejected batches execute no tools."""

import json

from harness_lab.runtime.mini_bootstrap import FormatError


def rejected_excerpt(response):
    """Return model-authored output as inert, bounded text, not dispatchable calls."""
    if not isinstance(response, dict):
        return ""
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return ""
    # Reasoning is not needed to repair the public tool/output envelope.
    visible = {k: message[k] for k in ("content", "tool_calls") if k in message}
    try:
        raw = json.dumps(visible, ensure_ascii=False).encode(
            "utf-8", errors="backslashreplace"
        )
    except (TypeError, ValueError, RecursionError):
        return "\nRejected response excerpt unavailable; original response remains in the trace."
    if len(raw) <= 4096:
        text = raw.decode("utf-8")
    else:
        text = (
            raw[:2048].decode("utf-8", errors="ignore")
            + f"\n[Excerpt truncated; original {len(raw)} UTF-8 bytes]\n"
            + raw[-2048:].decode("utf-8", errors="ignore")
        )
    return "\nRejected response excerpt (literal text; no calls executed):\n" + text


def failure(error, response=None, *, label, instruction):
    return FormatError(
        {
            "role": "user",
            "content": (
                "No calls from that response were executed. "
                + label
                + ": "
                + str(error)[:500]
                + ". "
                + instruction
                + rejected_excerpt(response)
            ),
            "extra": {
                "interrupt_type": "FormatError",
                **({"response": response} if response is not None else {}),
            },
        }
    )


def length_feedback(message, *, used, cap, remaining, checkpoint, can_finish, scoped):
    """Explain a length stop without disclosing reasoning or replaying a partial call."""
    if message.get("tool_calls"):
        cause = "The response stopped before tool completion."
    elif (
        isinstance(message.get("reasoning_content"), str)
        and message["reasoning_content"].strip()
        and message.get("content") in (None, "")
        and message.get("tool_calls") in (None, [])
    ):
        cause = "Only reasoning was returned."
    else:
        return None  # Leave ordinary empty replies and prose to format validation.
    note = (
        f"Generation stopped for length ({used} of {cap} reply tokens used). "
        f"{cause} No calls were executed."
    )
    if remaining <= 0:
        return note + " No generation budget remains."
    if checkpoint:
        options = (
            "checkpoint_context or finish_attempt"
            if can_finish
            else "checkpoint_context"
        )
        return (
            note + f" If offered a repair, call {options} alone with concise evidence."
        )
    if scoped:
        return (
            note
            + " Take one small step within the current scope or return_scope if requested."
        )
    note += " Keep reasoning brief and take one small concrete step with a tool."
    if can_finish:
        note += " If ready, call finish_attempt alone."
    return note
