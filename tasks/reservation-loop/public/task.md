Prove that two implementations of a reservation grant agree, using AnTT.
All counts are natural numbers without wraparound. Given free space f
and demand q, grant exactly min(f, q). The existing loop consumes one
unit of both counts at a time, counting granted units in its last argument.
For example, loop 3 5 0 and grant 3 5 must both give 3 in decimal notation.

Complete grant by replacing each ? with one expression on its line.
Use only z, s, the clause variables and recursive calls to grant there.
Then prove the fixed theorem certify for every f and q. Replace the
entire line `-- proof` with your own AnTT equations for certify.
Replace the line `-- helpers` with any needed helper proofs, or a blank
line. Design your own case splits. See GUIDE.md for syntax.

Change only Lib.antt and keep all other bytes fixed, including the final
newline. This checker accepts a small subset of AnTT.

- Helper names are lemma, other and extra. Use each at most once for a
  definition. A helper signature has the form
  `lemma : (x y : Count) → Same ... ...` with one to five distinct
  single lowercase letter binders (except s and z). Follow the signature
  with equations for that name. Use the Unicode arrow and spacing shown.
- Write one equation per line, starting with its name at column one.
  Use a single space on each side of =. In patterns and expressions
  use only single lowercase letter variables (except s and z), the names in Lib.antt,
  your helper names, ASCII spaces and parentheses. Use the same vocabulary
  for the two count expressions in each helper signature. No comments,
  holes, additional declarations or tactics. Blank lines are fine.
- At most 4096 bytes total and 400 bytes per line. No imports or libraries.

Send exactly `antt check` as a standalone bash tool command for a fresh
offline check and core proof recheck. The Lab intercepts that command.
It is not on PATH. Explain the proof idea and what you checked at submission.
