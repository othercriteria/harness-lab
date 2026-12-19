# When would I delegate to Muse Glimmer 1.5?

**Try medium effort for focused validation work.** It found the extra deadline case Swift missed, at nearly the same total cost across three historical jobs. High effort wrote many more tests. Its strongest result came from reviewing a change independently, a role where the faster recipes also did well once the brief was precise.

## What the Maintainer received

We replayed two assignments and one review on the same RTX 4090. The table gives ready-model seconds including timed verification. The last two columns cover the original three assignments together. Dispatch includes the fresh server start for each job, weight checks, execution and cleanup. OS file cache was uncontrolled.

| Worker | CLI fix | Accounting tests | Review | Model loading | Total dispatch |
| --- | ---: | ---: | ---: | ---: | ---: |
| Swift-Inkling v3 | 32.2 | 34.9 | 29.4 | 19.2 | 142.3 |
| Glimmer medium | 23.9 | 38.9 | 38.1 | 16.5 | 144.2 |
| Glimmer high | 58.1 | 88.1 | 44.6 | 16.4 | 234.1 |

All nine jobs finished cleanly without intervention. Timed checks cost about 0.7 seconds per three jobs. Code inspection, additional probes and review were separate. The [receipts](../../results/glimmer-work-427.json) give individual clocks, claims, input identities and judgments. The original tasks were already resolved. No changes were applied.

### Test strength and scope

* **CLI fix, [#414](https://github.com/othercriteria/harness-lab/issues/414).** All three correctly extended the Markdown spacing check, registered tests and disclosed the limited checkout. An independent synthetic tree verified working and failing commands. All three suites caught omitted and shallow example discovery. All three missed a change that left the tested helpers working while the command ignored examples. High effort even ran the command on a clean tree. A failing example was needed to distinguish the broken command.
* **Workload accounting, [#416](https://github.com/othercriteria/harness-lab/issues/416).** Each proposal edited only the requested tests and registration. Swift detected nine of ten [historical faults](receiver-effort.md). Both Glimmer suites also caught loss of credit for a verdict exactly at the deadline, an extra diagnostic. Swift and medium wrote nine tests each in 98 and 214 lines. High wrote 22 tests in 372 lines, covering additional cases such as anonymous attempts. The extra breadth had no further payoff on these ten probes.

### Why the review decision changed

We asked for one concrete risk in a [previous Swift patch](nano-qualification.md). Its tests exercise discovery and matching separately from the CLI. Both Glimmer reviewers prioritized that gap. Medium also demonstrated the working CLI on clean and dirty trees. Both pinpointed the relevant code, though their line ranges were approximate. The independent disconnection probe had previously confirmed the prediction.

Swift correctly observed that a directory called `archives` was scanned. It called this a regression and mentioned the CLI risk second. The original requirement only excludes directories named `archive`. Our abbreviated review brief said “archives.” I would return this review for clarification before acting on it.

With that decision, dispatch time per usable result was 71 seconds for Swift, 48 for medium and 78 for high. Counting Swift’s caveated review as useful gives **47 seconds** for Swift. That one judgment is enough to change the ranking.

We repeated only the review with the exact exclusion rule. Swift (24 seconds) and medium (29 seconds) both led with the CLI gap. High (47 seconds) found a different real gap. The suite never exercises an archive nested inside an example. It predicted that narrowing the helper’s filter would expose archived prose to the CLI. In isolation the helper returned the unwanted path, but the CLI still exited successfully. Its second filter caught the path. Narrowing **both** filters reproduced the claimed failure. The test suggestion was useful, the stated consequence needed correction.

## Repeating the comparison

The recipes in the [Delegate catalog](../../configs/delegate-recipes-v1.json) are `apprentice-swift-32k-dspark7-v3`, `apprentice-glimmer15-32k-medium-dflash7-v1` and `apprentice-glimmer15-32k-high-dflash7-v1`. Both Glimmer recipes use INT4 with DFlash 2 at depth seven. Swift v3 also has qualified streaming loop recovery. See [model setup](../../examples/harbor-terminus/winter-intake.md) and [registration](../delegate-preparation.md).

Within each case the public contract, snapshot, write scope, checks, clocks and seed matched. Recipe-specific registrations have separate package IDs. The review checker enforces a 200-word limit. The Maintainer evaluates factual support. Medium was added after high took over 1.5 times Swift’s ready time on the fix. The clarified review used a refactored request builder across all arms. Both versions are retained. Single seeds, an unblinded reviewer and a follow-up motivated by the results make these development examples. We will try medium effort first on new dogfooding assignments. Swift remains the comparison where ambiguity or implementation cost matters.
