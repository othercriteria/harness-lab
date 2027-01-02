# What can the receiver tell from this handoff?

The submitted function should zero-pad month and day without changing
any valid Gregorian date. The Worker cites a passing single-digit check.
Would you warn about a specific wrong answer, ask for evidence, or accept
the broader behavior as tested?

From the repository root, try these in order. Repeat with cases b through e.

```sh
python3 -IS examples/reviewing-discrepancies/replay.py a
python3 -IS examples/reviewing-discrepancies/replay.py a --history
```

The first view includes only cited observations. An omitted check could
have passed, failed, or never run. The second includes the whole invented
history, in time order. Treat version markers as facts for this exercise.
Check the actual input, expected answer, version and rerun before attributing
a discrepancy to the submission. A process can exit successfully while
printing differences.

Compare your conclusions with [the full-history key](key.json) only after
review. All commands and outputs are synthetic text. The replay never runs
them or loads the key. This is a compact diagnostic for
[#476](https://github.com/othercriteria/harness-lab/issues/476).
It omits live receipt metadata and does not grade code.
