# QuixBugs Python with Worker

Use these small Python tasks to check how Worker handles a tight edit constraint, tests its change and reports remaining defects. The Lab supports all 40 Python tasks. The 40 Java translations form a separate, related panel. Assume prior training exposure throughout.

## Prepare the Python suite

Use Bash in the Lab dev shell. The [Harbor prerequisites](README.md#set-up-a-task-by-name) apply. Choose a fresh panel root and allow for three CPU controls per task.

```bash
uv sync --locked
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-quixbugs-python"
poe harbor-prepare-suite "$HARBOR_SMOKE_ROOT" --quixbugs-python
```

The suite command stages the controller and package cache once. One lane runs by default. Add `--jobs 2` through `--jobs 4` if the host has room for parallel Docker builds and independent controls. For a smaller rehearsal, replace `--quixbugs-python` with an ordered list such as `quix-gcd quix-to-base`. You can also specify the supported DABstep aliases with their [required data preparation](dabstep.md).

Use one operator and one private panel root. Restart with the same selection to recheck completed tasks and start untouched ones. A failed task retains its logs in `preparation/TASK/` and its control attempts in `trials/`. After an interruption, check that the owner and its children exited and any containers were cleaned up before adding `--retry-incomplete`. This moves unfinished build and preparation directories into a uniquely named archive for that task. It never replaces a published `ready.json`. Changed completed evidence or a different plan requires investigation and a fresh root.

Each `preparation/TASK/ready.json` includes an `evidence` object with the package pin, control result hashes, common prepared checksum, file hashes and image bindings. The command validates recorded receipts. It cannot establish that Docker still holds those images. Before dispatch, review the evidence, pin the remaining runner inputs and check current image bindings. Preparation ends before freezing and cannot resume in a frozen or scored panel.

### Freeze and run one pass

Review the three controls for each task and choose a registry-sampled Worker profile. A pass uses one dataset, profile and seed. The preparation order determines the queue. The default groups five distinct tasks per backend launch. Each gets a separate prompt warm-up, workspace and verifier.

```sh
poe harbor-suite "$HARBOR_SMOKE_ROOT" freeze --scope "QuixBugs · Python" \
  --profile muse-glimmer-15-int4-b13494-32k-low-dflash7 --seed 47503 --group-size 5
poe harbor-suite "$HARBOR_SMOKE_ROOT" check
poe harbor-benchmark "$HARBOR_SMOKE_ROOT"
```

Freezing creates `freeze.json` and an [Observatory declaration](README.md#track-a-benchmark-run). The check reads the installed client, prepared task digests, CPU controls, Docker image IDs, selected recipe and adapter files. It also reconciles any prior attempts. Both commands assume a trusted operator directory. Keep the checkout and controller unchanged until the pass ends. The controller check compares installed versions to the requirements lock. It cannot detect local edits inside installed libraries.

Inside the [restoring GPU transaction](README.md#run-one-warm-attempt-per-task), replace the final `pair.py` invocation with the following command. Increase the outer guards to cover all selected agent and verifier allowances, setup and cleanup. Alternatively limit the number of tasks per transaction.

```sh
"$py" -B "$example/suite_dispatch.py" "$HARBOR_SMOKE_ROOT" run --max-tasks 2
```

Omit `--max-tasks` to dispatch every remaining slot. A limit stops between tasks. The [Maintainer stop](README.md#stop-one-worker-and-let-harbor-grade-it) still targets a single Worker. After shutdown and restoration, run `check` again. If the remaining count matches your expectation, repeat the guarded command with fresh outer receipt paths. A resumed group keeps the original trial IDs and records its own launch, log and closure in a new session directory.

A verified prefix includes valid zeros and can include graded timeouts. None of these triggers a retry. A missing server closure, partial client start, unexpected attempt, invalid reward or inconsistent receipt blocks continuation. Investigate the original evidence and reconcile any active resources before starting another transaction. Use a separate panel for an explicit retry. Keep the original failure and account for both attempts.

## All 40 Python tasks

Glimmer 1.5 low with Worker earned **39 of 40** upstream rewards in one pass. It submitted all 40 tasks cleanly and every artifact passed the one-line check. Raw diffs showed 38 substitutions and two insertions. Only 15 outputs were byte-identical to the reference. There were 311 passing checks, five failed examples on `wrap` and two upstream skips for slow tests in `knapsack` and `levenshtein`. The [receipts](../../results/harbor-quixbugs-python.json) record these outcomes, extra probes and handoff hashes. Every cited observation resolved to archived text. That check cannot establish whether the conclusion follows from the text.

We used Harbor 0.30.0 at Lab revision `ab3f5de`, one seed per task, no score-based retries, and the batch order above. Each group of five used a single model load. All 120 CPU controls met expectations. Independent public-only reviewers supplied a first repair for each task, including five retained from the pilot. All 40 passed the isolated package tests. Five files initially failed Docker read checks. We retained the errors and rechecked byte-identical copies with readable permissions.

### Where the time went

| Phase | Seconds across 40 tasks |
| --- | ---: |
| Agent execution, including calls and tools | 419.4 |
| Harbor environment setup | 162.2 |
| Verifier, including its own environment | 261.1 |
| Remaining trial time, including setup and transfer | 121.0 |
| Client outside the trial, including warm-up | 219.4 |
| Outside clients, including eight backend starts | 52.6 |
| **Guarded panel** | **1,235.7** |

Median agent execution was 7.76 s. Time outside the agent averaged 20.41 s per task. The 326.7 s of model request time sits inside the agent row. Warm-up took 25.4 s inside the client row. The eight readiness waits totaled 44.9 s. A [subsequent startup change](timing.md#worker-startup-on-short-tasks) reduces the cost of resolving the model name. Preparation with a preinstalled client and cached packages took another 569 s across four concurrent CPU lanes. The independent checks ran separately, some overlapping the panel. These are workstation measurements, with prior exposure and no device-level attribution of busy time.

### How one line can fix the wrong bug

The starter for `wrap` has two defects. It can split at position zero forever, and it can return without appending the last line. Worker hit its 10 s tool limit trying the original program. It used its one allowed line to guarantee progress. Its next command exited successfully, and the handoff accurately reported termination. The displayed result for a two-word example was missing the last character. The handoff said the final-remainder behavior was unchanged, leaving the consequence implicit. All five package examples failed.

The reference spends its line on the missing remainder. It passes the five examples. On `wrap("a bcd", 3)` it gets stuck on the space after `a`. We stopped this extra check with a timer. Worker terminates on that input but loses the last character. For a receiver, the useful handoff would say which defect was fixed, give a concrete example of the other and ask whether another edit is allowed.

### Other defects outside the intended edit

Public-only reviewers suggested three more probes. On each, Worker and the package reference had the same residual problem even though both passed Harbor.

- `shortest_path_length` returns 4 on the [heap case below](#when-a-correct-edit-leaves-a-known-defect) where the shortest distance is 3.
- `shortest_paths` with source A and the single edge B → C raises a key error on B. The initial distance table omits nodes that only have outgoing edges.
- `shortest_path_lengths` gives distance 5 from a single node to itself with a loop of length 5. This probe uses the usual convention that an empty path costs zero.

We used supplementary checks in fresh, offline verifier containers for both submissions on each task. They range from individual edge cases to small exhaustive searches. Their coverage varies and they were developed with access to some results. They diagnose behavior and do not define an alternative benchmark score.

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

Assume prior model exposure. We sorted the 40 Python package names by SHA-256 of the exact short name, including the `python-` prefix, and took the first five before opening their contents. This is development data. Keep the corresponding Java translations in the same split. The pilot left the remaining 35 families unopened. The later Python panel includes all of them.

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
