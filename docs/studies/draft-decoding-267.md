# Draft decoding on the RTX 4090

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

The question in [#267](https://github.com/othercriteria/harness-lab/issues/267) was whether the DFlash 2 drafter buys ready-model time on the same Inkling weights. Both drafters had already passed a Worker task at depth two. The published H200 experiment used a block of eight with seven proposed tokens, which motivated testing greater draft depth on Ada. [Authors’ setup and results](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2)

The replay used the original token IDs of two requests from the stock Inkling Worker’s `write-compressor` trace, 4,256 and 18,870 tokens. Each run generated exactly 384 tokens with greedy sampling and EOS ignored, first from a cold prompt and then twice from the same cached prefix. No generated actions were executed. A longer prefix here also means different task content. With only these two prompts, the contributions of length and content are unresolved. Backend and draft depth can also change the generated continuation through numerical differences.

The receipt includes client wall time, prompt processing time, accepted and proposed tokens, and the lowest sampled free VRAM during requests. Decode throughput pools generated tokens and decode time across the two warm requests. It excludes loading, prefill, tools and verification.

## Stock Inkling

| Recipe | Warm decode, 4,256 tokens | Warm decode, 18,870 tokens | Lowest sampled free VRAM |
| --- | ---: | ---: | ---: |
| Deployed DSpark 2, b12966 | 156.2 tokens/s | 135.8 tokens/s | 1,410 MiB |
| DSpark 7, b12966 | 218.5 tokens/s | 146.4 tokens/s | 1,476 MiB |
| DSpark 2, b13171 | 161.9 tokens/s | 135.2 tokens/s | 1,533 MiB |
| DSpark 4, b13171 | 178.6 tokens/s | 141.2 tokens/s | 1,515 MiB |
| DSpark 7, b13171 | 213.8 tokens/s | 148.8 tokens/s | 1,454 MiB |
| DFlash 2, depth 2, b13171 | 160.1 tokens/s | 121.1 tokens/s | 1,518 MiB |
| DFlash 2, depth 4, b13171 | 182.9 tokens/s | 120.8 tokens/s | 1,507 MiB |
| DFlash 2, depth 7, b13171 | 214.5 tokens/s | 120.6 tokens/s | 1,519 MiB |

## Swift-Inkling

| Recipe | Warm decode, 4,256 tokens | Warm decode, 18,870 tokens | Lowest sampled free VRAM |
| --- | ---: | ---: | ---: |
| Deployed DSpark 2, b12966 | 151.9 tokens/s | 135.4 tokens/s | 3,000 MiB |
| DSpark 7, b12966 | 226.3 tokens/s | 139.5 tokens/s | 2,928 MiB |
| DSpark 7, b13171 | 225.6 tokens/s | 151.4 tokens/s | 3,023 MiB |
| DFlash 2, depth 7, b13171 | 214.5 tokens/s | 120.1 tokens/s | 2,883 MiB |

## DaisyRose

| Recipe | Warm decode, 3,833 tokens | Warm decode, 6,045 tokens | Lowest sampled free VRAM |
| --- | ---: | ---: | ---: |
| Deployed, b12966 | 44.1 tokens/s | 43.8 tokens/s | 3,105 MiB |
| Embedded MTP 2, b12966 | 99.5 tokens/s | 84.0 tokens/s | 2,372 MiB |
| No draft, b13171 | 45.0 tokens/s | 44.4 tokens/s | 3,024 MiB |
| Embedded MTP 2, b13171 | 100.6 tokens/s | 86.1 tokens/s | 2,441 MiB |

At depth seven on b13171, DFlash 2 accepted 622 of 1,000 proposed tokens across the two short warm replays and 506 of 1,804 on the long ones. DSpark accepted 632 of 938 and 582 of 1,280. The different continuations and acceptance rates help explain why the H200 result does not transfer uniformly to these two calls. On Swift, DSpark also led on the longer input. DaisyRose used its own recorded Worker inputs and the prediction head already present in the pinned GGUF.

## Sampled Worker trials

The useful-work screen used the existing 45-second feasible codec protocol and seeds 19670 and 19671. Each target kept its registered sampler. The selection criterion was a 5% reduction in the sum of short and long warm client times. After seeing the short-prefix crossover, we also allowed a 15% short-prefix win. This admitted DFlash 2 to a task where its replay gain could matter. The two terminal arrays and the codec are development data.

| Codec recipe | Seed 19670 | Seed 19671 | Fully accepted |
| --- | ---: | ---: | ---: |
| Stock Inkling, deployed DSpark 2 | 15.5 s | 19.2 s | 1/2 |
| Stock Inkling, DFlash 2 at depth seven | 10.9 s | 14.1 s | 2/2 |
| Stock Inkling, DSpark 7 | 13.1 s | 12.9 s | 2/2 |
| Swift-Inkling, deployed DSpark 2 | 6.6 s | 7.0 s | 2/2 |
| Swift-Inkling, DSpark 7 | 6.5 s | 6.4 s | 2/2 |
| DaisyRose, deployed | 38.2 s | 40.2 s | 1/2 |
| DaisyRose, embedded MTP 2 | 13.9 s | 18.5 s | 2/2 |

Times include the canonical verifier. All 14 artifacts also passed the separate two-interpreter exhaustive replay. Full acceptance includes its time and review of the handoff. The second stock Inkling control cited a passing observation for an earlier failed test. The second DaisyRose control reached the 40-second agent deadline with correct files and no handoff. Neither failure was retried. All candidate rows used b13171. The registry makes them available for explicit Worker selection. The b13171 Harbor recipes use their native sampler and ordinary responses; the b12966 accelerated stock Inkling streaming and cancellation behavior requires separate qualification on this backend.

## Transfer to SQLite

DaisyRose with embedded MTP 2 completed the existing seed-19560 SQLite task in **288.4 seconds**, compared with **554.0 seconds** in the historical no-draft run. Mean decode throughput over completed model requests rose from 43.2 to 79.9 tokens/s and generated output fell from 22,476 to 20,086 tokens. The fixture, protocol, seed and warm request matched. The trials used different backend builds and sampled trajectories. Both passed 35 canonical tests and failed the same one of 33 supplemental checks: a differently cased existing ledger was treated as absent. The result changes the time cost of testing DaisyRose on harder tasks. It supplies no additional accepted SQLite artifact.


[Replay and Worker measurements](../../results/draft-decoding-267.json)

[Subsequent ladder and Terminal-Bench comparisons](draft-recipe-transfer.md)
