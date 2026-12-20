# Trace the switchyard

Implement `walk(start, commands)` in `switchyard.py`. Change only that file.
Read the two arrow diagrams in `routes.png`. The upper diagram is red and
the lower one is blue. Follow the arrowhead from source to destination.
Each state has exactly one outgoing arrow per color.

The start is one of the strings A through F. The commands are a string
containing only the characters below. Process them from left to right.

- `r` or `b` follows the red or blue arrow from the current state.
- `u` undoes the most recent move still in history, removing that move.
  It does nothing when history is empty.
- `|` clears the undo history without moving.

Start with empty history on every call. Return a string containing the
start followed by the state after **every** command, including no-ops and
history clears. Undo never erases characters already returned in the trace.
Use portable Python with no runtime file reads or external dependencies.

Run `python -m unittest discover -s tests`. Also check a route of your own
that uses both colors. Report what you verified.
