Complete the nine holes in Lib.antt using AnTT, the proof language of Rattle.
For natural numbers with used <= cap, reserve must return the amount granted
and the resulting usage, in that order. Grant exactly min(cap - used, request)
and add that grant to used. There is no machine wraparound.

Implement grant on free space and demand. In single, prove it satisfies
Granted for all input pairs. Then prove the batching law in certify.
The fixed tally function grants request a, then grants b out of the remaining
space and adds the two grants. Prove that this total satisfies Granted for
a single request of a + b with the original free space. For example, with
seven free slots and requests of four and five, tally must give seven.
Include empty requests, exact fits and full stores in the proof.

Change only Lib.antt. Replace each ? with one expression of up to 200 ASCII
characters on its existing line. Leave all other bytes fixed. Use only
spaces, parentheses, variables in scope, z, s, plus, minus and grant.
Proof expressions may also use full, idle, grow, single, tally and certify.
Leave no holes.

See GUIDE.md for syntax and an example. To check your work, send exactly
`antt check` as a standalone bash tool command. The Lab intercepts only this
exact command and runs a fresh offline type check and core proof recheck.
It is not a program on PATH. Explain the reasoning and what you checked
when submitting. No Rust build or additional test files are required.
