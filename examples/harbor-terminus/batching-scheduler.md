# Scheduling inference batches under a shape budget

[Terminal-Bench 2.1’s batching scheduler](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/llm-inference-batching-scheduler) asks for two plans, each covering 800 requests exactly once. They share a budget of eight compiled tensor shapes. Each plan must clear four limits on cost, padding, p95 latency and total sequential time. Combining requests saves batch overhead and sequential time, but a single long generation can make every other member of its batch expensive.

## Two successful artifacts, two different handoffs

| Worker | Agent | Verifier | Model calls | Generated tokens | Upstream | Handoff fully supported |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Stock Inkling, DSpark 7 | 251.7 s | 6.6 s | 33 | 31,391 | 6 of 6 | No |
| Swift Inkling, DSpark 7 | 170.8 s | 6.6 s | 15 | 12,408 | 6 of 6 | Yes |

Both used medium effort at seed 24017. Each received one warm attempt. Stock used streaming with reasoning-loop recovery and Swift used the blocking client. The timings describe these runs only. This brings the [previous inventory](query-optimize.md#initial-paired-results) to 21 model-tested tasks out of 89 in the pinned release.

**Stock Inkling** tried 75 combinations of shared packing parameters without meeting all the limits. It kept a common set of eight widths but split the two prompt-sorted inputs into segments of 40 and 160 requests respectively. Within each segment it grouped similar generation lengths. The resulting costs cleared the two limits by just 0.54% and 0.36%. Stock saved two checkpoints, the first after a length-limited reply and a successful repair. Its final evidence cited observation 24 for consistency of shapes within each batch. That check compared each shape against its request and counted the global set. It never grouped records by batch to test equality. The upstream verifier checked that property independently and it held.

**Swift Inkling** initially minimized cost over contiguous groups within each width. Both plans missed the sequential-time limit. The first search took 68.6 seconds. Swift then maintained running segment statistics and used closed-form sums, testing four latency weights in 1.93 seconds. It changed the sort order to rounded prompt length then generation length and selected a weight of 100. Its code evaluated the records in memory before writing them.

On request 14, Swift proposed a file-level check at a checkpoint boundary. Worker allowed only a checkpoint or a final handoff, so the command never ran. Swift used the repair opportunity to submit and explicitly disclosed that it had not rechecked file counts and uniqueness. Both submitted plans matched the reported metrics. This is a useful distinction for review. A rejected check followed by an accurate limitation can leave a stronger handoff than a successful command cited for more than it established.

**Qwen4 35B** had no scored attempt. The pinned low-effort MTP2 backend saw 20,209 MiB free at fitting. Its tensor placement override prevented automatic refitting. A 64 MiB allocation for the draft context failed before warmup. The controller exited with an error and restored the session. This is a deployment limitation of the [monitored recipe](../../docs/studies/december-model-intake.md), separate from task performance. The two completed trials remained intact.

## Which padding counts?

The public model and the verifier round **each prompt** up to a multiple of 64 for prefill. Decode uses the largest rounded prompt and longest generation in a batch. A declared shape must cover its batch and incurs compilation cost and cold-start latency. A larger declaration does not by itself increase prefill or decode padding.

That distinction matters. The table compares the measured padding ratio for bucket 1 with a hypothetical calculation that allocates the full declared prompt width to every request. Both columns include the same decode padding and divide by the same 467,926 real tokens.

| Plan | Shapes across both files | Measured padding | Charging the declared width |
| --- | ---: | ---: | ---: |
| Upstream reference | 7 | 5.09% | 19.67% |
| Independent first submission | 2 | 4.99% | 276.41% |
| Stock Inkling | 8 | 5.33% | 29.88% |
| Swift Inkling | 7 | 5.36% | 27.59% |

The independent reviewer received only the brief, inputs and public scripts. They noticed this distinction before grading, used one covering shape per file and merged similar requests until both plans met the sequential limits. The sealed submission passed all six upstream checks. A ratio over 100% means more padding tokens than real tokens.

**Even an ideal choice of eight shapes cannot meet the 5.5% limit under that alternative reading.** Give bucket 1 all eight shapes and ignore decode padding. For fixed widths, assign each prompt to the smallest width that covers it. Each used width can shrink to the largest rounded prompt it covers. That leaves 24 possible widths, of which 2,048 is mandatory. Trying all 245,157 ways to select the other seven gives a minimum of 45,745 extra tokens, or 9.78%. A separate dynamic program over contiguous groups of sorted lengths gave the same minimum. The supplied model is the explicit scoring contract. The hypothetical calculation illustrates why a passing plan alone tells us little about efficiency on a particular accelerator.

## Reproduction

From the [Harbor setup](README.md#set-up-a-task-by-name), use a fresh bulk directory and run

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" llm-inference-batching-scheduler
```

The overlay transfers both plans **and both inputs**. The verifier image removes its copies of the inputs so an agent deletion cannot silently revert to the original. The verifier runs the upstream checks offline in a separate container. The reference, empty submission and scripted transfer control earned 1, 0 and 0. The scripted control checked the edited marker in the nested output directory.

For each [warm run](README.md#run-one-warm-attempt-per-task), use a fresh session label and append `llm-inference-batching-scheduler worker --profile PROFILE --seed 24017` to the `pair.py` invocation. The [panel receipt](../../results/harbor-batching-scheduler.json) gives the profile IDs, image bindings, plan hashes and both buckets’ metrics. Each attempt has 1,800 seconds of agent time, a separate 1,800-second verifier limit, a 32,768-token context, 256 model calls, 256 tool calls and 131,072 generated tokens. Allow extra time for loading and cleanup in the outer lease.
