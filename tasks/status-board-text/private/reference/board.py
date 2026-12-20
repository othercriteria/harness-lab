"""Portable status board renderer."""

_DISPLAY_ORDER = (
    ("paused", "diamond"),
    ("busy", "triangle"),
    ("ready", "square"),
    ("idle", "plus"),
    ("offline", "circle"),
)


def render(entries):
    """Group labels by board position, preserving order within each state."""
    groups = {state: [] for state, _ in _DISPLAY_ORDER}
    for state, label in entries:
        groups[state].append(label)
    return [
        (glyph, label)
        for state, glyph in _DISPLAY_ORDER
        for label in groups[state]
    ]
