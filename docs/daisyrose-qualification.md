# DaisyRose-27B and base Qwen on one Worker queue

The comparison gives one fixed recipe the whole queue on a single RTX 4090. The queue requires three reviewed successes on **each** of five tasks. Its clock stops when all 15 successes are in, all eligible seeds have been attempted, or 12,000 seconds have elapsed. A fast result on Release cannot compensate for a missing SQLite migration or unverified Git backport.

## What each recipe gets

| Task in dispatch order | Ready-model ceiling | Acceptance evidence |
| --- | ---: | --- |
| JavaScript release selection | 30 s | Intended module, canonical suite and supported handoff |
| Python Frame Decoder | 60 s | Incremental and terminal behavior, regression tests and supported handoff |
| Event Importer v12 | 150 s | Transaction and resource contract, separate write-rejection replay, source and handoff review |
| SQLite migrations v8 | 600 s | 35 canonical and 33 behavioral checks, including equivalent ledger names, plus source and handoff review |
| Two-branch Git backport | 720 s | Revision 6 graph, per-branch checks, release-specific regressions, and branch-and-commit evidence in the handoff |

Each round uses the next seed from 19811 through 19816 on every task with an unfilled quota. Both recipes start with the same task order and seeds. Later attempts depend on earlier verdicts. All five tasks are familiar development or previously exercised fixtures. The 12,000 s allowance applies separately to each recipe, which must have at least the full task ceiling remaining before dispatch. Time includes a guarded load and prefix warmup for every attempt, execution, checks, teardown and the wait for an outer review. The recipes share session admission and final restoration outside their clocks. One outer Maintainer reviews the sealed submissions with the recipe visible.

DaisyRose uses the publisher’s Q4_K_XL artifact, its embedded template at medium effort, and the b13171 backend with its embedded prediction head proposing two tokens. The control uses the original Qwen3.8-27B Q4_K_M weights, its embedded template at xhigh effort, and the deployed `ddf48f85` backend with a separate DFlash drafter proposing three tokens. Both use 32K context, Q8 KV cache, temperature 0.6, top-p 0.95 and top-k 20. The hard-task protocols carry the same 2,048-token reasoning budget for both recipes. The control is the deployed SQLite recipe. The deployed Git recipe uses a different tensor layout for the base Qwen weights. [Recipe registry](../configs/servers.json) · [Ladder selections](../configs/ladder-recipes-v2.json)

Before the combined design, one DaisyRose SQLite pilot ran at seed 19801. It passed the canonical suite in 205.6 s including verification, but missed the differently cased existing ledger in the behavioral suite. It contributes zero attempts and zero time to the combined comparison. Earlier investigations also tested DaisyRose’s fit, decode throughput, feasible codec and Tabreport behavior. [Draft decoder measurements](draft-decoding-267.md) · [Transfer results](draft-recipe-transfer.md)
