# Tinfield 1 Compact on the reference RTX 4090

Use accelerated Inkling or the existing Qwen recipe for routine work on this workstation. Retain the Tinfield recipe to reproduce experiments and as a known supervised reviewer. We found no tested task class where choosing Tinfield in advance improved the accepted result or saved time. Reopen qualification if a different workload exposes a concrete quality advantage, or materially faster hardware or serving software changes the cost of keeping the model resident. [Experiment receipts](../results/tinfield-role-001.json)

## Why retest Tinfield

Tinfield has produced useful work on this machine. In an earlier supervised review pair, it accepted a clean implementation in 130 seconds and identified a shallow-copy defect in 123 seconds. Qwen reached the same decisions in 116 and 90 seconds. Tinfield also wrote regression tests that caught the defect. Its documentation repair passed its checks but missed final handoff. The historical reviewer accepted three of the four jobs, with a citation qualification on the regression tests. Qwen earned four acceptances on the same assignments. Three assignments concerned the same helper.

A separate run completed the SQLite migration implementation under a 600-second ceiling in 453 seconds. Conversely, a frozen 720-second confirmation across two seeds each on build-flow persistence and an earlier SQLite variant yielded zero full acceptances, even though three runs submitted cleanly. Together these outcomes make SQLite a useful place to look for a specialist and an insufficient basis for assuming one. The pre-inference swap-guard stop recorded in the first characterization predates these scored outcomes. [Early model characterization](../results/delegate-model-characterization-conclusions-001.json) · [Historical results and receipt identities](../results/tinfield-role-001.json)

## Current comparisons

The two maintenance assignments reused the public briefs, input trees, write permissions, isolated checks, budgets and seeds of the accelerated Inkling controls. Only the packaged protocol and server configuration differed. The native Tinfield recipe uses 64K server context, low reasoning effort, a deadline-adjusted 2,048-token reasoning allowance, and 36 layers with CPU experts. The Inkling controls used the accelerated 32K recipe. These are comparisons between deployable recipes. [Flint and Inkling controls](flint-worker-qualification.md)

| Maintenance assignment | Tinfield task / dispatch | Inkling task / dispatch | Independent review |
| --- | ---: | ---: | --- |
| Add mutable-alias regression tests, seed 16601 | 222.7 / 242.6 s | 52.4 / 73.8 s | Both sources passed. Tinfield submitted cleanly. One of its four citations needed qualification. All Inkling citations were supported. |
| Write a SQLite observation driver, seed 22041 | 220.8 / 250.8 s | 73.7 / 98.6 s | Both drivers distinguished the reference from both faulty planners. Tinfield reached its deadline without a handoff. Inkling submitted and needed one lint correction. |

The Tinfield regression tests preserved all eight original tests and caught each of three injected aliasing defects. Its fourth citation showed only the final hashes and timestamps of the production files. Independent workspace snapshots confirmed the files really were unchanged. The handoff would have been accurate with one evidence qualification, the same issue the earlier review had spotted on this assignment. The SQLite driver’s code also survived independent replay and had two remaining lint findings. Neither original Tinfield submission met the full handoff criterion. These were diagnostic replays; no code was landed from them.

### SQLite implementation on the graded ladder

The 600-second ladder task asks the agent to implement migration planning and transactional application. It is a different assignment from writing the 240-second observation driver. The public contract requires an existing ledger with a matching history to be recognized. SQLite accepts ASCII case variants of an identifier. A case-sensitive search of the system catalog can silently mark previously applied migrations as pending.

We regraded the sealed, previously accepted Tinfield implementation and the more recent accelerated Inkling control. Both still passed all 35 canonical tests and all 32 earlier behavioral checks. Both failed only the added case-equivalent ledger check in the revised behavioral grader. The earlier independent review had already rejected the Inkling and Qwen submissions on this ground. We keep all original dispositions and record the later checks alongside them. [Matched controls and original review](../results/graded-worker-ladder-087.json) · [Ledger observation driver](../results/sqlite-ledger-case-140.json)

The fresh Tinfield run and the sealed Inkling control used seed 20915, the same first messages and tool definitions, the same 32K context and a 600-second ceiling. A first setup attempt paired a 64K server with the 32K protocol. The launcher rejected it before starting the server. The scored attempt used 32K for both and reused 5,637 of 5,641 initial prompt tokens.

| Recipe | Ready task | Dispatch through closure | Model requests | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| Tinfield Compact, CPU36 | 288.0 s | 327.6 s | 17 | 7,836 |
| Accelerated Inkling | 123.7 s | 150.9 s | 19 | 10,819 |

Both submitted cleanly, passed the canonical and earlier behavioral checks, and failed the revised case-equivalent ledger check. Tinfield accurately cited its tests, but its claim of complete history validation exceeded what the implementation delivered. The backends counted 28% fewer output tokens for Tinfield even though the task took 2.3 times as long. Each count uses the model’s own tokenizer. The additional regrade took about 5.5 seconds on Tinfield’s artifact and 5.3 seconds on Inkling’s, outside the tabulated clocks. A second seed would say something about variability; this first matched result gives no positive signal for routing the task to Tinfield.

## Startup and placement

The two original dispatches and the retries used the same content-addressed packages. Before retrying, the operator released 12.17 GiB of clean cache from an idle weight shard and verified a quiet 40-second interval. The retries reached inference under the existing guards. File cache was warmer by then, so the benefit of the release alone cannot be isolated.

The Compact GGUF occupies 72.05 GiB across six shards. CPU36 means the experts from 36 layers are assigned to the CPU. In an earlier active slice of SQLite generation, the server averaged 23.4 CPU cores out of 24 configured threads while whole-device GPU utilization had a median of 41.5%. Modest GPU utilization is consistent with the CPU doing substantial work.

Two initial Worker dispatches in this comparison stopped during model loading, before their first inference request. The alias job hit the inner 128 MiB swap-out guard and the outer guard recorded 262 MiB of growth against its 256 MiB threshold. The SQLite driver job hit the inner guard alone. The host still reported roughly 173 GiB available. These counters measure system-wide swap writes and do not identify the process responsible. The two dispatches consumed 110 and 93 seconds, respectively, and neither produced a candidate to grade.

In an earlier matched two-seed test, moving two more expert blocks to the GPU (CPU36 to CPU34) placed an additional 1,725 MiB of weights there. Processing an uncached 4,603-token prefix took 14.93 seconds instead of 16.54. Completed-response decode averaged about 37 tokens/s under both placements, and both earned one fully accepted result in two trials. A CPU32 server had previously failed to allocate its CUDA compute buffer at the same batch size. Those runs bound expectations for what further placement work can buy.

On the current desktop, the 64K CPU36 baseline reached 2,867 MiB free. CPU34 projected to 1,142 MiB, just under its predeclared 1,152 MiB admission threshold, so that server never launched. At 32K, KV allocation fell from 1,920 to 960 MiB. We ran a separate 32K comparison with enough room to measure CPU34 directly.

| 32K placement | GPU weights | Minimum free VRAM | Cold prefill | Cached decode | Cold / cached request |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU36 | 14,756 MiB | 3,948 MiB | 289.7 tokens/s | 37.18 tokens/s | 27.50 / 3.61 s |
| CPU34 | 16,481 MiB | 2,161 MiB | 306.6 tokens/s | 37.12 tokens/s | 26.24 / 3.62 s |

Each arm replayed the same 6,961-token Worker prompt twice with empty KV and twice with 6,957 cached tokens. Each reply generated 128 tokens, with tool execution disabled. All four paired output hashes differed between placements, so this comparison establishes timing only. The extra 1,725 MiB of weights bought about 6% more cold prefill throughput and saved 1.25 seconds on the cold request. Cached decode and request time were effectively level. These fixed-order, two-repeat measurements support keeping CPU36 for ordinary multi-turn work. CPU34 at 32K is a measured option for a workload dominated by long, uncached prompts. CPU33 exceeded the allowed placement risk at both context sizes. [Per-request timings and run receipts](../results/tinfield-role-001.json)
