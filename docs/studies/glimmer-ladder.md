# Where did Glimmer shorten the ladder?

Muse Glimmer 1.5 at medium effort finished the first seven tasks in **125 ready-model seconds** with seven accepted results. Our mix of existing recipes took **304 seconds** and returned five. Both approaches delivered six working implementations and one valid blocker on those tasks. Two unsupported statements in the incumbent handoffs made the difference in acceptance.

## One pass at the existing budgets

We alternated which recipe ran first on each task on the same RTX 4090. Each entry shows seconds from a ready model through timed verification, rounded to one decimal place. A return needs a corrected handoff. A failed implementation needs code changes. [Paired receipts and review decisions](../../results/glimmer-ladder-427.json)

| Task | Budget | Selected at the start | Selected time | Glimmer medium |
| --- | ---: | --- | ---: | ---: |
| Release channel | 30 s | Swift-Inkling | 6.7 | 8.3 |
| Single-branch Git | 60 s | Inkling | 23.8 | 12.8 |
| Codec A | 45 s | Inkling | 11.0 blocker | 8.8 blocker |
| Codec B | 45 s | Inkling | 14.9 | 7.9 |
| Frame | 60 s | Swift-Inkling | 15.5 | 10.9 |
| Event v12 | 150 s | Swift-Inkling | 45.7 return | 35.6 |
| Tabreport | 300 s | RANA | 186.7 return | 40.4 |
| SQLite v8 | 600 s | DaisyRose | 295.1 failed | 42.9 failed |
| Two-branch Git | 720 s | Base Qwen3.8, RANA layout | 437.3 failed | 60.0 failed |

* Event’s lock test prevented commit. Swift described rollback after commit, which would leave the durable rows in place.
* RANA reported 19 new tests. Its file and test list show 22. Both Tabreport solutions passed the extra CSV round trip with a carriage return.
* Both SQLite planners queried the schema catalog with case-sensitive equality, overlooking a valid uppercase ledger. Both Git backports swallowed an unrelated exception when an object supplied a truthy default for an unknown attribute. The public suites passed in all four cases.

Across nine tasks, ready time was 228 seconds for Glimmer and 1,037 for the selected recipes. Including a fresh server per attempt, warmup and cleanup gives 379 and 1,281 seconds. Most of the difference came from **failing faster** on the last two. The totals exclude Maintainer review and additional probes. Neither recipe set completed the full workload.

The screen used seed `42701`, the same task versions and the same budgets. Glimmer used 32K context and DFlash 2 at depth seven. The first six tasks used identical protocols across arms. The final three used recipe-specific reasoning or context settings. We compared deployable configurations, so these differences cannot isolate the effect of the weights. Each scored prompt matched its public warmup. Only one token for Glimmer and four for the incumbents were uncached on each initial request.

Codec A needs a supported impossibility proof. For B we checked all vectors across two interpreter processes. Both use [separate adjudication](../ladder.md) because passing the generic coding checks alone cannot determine the right disposition. The review also exercised Event with a rejected insert and Tabreport with the [CSV witness](../../examples/replaying-review-objections/README.md).

## Does higher effort rescue the two failures?

We tried the same seed again with high effort, without hints. [High-effort receipts](../../results/glimmer-high-427.json)

* SQLite took 93 seconds and made the same schema lookup error.
* Git took 73 seconds and **passed the v6 verifier**. Both release commits and nine tests per branch checked out. Its legacy handler tested whether an exception attribute was exactly `True`. The v6 stand-in supplies the string `"unspecified"` for missing attributes. Changing only that fallback to `True` made the handler return status 2 instead of propagating the original exception. The [sealed reference](../../examples/checking-backport-verifier/README.md) passed both versions in isolation.

The second check was prompted by reading the submitted code. The receipts keep the original mechanical pass and the later rejection separate. The [revision 7 replay](../../results/git-backport-evaluator-v7.json) now catches this failure on legacy while stable passes. Neither high-effort attempt justifies changing a long-task ceiling.

## Shorter clocks on fresh seeds

We chose six tasks where Glimmer medium had used less than half the available time, excluding Release channel at the existing 30-second floor. We kept the same verification reserves and checks. Before running seeds `42711` through `42713`, we required three full acceptances to adopt a provisional ceiling. The codecs move only as a pair. Each task used a fresh server with one prefix warmup across three attempts. [Shorter-clock receipts](../../results/short-ceilings-427.json)

| Task | Previous → tested | Ready seconds by seed | Accepted |
| --- | ---: | --- | ---: |
| Single-branch Git | 60 → 30 | 10.4, 10.2, 11.6 | 3/3 |
| Codec A | 45 → 30 | 9.4, 10.5, 9.3 | 3/3 |
| Codec B | 45 → 30 | 7.4, 7.6, 9.7 | 3/3 |
| Frame | 60 → 30 | 14.5, 12.2, 13.2 | 3/3 |
| Event v12 | 150 → 90 | 29.4, 29.3, 23.9 | 2/3 |
| Tabreport | 300 → 120 | 32.2, 33.0, 29.9 | 3/3 |

Adopt the five clean rows provisionally in the [working ladder](../ladder.md). Keep Event at 150 seconds with Swift. On seed `42711`, Glimmer treated a rejected insert as a duplicate and committed an earlier row. All 14 public tests and the timed verifier had passed. On Tabreport all three attempts preserved the carriage return. All three also emitted a harmless but avoidable `runpy` warning on stderr when loading the CLI through the package.

Total ready time for the 18 attempts was 304 seconds, or 405 seconds including dispatch across six batches. Count each batch clock once. Later Tabreport seeds had 513 uncached first-prompt tokens, compared with one to three on every other short-clock attempt. A matching warmup does not guarantee full cache reuse.

Three seeds are a screen for practical budgets. We did not test the displaced recipes under the tighter clocks or measure a reliability advantage. The [delegated work comparison](glimmer-delegation.md) gives a separate reason to try medium effort for maintenance work. For a possible new rung, [#431](https://github.com/othercriteria/harness-lab/issues/431) proposes a visual repair task with a matched text control.
