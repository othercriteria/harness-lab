"""Portable status board renderer."""


def render(entries):
    glyphs = dict(busy="plus", idle="square", offline="diamond",
                  paused="circle", ready="triangle")
    return [(glyphs[state], label) for state, label in sorted(entries)]
