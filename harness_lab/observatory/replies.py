"""Presentation helpers for the read-only Worker reply viewer."""

from collections.abc import Mapping

MAX_DISPLAY_CHARS = 24_000
_HEAD_CHARS = MAX_DISPLAY_CHARS // 2
_TAIL_CHARS = MAX_DISPLAY_CHARS - _HEAD_CHARS


def _preview_field(value):
    """Return ``(display_text, omission_or_None)`` for one field."""
    if not isinstance(value, str):
        return "", None
    if len(value) <= MAX_DISPLAY_CHARS:
        return value, None

    omitted = len(value) - MAX_DISPLAY_CHARS
    unit = "character" if omitted == 1 else "characters"
    marker = f"[{omitted} {unit} omitted from display]"
    display = f"{value[:_HEAD_CHARS]}\n{marker}\n{value[-_TAIL_CHARS:]}"
    omission = {"original_chars": len(value), "omitted_chars": omitted}
    return display, omission


def reply_preview(message):
    """Keep both ends of each reply field. Leave generation status to the caller."""
    if not isinstance(message, Mapping):
        message = {}
    result = {}
    for field, source in (("content", "content"), ("reasoning", "reasoning_content")):
        result[field], omission = _preview_field(message.get(source))
        if omission:
            result.setdefault("display_omissions", {})[field] = omission
    return result
