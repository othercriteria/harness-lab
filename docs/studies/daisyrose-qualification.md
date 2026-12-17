# DaisyRose-27B and base Qwen on one Worker queue

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

The comparison gives one fixed recipe the whole queue on a single RTX 4090. The queue requires three reviewed successes on **each** of five tasks. Its clock stops when all 15 successes are in, all eligible seeds have been attempted, or 12,000 seconds have elapsed. A fast result on Release cannot compensate for a missing SQLite migration or unverified Git backport.

**DaisyRose delivered 8 of 15 required successes in 113.4 minutes. Base Qwen delivered 1 in 115.7 minutes.** Both exhausted their available seeds with quotas outstanding. If choosing between these two fixed recipes for this workload, use DaisyRose. The working ladder now uses DaisyRose for SQLite. It passed two of six attempts against one of six for base Qwen and used less ready-model time. This is a provisional dispatch choice. Both recipes frequently missed the same ledger case. [Scored attempts and review receipts](../../results/daisyrose-base-qualification.json)

| Task | DaisyRose full / attempted | Base Qwen full / attempted |
| --- | ---: | ---: |
| Release channel | 3/3 | 0/6 |
| Frame Decoder | 3/5 | 0/6 |
| Event Importer v12 | 0/6 | 0/6 |
| SQLite migrations v8 | 2/6 | 1/6 |
| Two-branch Git backport | 0/6 | 0/6 |

Seven successes remained outstanding for DaisyRose and fourteen for Qwen. Time to the complete workload is unobserved for both. The ready-model times summed to 6,054 s for DaisyRose and 5,965 s for Qwen. Model loading and warmup added 503 s and 696 s respectively across their 26 and 30 launches. The episode clocks also include setup, teardown and the wait for review. On the 26 assignments that both recipes attempted, seven passed only on DaisyRose, one passed on both and eighteen passed on neither.

## What separated the recipes

The first three seeds gave both recipes exactly the same 15 assignments before any filled quota changed the mix. DaisyRose earned six full results and base Qwen earned one. Both passed the same SQLite seed. DaisyRose alone passed three Release and two Frame assignments. Later attempts were conditional on the quotas. The short ceilings favor recipes that can leave enough time to verify their work and submit evidence.

On Release, Qwen produced four correct artifacts across six attempts but never submitted a handoff. On Frame it produced four correct artifacts. Three lacked a handoff, and the fourth attributed coverage of oversized headers and calls on a closed decoder to a test that only supplied a partial header and called `finish()` once. DaisyRose also misstated its Frame evidence twice. The historical Inkling selection completed both short tasks three times each, in 7.7–12.6 s on Release and 18.1–24.1 s on Frame. Those historical seeds differ from this comparison. [Ladder selections and evidence](../ladder.md)

All twelve SQLite submissions passed the 35 canonical checks. The supplemental checks exposed the consequential difference. A case-sensitive lookup in the SQLite catalog treated an existing uppercase ledger as absent and proposed reapplying an already recorded migration. Nine submissions made that mistake. The three accepted submissions queried the ledger directly. Both recipes passed seed 19811, and DaisyRose also passed seed 19816. DaisyRose spent 1,600 ready-model seconds on the six attempts and Qwen spent 1,835 s. The same-seed comparison favors DaisyRose on both accepted work and elapsed time. The evidence for a difference in success probability remains weak.

Neither recipe changed the Event starter on any seed. DaisyRose reached one shell call on seed 19815 after generating 10,939 tokens on its first request. It inspected the workspace and ran the supplied tests, then timed out on its second request. On a cancelled nonstreaming request the backend supplies no final usage record. A zero in the completion-token field counts returned usage only.

On Git, the two recipes spent a combined 103 minutes of ready-model time without one acceptable backport. The failures centered on the legacy branch. Running a preflight check before invoking an overridden writer can reject a write that would succeed. Identifying an unsafe-key error by an exception attribute can turn an unrelated writer error into an ordinary invalid-config result. Both approaches passed the supplied branch tests on multiple seeds. The independent overridden-write and diagnostic-error checks distinguished them. [Backport verifier example](../../examples/checking-backport-verifier/README.md)

Earlier DaisyRose results include two accepted feasible codec trials with embedded MTP, one of two on Tabreport, and a successful Python/C polyglot Harbor run. Together these support keeping the recipe available. This queue compared two serving configurations on familiar fixtures in a fixed order. Other ladder selections, including the different Qwen tensor layout on Git, require their own evidence. [Draft decoder measurements](draft-decoding-267.md) · [Transfer and Harbor results](draft-recipe-transfer.md)

## What each recipe gets

| Task in dispatch order | Ready-model ceiling | Acceptance evidence |
| --- | ---: | --- |
| JavaScript release selection | 30 s | Intended module, canonical suite and supported handoff |
| Python Frame Decoder | 60 s | Incremental and terminal behavior, regression tests and supported handoff |
| Event Importer v12 | 150 s | Transaction and resource contract, separate write-rejection replay, source and handoff review |
| SQLite migrations v8 | 600 s | 35 canonical and 33 behavioral checks, including equivalent ledger names, plus source and handoff review |
| Two-branch Git backport | 720 s | Revision 6 graph, per-branch checks, release-specific regressions, and branch-and-commit evidence in the handoff |

Each round uses the next seed from 19811 through 19816 on every task with an unfilled quota. Both recipes start with the same task order and seeds. Later attempts depend on earlier verdicts. All five tasks are familiar development or previously exercised fixtures. The 12,000 s allowance applies separately to each recipe, which must have at least the full task ceiling remaining before dispatch. Time includes a guarded load and prefix warmup for every attempt, execution, checks, teardown and the wait for an outer review. The recipes share session admission and final restoration outside their clocks. One outer Maintainer reviews the sealed submissions with the recipe visible.

DaisyRose uses the publisher’s Q4_K_XL artifact, its embedded template at medium effort, and the b13171 backend with its embedded prediction head proposing two tokens. The control uses the original Qwen3.8-27B Q4_K_M weights, its embedded template at xhigh effort, and the deployed `ddf48f85` backend with a separate DFlash drafter proposing three tokens. Both use 32K context, Q8 KV cache, temperature 0.6, top-p 0.95 and top-k 20. The SQLite and Git protocols carry the same 2,048-token reasoning budget for both recipes. The control was the deployed SQLite recipe at freeze. The deployed Git recipe uses a different tensor layout for the base Qwen weights. [Recipe registry](../../configs/servers.json) · [Ladder selections](../../configs/ladder-recipes-v2.json)

Before the combined design, one DaisyRose SQLite pilot ran at seed 19801. It passed the canonical suite in 205.6 s including verification, but missed the differently cased existing ledger in the behavioral suite. It contributes zero attempts and zero time to the combined comparison.

The server reported 66 of 66 DaisyRose layers on GPU on every launch. Base Qwen reported 64 of 65 target layers and 6 of 6 draft layers. Every available first-response usage record showed prefix reuse (21 DaisyRose, 20 Qwen). The remaining attempts timed out before returning first-response usage. Replay the chronological verdicts and per-task deficits from the repository root.

```sh
python3 -S examples/whole-workload/score.py results/daisyrose-base-qualification.json
```
