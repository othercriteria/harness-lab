# Glimmer on three earlier Terminal-Bench tasks

**All nine attempts earned full upstream reward.** Worker took 363 agent seconds across the three tasks, pi took 414 and Terminus-2 took 956. Almost all of the spread came from cancellation. Pi was quickest on the polyglot, which [defeated six earlier runs](pi.md#a-hard-task-on-both-local-models).

| Task | Worker | pi | Terminus-2 |
| --- | ---: | ---: | ---: |
| `prove-plus-comm` | 14.3 s | 17.0 s | 39.3 s |
| `cancel-async-tasks` | 180.8 s | 248.0 s | 719.5 s |
| `polyglot-rust-c` | 167.6 s | 148.4 s | 197.4 s |

Times cover Harbor’s agent phase. [Receipts, task digests and generation counts](../../results/harbor-glimmer-replay.json) include verifier and whole-trial time separately. The model loads and warms up before the agent clock starts.

## What survived independent checks?

**Coq.** All three proofs used induction and the correct orientations of `plus_n_O` and `plus_n_Sm`. Worker and Terminus produced the same tactics. Pi rewrote the successor on the right first. We [checked the theorem type, kernel and assumptions](check_proof.sh) for both the submitted object and the source rebuilt in a clean directory. All six objects passed. A first 45-second audit per submission timed out after checking each submitted object. Repeating with 120 seconds allowed both phases to finish. This changed only the independent audit.

**Async cancellation.** Earlier attempts [lost the case with more jobs than slots](inkling-low-cross.md). All three Glimmer runs passed all six upstream tests, including a real SIGINT with queued work. In a [live event loop](probe_cancellation.py), two of four factories started, both finished their asynchronous cleanup before the caller resumed, and no other tasks remained. All three also accepted factories returning ready futures. In a separate probe we cancelled again after cleanup began, held cleanup at a barrier, and saw all three wait for its release before propagating cancellation.

Ordinary failures revealed three different policies. We gave the runner one slot and two factories. The first immediately raised `ValueError`. Worker and pi both started the second. Worker watches for completed tasks and cancels pending work when it notices an error. The semaphore can admit the next task first. Pi deliberately gathers all results before raising. Terminus set a flag before releasing the semaphore and used a task group. It skipped the second factory and raised an exception group. The brief specifies cleanup on keyboard interruption and leaves this choice open.

**Polyglot.** All three delivered a single file that both Rust and C++ could compile. Terminus and pi used Rust’s nested block comments and C++ conditional compilation. Worker used a trailing backslash on a C++ comment to hide a whole line of Rust. Worker also caught a working-directory trap. Without an explicit output path, `rustc` put the binary in the current directory. Switching to the source directory made the requested invocation work.

We compiled each transferred source with both compilers in a fresh offline container, checked exit status and compared the stripped decimal output against a Python integer recurrence. Both builds of every submission matched all inputs from 0 through 45, then 46, 91, 92, 93, 100 and 500. All used multi-precision addition. The reference implementation itself panicked on integer overflow at 45 in Rust, even though the requested answer (1,836,311,903) fits a signed 32-bit integer. An intermediate addition overflowed. The upstream verifier stops at 42. We left its score intact.

## A successful retry can hide substantial cost

The async Terminus trajectory reports 21 episodes, 21 request times and 36,676 output tokens. The single-slot server recorded **22 scored generations and 65,727 tokens**. The difference exactly matches a 268-second generation that used the entire remaining context (3,717 input plus 29,051 output tokens). Harbor logged an output-length error and recovered. The model metadata’s 8,192 output figure did not impose a wire limit here. The wall clock includes the work. Adding up trajectory tokens misses 44% of it. [Compare the counts in Observatory](README.md#compare-terminus-2-output-counts)

Replaying the three recorded intervals through the [accounting check](../../harness_lab/observatory/terminus.py) reproduced this gap and matched all 9 Coq and 7 Rust/C generations. The 268.024 seconds measure decoding alone. To exercise the same distinction with small synthetic receipts, run `python3 -BS -m unittest tests.test_terminus_cost` from the checkout root.

The [0.27.0](https://pypi.org/project/harbor/0.27.0/) and [0.30.0](https://pypi.org/project/harbor/0.30.0/) wheels contain identical `harbor/agents/terminus_2/terminus_2.py` files. The controller appends a request duration after the chat call returns. When that call raises an output-length error, recovery can issue another query before an episode is recorded. The controller rehearsal below reproduced that omission on both versions.

## Controller upgrade

We adopted pi 1.10.0 first and Harbor 0.30.0 second. The [original checkout](https://github.com/othercriteria/harness-lab/tree/1ccb394/examples/harbor-terminus) retains both earlier locks. The [intermediate checkout](https://github.com/othercriteria/harness-lab/tree/e498a63/examples/harbor-terminus) pairs the new pi with Harbor 0.27.0.

These four additional trials reused the exposed Coq task, its two images,
Glimmer high, seed 47801, a fresh backend per attempt and the same 900 s
agent and verifier limits. All earned reward 1. The [independent audit](check_proof.sh)
checked the theorem type, kernel and assumptions for every submitted object
and again from rebuilt source. [Trial identities and checksums](../../results/harbor-controller-030.json)

| Harbor | Runner | Agent (s) | Verifier (s) | Whole trial (s) | Reported output tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| 0.27.0 | pi 1.10.0 | 13.591 | 6.660 | 27.027 | 1,401 |
| 0.30.0 | pi 1.10.0 | 18.686 | 6.637 | 32.165 | 1,939 |
| 0.30.0 | Terminus-2 | 31.169 | 6.641 | 44.160 | 2,535 |
| 0.30.0 | Worker | 16.823 | 6.704 | 30.434 | 1,791 |

The single observations establish compatibility on this overlay. Differences in
the generated work preclude a speed ranking. Both controllers fetched the same
pinned package and reported the same prepared task checksum. On both, the
reference passed, the unchanged workspace failed and the scripted transfer
delivered its edit while failing the proof. The agent and verifier ran in
distinct containers with their original images and process limits. The
[release-channel controls](../harbor-release-channel/README.md) also reproduced
their case outcomes.

The new lock includes ATIF 2.0.0. Pi still exported ATIF v1.7 and Terminus-2
v1.8. Worker kept its native trajectory. Pi’s session usage agreed with
Harbor and the final assistant text survived export. All six Terminus-2
generations matched the server after warmup. In a separate CPU probe, the
stock Terminus-2 chat client received a scripted output-length error followed
by success. Both versions recorded one duration for two calls. Keep the
[independent accounting check](README.md#compare-terminus-2-output-counts).

## Repeat the comparison

These are exposed development tasks. Assume training exposure. We made one attempt per cell, with no task-specific prompt changes or outcome-based retries. The three harnesses have different prompts, tools, output controls and recovery behavior. A common seed cannot align their actions. These observations do not establish reliability or a general ranking.

For the original versions, start from the [original checkout](https://github.com/othercriteria/harness-lab/tree/1ccb394). Use [Harbor setup and the warm launch](README.md) with [pi installed](pi.md). The task order was `prove-plus-comm` (47801), `cancel-async-tasks` (47802), then `polyglot-rust-c` (47803). Each task used its 900-second ceiling. For each, run `terminus-2`, `worker`, then `pi` with a fresh label and backend per attempt. For example, the first guarded command ends with

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label" prove-plus-comm terminus-2 \
  --profile muse-glimmer-15-int4-b13494-32k-high-dflash7 --seed 47801
```

We verified the original task files and image bindings before upgrading the retained preparations. Each reference earned 1, each unchanged workspace and scripted transfer earned 0, and every transfer control delivered its edit. All runs used Harbor 0.27.0, the text model at high effort, 32K context and the registered sampler. The backend logs confirm the common sampler values. We have direct request captures for Worker and pi. For Terminus we know the configured seed but lack scored wire captures.
