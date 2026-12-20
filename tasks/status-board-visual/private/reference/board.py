"""Portable status board renderer."""


_DISPLAY = (
    ("paused", "diamond"),
    ("busy", "triangle"),
    ("ready", "square"),
    ("idle", "plus"),
    ("offline", "circle"),
)


def render(entries):
    """Group entries by display position, retaining each group's input order."""
    groups = {state: [] for state, _ in _DISPLAY}
    for state, label in entries:
        groups[state].append(label)
    return [(glyph, label) for state, glyph in _DISPLAY for label in groups[state]]
