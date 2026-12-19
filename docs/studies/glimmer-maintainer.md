# Can a local Maintainer find the missing assertion?

A reviewer proposed flipping one flag in a recorded check. The preview still showed the first 127 double quotes from a string of 128, but now the digest claimed nothing had been clipped. All 10 submitted tests passed. **All 11 tests in the version the receiver landed also passed.** An independent example exposed the bad flag.

That was the useful part of a local review. Asked more generally whether six submissions were adequate, the same model recommended accepting every one, including a set of tests that never checked a required limit.

[Campaign](https://github.com/othercriteria/harness-lab/issues/446) · [Evidence and job identities](../../results/glimmer-maintainer-446.json) · [Assignment design](../assignments.md)

## Give the reviewer a question it can get wrong

We repeated the two [Swift reviews](receiver-effort.md) that ran out of time. Each local Maintainer saw a prior Worker’s sealed candidate, the patch and handoff, and the original issue. It could propose one small production mistake and predict whether the submitted tests would catch it. The receiver inspected each proposal before testing it in isolation. We also ran a separate example on the original and changed code to check that the proposed mistake actually mattered.

| Earlier submission | Glimmer effort | Dispatch | Proposed mistake | Submitted tests | Landed tests |
| --- | --- | ---: | --- | --- | --- |
| Digest | Medium | 45.7 s | Always report the exception as intact | Missed | Missed |
| Digest | High | 90.4 s | Decide command clipping by character count | Missed | Caught |
| Workload | Medium | 51.4 s | Reject a pass exactly at the deadline | Missed | Caught |
| Workload | High | 61.5 s | Same deadline change | Missed | Caught |

All four predictions were correct. Three distinct changes needed testing. The deadline change duplicated an earlier receiver control. The earlier receiver had also added coverage of escaped commands. The exception example extended that work. This is evidence about tests on synthetic check records. We have no evidence of a production exception being displayed incorrectly.

The public contracts, 100 s task allowances, 6 s verification reserves and seeds matched the original reviews. Dispatch also includes startup and cleanup. We changed the model, recipe and runtime together. One attempt per cell cannot establish a reliable speed or quality difference.

## Hide the later edits

We gave six fresh medium-effort jobs only the original implementer brief and one version of the reduced tree. Each saw either the original Glimmer submission or the receiver’s revision. We matched seeds within pairs, withheld reviews and prior check outcomes, and allowed 120 s per job. The receiver recorded expectations first. All six reviews completed and recommended acceptance.

| Assignment | Receiver’s assessment |
| --- | --- |
| [Reply previews](https://github.com/othercriteria/harness-lab/issues/425) | Both acceptable. The reviewer correctly left working code alone. |
| [Stop classification](https://github.com/othercriteria/harness-lab/issues/418) | The original tested the fallback label for absurd retry counts. It never asserted what files were read. Inserting one unnecessary response read left all 10 tests green. The receiver’s revision caught it. The reviewer described the added assertion when shown that revision. It missed the need for it on the original. |
| [Command recovery](https://github.com/othercriteria/harness-lab/issues/429) | With no supervisor stop, a synthetic signal exit and verified cleanup, the original reported “normal completion”. The receiver removed that claim. The original brief itself called the absence of a stop normal, so this is a wording risk the reviewer missed, a weaker finding than the missing read assertion. |

No reviewer asked for unnecessary edits, but a policy of always accepting would have made the same six decisions. The three pairs were selected deliberately and share an implementation model. They cannot estimate the prevalence of bad advice on new assignments.

## Try one live assignment

We asked for the missing exception assertion and coverage of how the digest drops files and checks under pressure. Two fresh Workers received the same files, brief, seed and medium recipe. Each route had up to 480 task seconds and 960 elapsed seconds. The direct Worker had the whole allowance. The managed route reserved 165 task seconds for implementation, 95 for advice, 30 for a named check, 80 for a return and 110 for one repair.

| Route | Implementation dispatch | Review dispatch | Other time through staging | Total through staging | Separate common audit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 60.6 s | — | 1.1 s | 61.7 s | 10.3 s |
| Managed | 58.6 s | 38.4 s | 2.4 s | 99.4 s | 10.1 s |

The local Maintainer recommended stopping. We honored that decision. Both implementations caught all nine predeclared mistakes and one additional eviction mistake. The independent audit ran outside the delivery clock. The direct audit overlapped the next implementation on the CPU. Staging times exclude initial preparation, receiver inspection and integration. We did not measure attention saved.

The receiver preferred the managed Worker’s tests. They derived two byte limits from the fixture instead of hard-coding 1,400 bytes. That advantage was present **before review**. The Worker described ordinary observations as interleaved, though they appeared before and after the checks. The reviewer repeated that description. The receiver put an ordinary observation between checks and simplified the assertions. [Integrated digest tests](../../tests/test_resumption_digest.py)

## A repair worth commissioning

We returned to the two stop-classification submissions after seeing the general reviews. We changed the question to ask specifically whether the tests enforced bounded reads, requesting a concrete mistake the tests might miss. We kept the version-specific input bytes, seed, output fields and allowance fixed. Each fresh adviser recommended repair.

The second finding surprised the receiver. The revised test already rejected an extra read. **Removing both upper bounds still passed.** With an absurd request number and no matching file, the classification loop immediately falls back. The read callback never sees a request file. That is different from the guard rejecting the invalid number, yet both implementations give the test exactly what it expects. We reproduced the finding against both the earlier and current production sources. The reviewer called the guard unreachable in one sentence. The guard runs. It is the early fallback in the weakened version that masks the difference.

The receiver authorized one test-only child per finding. The historical repair started from the original submission. For the current repair, we verified that the reviewed test file was unchanged, checked the newer production source separately and authorized a fresh snapshot. The receiver wrote the common brief from the advisers’ suggestions. The children saw neither the private checks nor each other’s work. These were additional diagnostic and maintenance jobs, outside the live comparison.

| Isolated fault | Previous receiver tests | Current repair as submitted | After receiver edits |
| --- | --- | --- | --- |
| Read a response on invalid limits | Caught | Caught | Caught |
| Allow nine retries or accept a request above the maximum, tested separately | Missed both | Caught both | Caught both |
| Reject eight retries or reject the last legal request, tested separately | Missed both | Caught both | Caught both |
| Allow just one retry | Caught | Missed | Caught |

The new Worker created complete interruption windows as suggested. But its nine-request fixture left request 4 on disk for a later case ending at request 3. That case could reject stale evidence even with the minimum retry guard removed. The receiver isolated each case, checked the exact list of reads and used the shared request limit. [Integrated stop tests](../../tests/test_worker_stops.py)

The historical repair caught all six faults and stayed off the application path. The two focused reviews took 42.3 and 43.4 s of dispatch. Their respective children took 39.6 and 37.3 s. The original and revised branches were selected after seeing a miss, so neither supplies an unbiased estimate of the benefit of extra review.

## What to repeat

Start with direct delivery. When a claim matters, ask which plausible change would violate it and still pass. A reviewer can find an example the receiver missed, and a child can turn it into a useful patch. Keep the old contrasts when checking the repair. Here, the new tests gained four distinctions and lost one.

Across 17 serial jobs the Lab spent about 750 s in dispatch. The local model supplied specific counterexamples and both landed test drafts. The receiver still selected the disputed claim, controlled what crossed each boundary, independently checked the advice and repaired both drafts. This exercise used manual authorization and existing Delegate jobs. It leaves automated commissioning and the value of routine extra review open.
