# One recipe across a whole workload

Choose a fixed recipe and a workload with a quota of independently accepted results for each task. How long does it take to fill **all** quotas? If the clock expires or the allowed seeds run out, report the remaining deficit for each task. This measures a default recipe even when other recipes win particular tasks.

Run the receipt through the scorer from a clone. The command needs Python and reads only the checked-in results.

```sh
python3 -S examples/whole-workload/score.py
```

## Replaying matched attempts

This first comparison draws on the [draft-decoding transfer panel](../../docs/studies/draft-recipe-transfer.md). It requires two fully accepted results each on Frame Decoder, the infeasible codec and the feasible codec. In round-robin order, take the next recorded seed for each unfilled task. Stop once all three quotas are filled. Every attempted seed contributes its ready-model and timed verification cost, including a failed handoff. A supported blocker counts on the infeasible task. The first-round profiles and seeds are listed in the receipt. All three recipes reached the quotas within the 240 s accounting budget.

| Fixed stock Inkling recipe | Time to all six acceptances | Attempts charged |
| --- | ---: | ---: |
| DSpark depth 2, b12966 | 163.1 s | 9 |
| DSpark depth 7, b13171 | 96.6 s | 6 |
| DFlash 2 depth 7, b13171 | 100.2 s | 6 |

The seed lists are matched within each task. These numbers reconstruct a policy on familiar traces inspected before the policy was chosen. They omit loading, prefix warmup, resource restoration, and the wait for a Maintainer to decide. The replay can favor a different recipe from the codec-only comparison simply by changing the workload.

## Prospective short workload

One accepted result is required on JavaScript release selection, Python Frame Decoder and a stable-branch Git backport, in that order. Each recipe gets one initial pass across that queue, then a fresh seed only on unfilled tasks. Each task allows two attempts. Each recipe has a 600 s wall budget. The individual ready-model ceilings remain 30, 60 and 60 s. Dispatch requires enough remaining time for the task’s full ceiling. Acceptance requires the current task checks, a clean finish and Maintainer review of the sealed source and cited observations.

The clock starts before the first guarded pilot dispatch and runs through the last review decision. The launcher loads the model and warms the task prefix at every dispatch. Review runs serially on this host and its elapsed time is part of the workload. Observatory can group these episodes and link to their attempts using the published receipt. The two recipes share session admission and final service restoration outside their clocks. Occupied time and findings here apply to this launcher and review arrangement. The task order, quotas, seeds, profiles, retry rule, deadlines and review criteria were frozen before either episode.

| Fixed recipe | Tasks filled / attempts | Dispatch to final verdict | Ready-model work and verifier | Guarded slot transactions | Model loading within those transactions | Additional wait for review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock Inkling, DSpark depth 2 | 3/3 tasks in 3 attempts | 158.5 s | 63.3 s | 140.4 s | 51.0 s | 14.8 s |
| Swift-Inkling, DSpark depth 7 | 3/3 tasks in 3 attempts | 139.5 s | 36.3 s | 109.5 s | 47.9 s | 26.5 s |

Swift reached all three verdicts 19.1 s earlier in this pair of episodes. It used less ready-model time on each task. The slot transaction spans the guarded model handoff, load, warmup, trial and restoration. Its time includes both ready work and loading. The additional wait counts only the time between pilot return and observed verdict. These columns therefore overlap. Seed 19731 sufficed on every task. The second seed remained unused. This pilot measured one episode per recipe in fixed stock-then-Swift order with an unblinded Maintainer. The recipes differ in target, draft depth and backend build. The pilot establishes their observed workload costs and leaves repeatability, retry behavior and longer queues open.

## Four tasks with retries

The next two campaigns added Event Importer v12 with its existing 150 s task ceiling. Each fixed recipe received 900 s to earn one reviewed acceptance per task, with at most two seeds per task. Campaign A ran stock then Swift with seeds 19741 and 19742. Campaign B reversed the recipe order and used seeds 19743 and 19744. The task order, acceptance criteria and retry policy were fixed before dispatch. [Frozen design, scores and per-attempt reviews](../../results/whole-workload-event-285.json)

| Campaign and recipe | Quotas filled | Time to all four | Wall time observed | Ready-model work and verifier | Additional wait after pilot return |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · stock Inkling | 3/4 | — | 494.8 s | 242.0 s | 137.0 s |
| A · Swift-Inkling | 4/4 | 268.2 s | 268.2 s | 133.9 s | 23.6 s |
| B · Swift-Inkling | 3/4 | — | 270.0 s | 142.4 s | 16.3 s |
| B · stock Inkling | 4/4 | 320.3 s | 320.3 s | 184.0 s | 22.6 s |

Each row consumed five attempts. In both incomplete episodes, Event exhausted its two seeds while time remained. Swift used 276.3 s of ready-model work and verification across its two queues, compared with 425.9 s for stock. The rows include different retries. Stock A also spent 67.1 s between its Git pilot returning and the recorded verdict, during an outer-session handoff. That wait is charged to its operational clock. Two episodes per recipe on familiar tasks give little resolution on the probability of finishing.

The canonical checks passed on all 20 attempts. Full review accepted all eight Release and Git attempts, four of five Frame attempts and two of seven Event attempts. Three Event implementations counted an unrelated storage rejection as a duplicate and committed a provisional row. A separate isolated replay of every sealed Event submission reproduced the error on those three. Two further Event submissions had correct implementations but claimed source errors produced JSON when they printed plain text. The rejected Frame handoff gave contradictory accounts of repeated `finish()`. The fresh-seed Frame retry corrected it. [Existing storage-failure witness](../../results/qwen4-ladder-qualification.json) · [Per-submission witness results](../../results/whole-workload-event-285.json)

Recompute the four episode scores from a clone with `python3 -S examples/whole-workload/score.py results/whole-workload-event-285.json`.

## Comparing future policies

A larger campaign used this scorer to compare two fixed recipes across five tasks. It shows how quotas and per-task deficits distinguish recipes even when both exhaust their seeds. [DaisyRose and base Qwen on one Worker queue](../../docs/studies/daisyrose-qualification.md)

Use the same suite clock for fresh-seed retries, selection informed by pooled results, and a Maintainer that conditions its next decision on the entire history. Charge time until failures are detected, including verification and review. Track per-task deficits so a cheap stream of easy successes cannot compensate for a missing task. Fresh seeds on familiar fixtures test repeatability. First-time routing claims need unseen tasks. [Fixed-recipe workload](https://github.com/othercriteria/harness-lab/issues/282) · [Pooled selection](https://github.com/othercriteria/harness-lab/issues/283) · [History-aware routing](https://github.com/othercriteria/harness-lab/issues/284)

Each attempt links to a run identifier and SHA-256 of its trial summary. Dispatch, guarded-pilot return and observed-verdict offsets share one monotonic clock per recipe. Review can start as soon as the sealed result exists and can overlap teardown. The dispatcher proceeds when both the pilot has returned and the review receipt is available. Subtracting pilot return from verdict measures the additional wait after teardown. Total review effort was unobserved. [Frozen design and chronological verdicts](../../results/whole-workload-pilot.json)

## Observe a workload campaign

An outer campaign publisher can write a `workload.json` beside its normal `command.json` under the runs directory. Publish the whole receipt by atomic replacement. Observatory discovers it on the next refresh. Ordinary campaigns only need their existing files. The [#282 receipt](../../results/whole-workload-pilot.json) can be copied as-is to display the pilot.

Each episode has a name, clock description, per-task `quotas`, `budget_s`, `observed_s` and ordered `attempts`. Supply the recipe in `profile`, the clock origin in `opened`, and a terminal `stop_reason` when known. At the top level, `rule` describes acceptance and `seeds` gives the prospective retry order. Keep live elapsed time current by updating `observed_s`; a stopped publisher leaves the last observed value visible.

For each dispatch, record `task`, `seed`, `dispatch_offset_s` and optional local `run` and `trial` IDs. Add `pilot_return_offset_s` when the pilot exits. Publish `passed` and `verdict_s` together when the outer reviewer decides. All offsets use the same clock from the start of that episode. A positive verdict after the deadline leaves the quota unfilled. Missing phase times appear as a dash. Links open the existing local attempt page; an archived row without a run ID remains readable.

The three-recipe Inkling comparison keeps testing all five tasks after a quota fills. Its eight-seed fixed panel illustrates why total successes, filled quota slots and occupied time can favor different recipes. [Overnight comparison and CPU replay](../../docs/studies/inkling-overnight-workload.md)
