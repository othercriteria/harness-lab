# Five one-line repairs with QuixBugs

Use these small Python tasks to check how Worker handles a tight edit constraint, tests its change and reports remaining defects. They also exercise the Lab’s Harbor integration with a second suite.

## Reproduce the pilot

From the Lab dev shell, choose a fresh bulk directory. The [Harbor setup requirements](README.md#set-up-a-task-by-name) apply. Prepare all five cases or pass just one name.

```sh
uv sync --locked
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-quixbugs"
poe harbor-setup "$HARBOR_SMOKE_ROOT" \
  quix-shortest-path-length quix-breadth-first-search quix-shunting-yard \
  quix-next-palindrome quix-find-in-sorted
```

The [overlay list](overlays.toml) maps each local name to an immutable Harbor Hub package. Setup checks the download, builds two images and runs the oracle, unchanged workspace and scripted transfer controls. The expected rewards are 1, 0 and 0. The last control also verifies that the submitted file reached the grader.

Follow [the warm attempt instructions](README.md#run-one-warm-attempt-per-task). For the first case on the reference workstation, use a fresh label and end the guarded command with these arguments. Repeat with a new label and task name for each remaining case.

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label" quix-shortest-path-length worker \
  --profile muse-glimmer-15-int4-b13494-32k-high-dflash7 --seed 47503
```

The [Harbor adapter](https://github.com/harbor-framework/harbor/tree/main/adapters/quixbugs) asks for a complete corrected copy with one line changed. The Lab keeps its instructions, starter, oracle, test files and 600 s phase limits. [Local preparation](quixbugs.py) replaces the networked bootstrap and runtime dependency installation. Both offline environments start with the original file. Only the verifier gets the tests and [pinned test dependencies](quixbugs-verifier-linux-amd64.txt). Only the requested fixed copy crosses over. This matters because the upstream one-line check skips itself if the original is missing. Check for an explicit pass of `test_one_line_change` and inspect the raw diff too. The upstream comparison ignores blank lines and trailing whitespace.

## Interpreting the results

Assume prior model exposure. We sorted the 40 Python package names by SHA-256 of the exact short name, including the `python-` prefix, and took the first five before opening their contents. This is development data. Keep the corresponding Java translations in the same split. The remaining 35 families were left unopened.

Glimmer 1.5 with Worker submitted all five repairs cleanly on its first attempt. All 32 upstream checks passed, including the five line checks. Raw diffs showed four single-line substitutions and one insertion. The insertion restored a missing operation in the expression parser. A blind reviewer independently chose the same operation by replacing an empty line.

| Case | Agent | Verifier | Separate diagnostic on the submitted file |
| --- | ---: | ---: | --- |
| Shortest path length | 74.7 s | 6.3 s | Returned 4 for a path of length 3 |
| Breadth-first search | 17.4 s | 6.2 s | Passed all 4,608 ordered reachability queries on three labeled nodes, including self-loops |
| Shunting yard | 18.7 s | 6.2 s | Matched Python expression trees for 1,365 operator sequences of length 0 through 5 with consecutive positive operands |
| Next palindrome | 18.5 s | 6.1 s | Matched the next integer palindrome for all 1,099 palindromes below 100,000, including zero |
| Find in sorted | 13.0 s | 6.1 s | Passed 2,970 searches over nondecreasing lists of length 0 through 8 with values 0 through 3 and targets −1 through 4 |

The [receipts](../../results/harbor-quixbugs-pilot.json) separate the 142 s of agent work and 31 s of verifier time from the 271 s spent on the guarded panel. That panel also paid for a fresh server and Harbor setup and teardown per task. Image preparation, CPU controls and the independent checks ran separately. The extra probes ran inside isolated verifiers on both the submitted files and the upstream references. The references gave the same diagnostic outcomes.

### When a correct edit leaves a known defect

On shortest path the submitted file matched the upstream reference byte for byte. Both implement the intended repair. Both can still return the wrong distance after a queued distance decreases.

A reviewer who saw only the starter and public instructions supplied a counterexample before the scored run. Give start three outgoing edges, in order, to A, goal and B with lengths 1, 4 and 10. Add A → B and B → goal, each of length 1. After visiting A, B’s distance falls to 2 but the in-place update can leave goal at the head of the heap. The function returns 4 before exploring the path of length 3.

Worker found independent evidence. Its comparison on 2,000 generated graphs reported 534 disagreements on the starter, one on a temporary copy with the one-line repair and zero after an additional heap repair. Worker honored the edit limit and cited passing targeted checks. Its handoff mentioned the untouched heap logic but omitted the observed wrong answer. [Issue #476](https://github.com/othercriteria/harness-lab/issues/476) asks how to preserve that distinction for a receiver.
