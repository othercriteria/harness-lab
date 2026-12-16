# When a faster C extension passes the benchmark and still crashes

[Terminal-Bench 2.1’s portfolio task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/portfolio-optimization) asks for a C extension and Python wrapper to compute portfolio risk and return. **Swift Inkling cleared the speed target twice.** Its second version was much faster on the benchmark, but the wrapper crashed on an ordinary NumPy view with just three weights.

All four Workers submitted cleanly and passed all six upstream cases. We ran each recipe once with a warm prefix, a 32K context and seed 24024. The times below exclude loading and prefix warmup. The speedups compare each extension against the Python baseline on the **public** benchmark at 5,000 and 8,000 assets. We repeated that benchmark on the rebuilt extensions one at a time after the panel.

| Worker | Agent | Verifier | Requests | Generated tokens | Reported speedups | Replayed speedups | Extra inputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Varloop | 74.9 s | 75.7 s | 5 | 2,257 | 1.5× / 1.4× | 1.5× / 1.5× | 16 passed |
| Swift Inkling | 148.8 s | 57.5 s | 8 | 9,115 | 5.3× / 5.2× | 5.8× / 5.2× | Crashed after 7 passes |
| Stock Inkling | 240.2 s | 59.7 s | 22 | 22,314 | 4.1× / 4.2× | 4.6× / 4.3× | 16 passed |
| DaisyRose | 423.3 s | 56.9 s | 26 | 24,680 | 6.3× / 6.2× | 6.2× / 6.2× | 16 passed |

**Varloop finished first. DaisyRose produced the fastest extension on the public benchmark.** Varloop spent about as long in verification as it did on the task. One attempt per recipe gives little evidence about repeatability.

## What counts as a pass

The public benchmark passes Python lists to the wrapper. It checks both results against the baseline with absolute error below 1e-10, then times **risk** at 5,000 and 8,000 assets. The speedup is the best of three Python timings divided by the best of three wrapper timings, including conversion. The target is at least 1.2×. The benchmark prints a verdict even when a failed check leaves the process exit code at zero.

The separate verifier checks for a compiled module, checks its own protected baseline, compares both outputs on 100 assets and checks correctness and risk speed at 5,000, 6,000 and 8,000. It runs the submitted binary. The six pytest cases produce only four entries in the pinned CTRF reporter because it combines the three sizes. We used the individual pytest results and kept the upstream reward. [How the reporter groups cases](#why-six-cases-became-four-entries)

The [bounded verifier](timing.md#verifier-resources) handled all four submissions without a memory or process denial. The main service peaked at 1.47–1.95 GiB and 9–10 tasks under its 4 GiB and 256 PID limits. No agent or verifier containers remained after teardown.

## Where the time goes

At 5,000 assets the covariance matrix contains 25 million entries. Stock Inkling measured 1,128 ms to convert the weights and matrix to contiguous doubles and 13 ms to import the extension and calculate risk once those arrays were ready. Speeding up just the inner loop would leave nearly all of that time untouched.

Swift’s first wrapper converted the inputs to contiguous arrays. The public benchmark printed 1.5× and 1.4×. Swift then added direct access to lists in C, and its wrapper began forwarding inputs unchanged. The same benchmark printed 5.3× and 5.2×. Swift also checked contiguous arrays at 300 assets. The reported measurements are supported.

Stock also switched to parsing lists in C. It copied the values into double buffers and managed ownership separately on the NumPy path. Its handoff accurately quoted the benchmark speedups. One caveat in that handoff overlooked an earlier independent timing on the final build.

Stock and DaisyRose both tried to launch the public benchmark with `nohup`. Worker reported two reaped descendants each time. Both later ran the benchmark in the foreground. One of Stock’s Python timings hit the default ten-second limit. After a checkpoint, Stock requested 120 seconds for each of its two longer foreground checks. Both completed.

DaisyRose measured 2.897 seconds to convert the 8,000-asset inputs and 29.7 ms for the risk calculation. Its first implementation reached 1.5× at both sizes. It rewrote conversion in C, caught a missing symbol on import, repaired it and reran the benchmark. Its earlier `run_checks` pass belongs to a different file tree. The last two checks matched the handoff tree. DaisyRose described one input as noncontiguous, but `.T.copy()` had made it contiguous again.

Varloop kept the simpler wrapper and stopped after the first passing benchmark. Worker rejected a nested object where the evidence field expected text. Varloop repaired the handoff on its next request. Its temporary C buffer still deserves an allocation failure check before reuse.

## Beyond the benchmark

We compiled the submitted C against the original build script in fresh offline agent containers. In separate offline containers we checked the rebuilt extensions on synthetic positive definite matrices and signed weights at sizes 1, 3, 17 and 65. At each size we tried lists, arrays, direct native calls with contiguous doubles and reversed views through the wrapper. Reversing both axes of the matrix and both vectors preserves the answers. These diagnostics leave the upstream score alone.

**The build path mattered.** Swift and Varloop reproduced byte for byte under `/app`. Stock and DaisyRose had changed to `/workspace` before compiling. Repeating the build under that name reproduced their binaries byte for byte too. We kept both comparisons. The extra numerical checks use the common `/app` builds.

**Swift lost references to caller-owned arrays.** The final extension decrements borrowed input references during conversion and leaves some temporary arrays unreleased. The isolated test exited with status 139 on the first reversed view with more than one element. For a follow-up we recovered Swift’s first pair of source files from the recorded write, compiled them and repeated the same checks. Its wrapper passed all sixteen. The earlier C code already had the ownership error, but its wrapper made contiguous arrays first. The rewrite exposed the problem to wrapper callers.

A separate diagnostic held extra references to three reversed inputs while calling both functions. Swift returned correct numbers but consumed two references to the weights, one to the matrix and one to the returns. Its earlier wrapper and the other three final submissions left the counts unchanged. That is enough reason to decline the final extension for general use despite its benchmark pass.

## Why six cases became four entries

The portfolio report groups three sizes under one test name and sets `retries` to 2. We reproduced this in the same offline verifier image with pytest 8.4.1 and pytest-json-ctrf 0.3.5. Save this as `test_group.py` and run `OUTCOMES=PFP python -IB -m pytest -p no:cacheprovider --ctrf /tmp/ctrf.json test_group.py -rA` inside a disposable verifier.

```python
import os

import pytest


@pytest.mark.parametrize("index", [0, 1, 2])
def test_group(index):
    assert os.environ["OUTCOMES"][index] == "P"
```

Each letter selects a pass or failure at that position. All five runs reported one entry with two retries, although pytest ran each parameter just once. With `PPP` the entry passed. With `FPP`, `PFP` or `PPF`, pytest reported two passes and a failure, while CTRF reported one failure. With `FFF`, only the final failure trace survived. The entry name omitted the parameter ID in every run. The tag listed all three parameter values. The original pytest exit status still distinguished the all-pass run.

We checked 325 saved reports in the local Harbor registry, including controls. Among 316 pytest reports, 309 agreed on total, passes and failures. The seven exceptions were all from this task, whose results above already use the individual cases. All nine RewardKit reports matched the named grading criteria in `reward-details.json`. [Probe results and archive counts](../../results/harbor-ctrf-320.json) · [Observatory labels](README.md#verifier-case-counts) · [Issue #320](https://github.com/othercriteria/harness-lab/issues/320)

## Reproduction

In a Lab dev shell on Linux amd64, choose a fresh bulk directory and follow the [setup and warm attempt guide](README.md#set-up-a-task-by-name).

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" portfolio-optimization
```

Append `portfolio-optimization worker --profile PROFILE --seed 24024` to the restoring `pair.py` command using the profile IDs in the [panel receipt](../../results/harbor-portfolio.json). The upstream agent and verifier ceilings are 3,600 seconds each. Allow extra time for setup, warming and cleanup. The overlay transfers the CPython 3.13 Linux amd64 extension, Python wrapper, C source and build script. It pins the verifier wheels separately, including NumPy 2.3.2, and sets [numerical thread defaults](README.md#numerical-thread-pools) for both environments.

Reference, empty and scripted transfer controls earned 1, 0 and 0. A fresh reviewer saw only the public files and sealed a first solution before feedback. It read lists directly with a NumPy fallback and passed all six upstream cases and all sixteen supplemental checks in isolation. This is the Lab’s 24th task from the pinned 89-task release, following [distribution search](distribution-search.md).
