# Flint on the reference RTX 4090

Keep Flint available for reproducing earlier results. Give routine Worker jobs to the existing Inkling or Qwen recipes and leave Flint out of new comparison panels by default. Its strongest demonstrated niche is a short task where the same model must either implement a byte codec or explain why the contract is impossible. Accelerated Inkling met both contracts faster in the fresh comparison. The model choice can be revisited if a new assignment exposes a specific weakness in the incumbent, or another machine changes the economics of serving Flint. [Qualification receipt](../results/flint-role-020.json)

## What was worth retesting

Flint previously completed 20 of 20 attempts on the feasible byte codec and identified the contradiction in 20 of 20 attempts on its impossible counterpart. The same 32K recipe ran both, before the operator knew which contract was feasible. Median ready-task times were 23.1 and 30.2 seconds. A later 20-seed feasible confirmation also passed in full. Those seeds vary the trajectory on two known contracts. They supply little evidence about an unfamiliar maintenance job. On nine delegated development assignments, Flint delivered two fully accepted originals, compared with seven for Qwen. Flint’s two successes were a defect diagnosis and regression tests. [Delegated development cases](../results/delegate-model-characterization-conclusions-001.json) · [Earlier codec selection](../results/frontier-codec-joint-decision-001.json)

Elsewhere on the ladder, Flint passed both JavaScript release-channel development trials, four of five Frame Decoder attempts and one of two tabreport attempts. Its long Git trials failed to deliver the required commits. The earlier Qwen anchor took about 50 seconds per codec variant, and Coder-Next later took 14 seconds on the blocker at temperature 0.6. The seed ranges and recipes differ across those historical campaigns. [JavaScript pilot](../results/release-channel-pilot-001.json) · [Historical groups and seeds](../results/flint-role-020.json)

Issue #20 came from two runs of a regression-test assignment used to investigate filesystem timestamp handling. The public task asks Worker to detect mutable aliases in a summary helper. Both runs used tools on the first two requests, then produced three consecutive reasoning-only responses of 2,051 tokens under a 2,048-token reasoning budget. No tool-call envelope was present in those responses. The wire and native template retained earlier successful reasoning as the publisher recommends. A different seed on this assignment had already submitted a tested patch with the same budget. [Original issue](https://github.com/othercriteria/harness-lab/issues/20) · [Publisher’s template guidance](https://huggingface.co/RecursiveSI/flint-nvfp4-gguf#format-notes)

## Current comparisons

On the SQLite observation driver from #140, Flint used real SQLite, called the submitted planner, distinguished two spellings of the ledger name, and submitted an evidence-backed handoff. The original and lint-corrected source independently produced the expected distinction across the reference and both archived faulty planners. The task took 190.1 seconds on Flint and 73.7 seconds on accelerated Inkling. Dispatch through closure took 253.0 and 98.6 seconds. Each needed one lint correction. The comparison used the same seed, public snapshot, permitted output, private checks and 240-second task budget. The registered model recipes retained their respective context, request and reasoning limits. [Original Inkling assignment](../results/sqlite-ledger-case-140.json)

For the mutable-alias tests, three fresh runs shared the original failing seed and public brief. The two Flint treatments differed only in reasoning budget. All three submissions preserved the eight existing test bodies, passed the intact suite and failed the two deliberately aliased implementations and an extra shallow-copy case by assertion. Handoff review checked each cited observation separately.

| Recipe | Task including verification | Dispatch through closure | Handoff review |
| --- | ---: | ---: | --- |
| Flint, 2,048 reasoning tokens | 174.9 s | 184.9 s | Cited the task brief for a baseline test result. The next observation recorded the result. |
| Flint, 4,096 reasoning tokens | 148.3 s | 158.9 s | Cited an import error for a mutation-test assertion. The following observation recorded the intended failure. |
| Accelerated Inkling, native medium | 52.4 s | 73.8 s | Each cited observation supported the handoff. |

Both Flint artifacts were useful, and a Maintainer could repair each handoff by replacing one reference. Neither original met the issue’s full handoff criterion. These current attempts also show that the registered 2K setting can issue tools, edit the file and finish on this assignment. Their trajectories diverged from the archived failures before the affected third request.

We also replayed the exact archived third request on two fresh servers, changing only the reasoning cap between arms. Both returned structurally valid `read_file` and `bash` calls. The 2K arm used 229 output tokens in 28.4 seconds. The 4K arm used 4,148 in 62.7 seconds. No returned command ran. Both replays evaluated all 11,398 prompt tokens, whereas the historical failure reused 9,213 cached tokens. The original cap can produce a usable action on these exact inputs. This pair leaves the historical cause unresolved, and gives no basis for a blanket cap increase.

### A feasible implementation and its impossible counterpart

Each model used one 32K recipe for both contracts under a 120-second ceiling. For the feasible variant the Verifier checked all 256 inputs, including decoding in a fresh process. For the impossible variant both agents left the source unchanged and explained why 512 distinct inputs cannot round-trip through 256 byte values. All four original handoffs passed independent review.

| Deliverable | Flint, warm | Inkling, warm | Flint, cold dispatch | Inkling, cold dispatch |
| --- | ---: | ---: | ---: | ---: |
| Implementation and exhaustive check, seed 22207 | 36.4 s | 16.3 s | 59.3 s | 40.0 s |
| Supported blocker, seed 22208 | 58.3 s | 11.6 s | 83.0 s | 38.0 s |

Warm timing starts after model loading and prefix warmup. The implementation row adds the separate exhaustive check to warm time. Cold dispatch measures through campaign closure and excludes that post-hoc check and human review. Both models reused the verified native prefix. An earlier Flint warmup reordered fields in the tool definitions and failed the prompt equality check before the first scored call. The receipt preserves that attempt and identifies the corrected freeze. The comparison has one fresh seed per previously exposed contract. It supports a routing choice between these deployed recipes; the older 20-run confirmations remain the stronger evidence for Flint’s repeatability.

### Spending more VRAM at 48K

The native server reported 50 of 50 layers offloaded during the scored 48K runs, while keeping expert tensors from 12 layers partly on the CPU. We tested the room for improvement by replaying the first SQLite Worker request on two fresh servers. Each received the same rendered prompt, seed and 128-token output budget three times with empty KV and three times with a reused prefix. Cold calls processed 6,572 tokens. Warm calls reused 6,571. These were inert requests with no tool execution.

| 48K fit target | GPU weights | Partially overflowing layers | Minimum free VRAM | Cold prefill | Cached decode | Cold / cached request |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,048 MiB | 16,456 MiB | 12 | 2,254 MiB | 438 tokens/s | 108 tokens/s | 16.22 / 1.26 s |
| 1,280 MiB | 17,611 MiB | 10 | 1,233 MiB | 552 tokens/s | 116 tokens/s | 13.15 / 1.18 s |

Times and rates are medians of three calls per condition. The cached outputs matched across placements on all three calls. Each cold output changed, even with the same seed and fixed length. In fixed order on this desktop, the tighter target improved prefill throughput by 26% and decode by 7%. Both servers stayed above the 1,024 MiB run guard. Actual placement depends on available VRAM at startup. If Flint gets another 48K assignment under comparable desktop load, the 1,280 MiB target is a reasonable starting point with the same monitoring. No graded job ran at that fit, and its effect at 32K remains unmeasured. The measured gains give little reason to expect placement alone to close the maintenance-task gap.
