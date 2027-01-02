# Where a passing circuit runs out of time

Both Glimmer attempts later [passed the task and a boundary sweep](harder-worker.md#a-circuit-that-finishes-in-time).

[Terminal-Bench 2.1’s circuit task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/circuit-fibsqrt) asks for a circuit that computes the low 32 bits of the Fibonacci number at index `floor(sqrt(N))`. Two different limits matter. The circuit must fit in fewer than 32,000 lines, and the simulator reads its answer after 32,000 steps.

**The upstream reference earns full credit and fails at 52,441.** That is the first input with integer square root 229. The circuit still returns the value for index 228. The largest upstream input is 48,401, whose square root rounds down to 220. The tests also skip zero.

## Worker results

Each Worker got one warm attempt with 32K context, seed 24025, up to 256 requests and 131,072 completion tokens. Swift and stock Inkling used medium effort with DSpark 7. Varloop used three passes and zero reasoning budget. DaisyRose used medium effort with MTP 2. Agent and verifier times exclude server loading and prefix warmup.

| Worker | Agent | Verifier | Requests | Outcome | Reward | Extra cases |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Swift Inkling | 186.0 s | 6.3 s | 9 | Repeated reasoning | 0 | 2/25 |
| Stock Inkling | 585.2 s | 6.2 s | 6 | Reply length | 0 | 2/25 |
| Varloop | 3,511.5 s | 6.2 s | 124 | Reported blocked | 0 | 2/25 |
| DaisyRose | 1,711.4 s | 6.2 s | 56 | Completion budget | 0 | 2/25 |

**All four Workers left the starter circuit byte for byte unchanged.** It halves the input, which happens to give the right answer at 0 and 2 in the extra cases.

**The same exit label hid two different failures.** Swift recovered from two [reasoning interruptions](worker-recovery.md) and compiled the simulator. Three more interruptions in a row exhausted Worker’s format retries. Stock reached the reply limit three times without an exact repetition alert. Each time it returned only reasoning. Those three replies used 71,550 tokens. Both attempts ended with `RepeatedFormatError` and neither produced a handoff.

**Varloop repeated work in two ways.** It ran the same Python calculation 57 times in a row, always getting the correct residue for index 141. That took 104 seconds between the first and last results. The first checkpoint reply hit its length limit. After a successful repair and context reset, Varloop switched to searching for a period of the recurrence.

The [exact repeat diagnostic](repeated-actions.md) found no further run of three matching commands. But 40 searches differed only in the upper bound of a Python loop. Each started at 1. We excluded one more call that also changed the output pipeline.

| Result within those 40 searches | Calls | Command time |
| --- | ---: | ---: |
| Completed a wider search than before | 3 | 175.7 s |
| Searched wholly inside an already completed range | 21 | 1,156.8 s |
| Timed out under the command’s own 115-second limit | 16 | 1,840.1 s |

The 40 calls took 90% of the agent phase. The largest possible index is 65,535. A longer period cannot reduce that index. The Worker kept looking even after ruling out periods below 300 million. It accurately reported that it had no solution and about 95 seconds left, but the evidence points to a failed search strategy. Similar-looking commands in other tasks can change state. This example supports measuring repeated work by time before deciding whether to intervene.

**DaisyRose used its full 131,072-token allowance.** Seven checkpoint requests and six repairs each hit their 2,048-token cap, consuming 26,624 tokens without saving a single summary. Only 362 tokens remained after the seventh checkpoint, so Worker skipped that repair. Across the attempt, 25 of 55 tool calls referenced `/history`. This gives us a concrete case for [varying effort at checkpoints](https://github.com/othercriteria/harness-lab/issues/144). It leaves open whether a better summary would have led to a circuit.

All four trials reached the verifier. None of the agent or verifier resource receipts recorded a denial or a leftover container. One attempt per recipe shows how these attempts failed. It gives little evidence about their relative chances of success.

## Why 228?

The reference builds a small CPU out of gates. It runs a 46-instruction program with a binary search for the root followed by a Fibonacci loop. We decoded the instruction words as data and modeled one instruction per 16 simulator steps. This predicts all 25 supplemental outputs and all 18 observations in a separate timing probe.

Near the failure, the program uses 633 of about 2,000 instructions before the Fibonacci loop. Each iteration takes six instructions and updates the output on the third. That leaves enough time for 228 updates. We tested this explanation by changing just the step count in a disposable simulator copy.

| Input | Required index | Standard 32,000 steps | Diagnostic 64,000 steps |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 1 | 1 |
| 52,440 | 228 | 2,080,283,312 ✓ | 2,080,283,312 ✓ |
| 52,441 | 229 | 2,080,283,312 | 1,367,285,497 ✓ |
| 52,900 | 230 | 2,080,283,312 | 3,447,568,809 ✓ |
| 65,535 | 255 | 2,080,283,312 | 2,611,064,153 |

Extra time fixes the answers at 52,441 and 52,900. It cannot fix the search interval, which excludes 255 and larger roots. At 65,535 the longer run returns the residue for index 254. The loop also updates once before checking whether to stop, so it returns 1 at zero. Only the original simulator counts for scoring.

## What the public files establish

The prose mentions stdin, but the examples and simulator use a command-line argument. A comment describes the opposite bit order from the shifts in the code. We followed the executable behavior, with unsigned 32-bit inputs and the least significant bit first. We left the public files unchanged.

A fresh reviewer saw only the public brief, simulator and example. Its sealed first submission used 7,818 gates. It computed the root two input bits at a time, then used feedback to reuse a fast-doubling circuit for the sixteen root bits. That first submission passed all three upstream tests and all 25 extra cases. The Workers never saw it.

The [supplemental replay](audit_circuit.py) covers zero, both examples, square boundaries and large unsigned values. The reference passed 6 of 25. We selected these cases to stress boundaries. The pass fraction says little about accuracy on random inputs. We checked the expected residues with both a linear recurrence and fast doubling.

## Reproduction

Follow the [setup and warm attempt guide](README.md#set-up-a-task-by-name) with a fresh bulk directory.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" circuit-fibsqrt
```

Append `circuit-fibsqrt worker --profile PROFILE --seed 24025` to the restoring `pair.py` command using the profiles in the [panel receipt](../../results/harbor-circuit-fibsqrt.json). Each phase has a 3,600-second ceiling. The agent starts with a sample circuit. The separate offline verifier starts without it, receives only `/app/gates.txt` and recompiles its own simulator. The reference, no-op and scripted transfer controls earned 1, 0 and 0.

For supplemental checks, use a new offline verifier container with a writable, empty working directory at `/app`. Mount the transferred circuit read-only as `/app/gates.txt` and the replay script read-only as `/audit.py`. Run `python3 -IB /audit.py` there with resource limits. The script builds the original simulator and launches a fresh process per input. Treat even a text circuit as untrusted input to native code.

This is the Lab’s 25th task from the pinned 89-task release, following [portfolio optimization](portfolio-optimization.md).
