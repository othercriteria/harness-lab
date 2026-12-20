# Repair the status board

The board design changed. Repair only `board.py` to match `board.png`.
The top row is the legend. Its five glyphs, from left to right, stand for
`busy`, `idle`, `offline`, `paused`, `ready`, respectively.
The bottom row shows the required display order from left to right
when each state occurs once. Read both rows from the supplied example.

Keep `render(entries)` as a portable Python standard library function.
It receives a list of (state, label) pairs. States are the five strings
above. Labels are arbitrary strings. Return a new list of (glyph, label)
tuples, grouped in display order and preserving input order within each
state. Include every entry, even identical duplicates. Leave the input
unchanged. Use these exact glyph names: `circle`, `diamond`, `plus`,
`square`, `triangle` (pointing up). Do not read files at runtime.

Run `python -m unittest discover -s tests`. Check a changed selection
of your own as well. Report what you verified.
