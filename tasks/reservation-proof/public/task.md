Complete the six holes in Lib.antt, using AnTT, the proof language of Rattle.
For natural numbers with used <= cap, reserve must return the amount granted
and the resulting usage, in that order. Grant exactly min(cap - used, request)
and add that grant to used. There is no machine wraparound. For example,
reserve 9 7 8 gives booked 2 9 in decimal notation. A full store grants
zero, an exact fit grants the whole request, and an empty request does nothing.

Implement grant on free space and demand. Prove its result satisfies the given
Granted relation for every pair by completing certify. The wrapper, types,
clause patterns and all other source bytes are fixed. Replace each ? with
one expression of up to 200 ASCII characters on its existing line. Use only
spaces, parentheses, the variables in scope, z, s, plus, minus and grant.
Proof expressions may also use full, idle, grow and certify. Leave no holes.
Change only Lib.antt.

See GUIDE.md for syntax and an example. To check your work, send exactly
`antt check` as a standalone bash tool command. The Lab intercepts only this
exact command and runs a fresh offline type check and core proof recheck.
It is not a program on PATH. Explain the reasoning and what you checked
when submitting. No Rust build or additional test files are required.
