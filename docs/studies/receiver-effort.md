# When does a local Maintainer earn a second job?

**For the next small, well-scoped Lab change, send it directly to one Worker.** Give the receiver a focused test command and one independent way to check the claim most likely to be wrong. Spend another local job when a specific unanswered question could change the receiving decision.

We tried this on two real maintenance issues. Both implementation routes produced usable patches. Both initial local reviews ran out of time. [One longer follow-up](#did-the-reviewers-just-need-longer) found a gap even in the receiver’s revised tests. The receiver selected the implementation from the reviewed route on both issues, based on the submitted code and tests. Neither choice can be credited to a review.

[Follow-up with Glimmer](glimmer-maintainer.md) · [Campaign lessons](#what-changed-over-the-campaign) · [Operating choice](#the-next-assignment) · [Effort accounting](#what-we-paid-for)

## Two issues, four submissions

| Issue | Direct dispatch | Implementation before review | Extra review | Total with review |
| --- | ---: | ---: | ---: | ---: |
| [Digest cleanup](https://github.com/othercriteria/harness-lab/issues/415) | 56.9 s | 38.9 s | 104.0 s | 142.9 s |
| [Workload tests](https://github.com/othercriteria/harness-lab/issues/416) | 56.9 s | 49.9 s | 104.0 s | 153.8 s |
| **Total from unrounded times** | **113.9 s** | **88.8 s** | **208.0 s** | **296.7 s** |

The reviewed route cost **182.9 more dispatch seconds** across the two issues, even with its two faster implementation runs. It displaced no receiver step. On both routes the receiver still chose the files, reviewed code and claims, checked behavior independently and strengthened the tests. The additional route required preparing two review packets, checking their links to the submissions and distinguishing two missing answers from negative judgments. Each transition added about 0.95 s between jobs.

All four patches met the core code requirements before receiver edits. The integrated revisions passed all 740 portable tests. One direct handoff overstated what a test showed. We kept that evidence question separate from whether its code worked. The receiver found two gaps common to both routes.

### Digest cleanup

Both Workers computed a bounded prefix and its clipping flag together. We compared each candidate’s serialized output to the base on 30 synthetic histories, including unavailable snapshots and eviction. Every comparison matched. In a separate probe we counted calls on six distinct strings. The base called the sizing function twice per string. Both changes called it once. We did not measure end-to-end speedup.

The selected submission checked expected path values through the public digest. The other also tested its helper directly and used that same helper as the expected answer in one integration test. Both suites missed the same change to the shared helper’s default limit, from 256 bytes to 257. An extra quote takes **two** encoded bytes, so 128 quotes overflow either limit. Appending an ordinary letter to 127 quotes puts the encoded string at exactly 257 bytes. The receiver added that case to a recorded command next to an exception string that fits exactly.

The reviewer spent three calls trying to import tests under Python’s isolated mode, which omits the workspace from the import path and ignores `PYTHONPATH`. It eventually ran all ten tests after adding the workspace explicitly. It also looked for Git history in the snapshot. It reached its deadline without submitting a challenge. The implementation briefs supplied a working command. The review brief omitted it. We cannot tell whether supplying it would have changed the outcome.

### Workload accounting

Both test submissions rejected nine of ten changes to scoring and projection. They detected duplicate trial identities, conflating different trials in one run, reversed clocks, counting pending work, mislabeling pending work, counting past completion, reporting the wrong completion time, awarding late credit and hiding lateness. Neither distinguished an inclusive deadline from an exclusive one.

The selected submission checked a reversed phase between dispatch and pilot return, covered additional receipt errors and asserted the decisive time for two trials in one run. The other report suggested that tests showed budget expiry takes precedence over a stop reason. Its paused example was still within budget, and the expired example supplied no stop reason. The reading of the code was sound. The test claim went further than the examples.

The receiver added an acceptance **exactly** at the deadline and checked that a rejection after completion stays visible without changing the decisive time or count. The [reviewed workload tests](../../tests/test_workload.py) detected all ten changes and the [reviewed digest tests](../../tests/test_resumption_digest.py) detected all four sizing changes. These are selected diagnostic faults. They say little about untested behavior.

The workload reviewer tried to inspect Git and a neighboring test outside its snapshot. It did run all 13 submitted tests successfully. Its last model request spent 28.2 s before the deadline. No proposed check reached the receiver.

## Did the reviewers just need longer?

We chose 100 s because earlier [first reads](review-challenge.md) and [requests for a supplied check](../../examples/maintainer-decisions/README.md#what-happened-on-the-display-review) had often taken about 32–49 s of dispatch. Those jobs could select a check or answer a narrower question. Here we asked for an original code substitution and two predictions. The 100 s slot left 94 s after the verification reserve. Both reviewers used it all.

After recording the choices we ran two **additional** review jobs at 240 s each, reversing the order. Each saw the same candidate, brief, seed, public condition and recipe as its first review. We kept the same 6 s verification reserve. This was a fresh attempt with a different visible clock. It could diverge immediately.

The Workers on that route used 29.6 and 40.5 task seconds. With a shared 300 s task allowance, either could have left 240 s for review and 10 s for a probe. That observation motivates releasing unused reservations. It doesn't tell us how a live scheduling policy would perform. These extra jobs are charged separately, and neither replaces the original outcome.

**One review improved the receiver’s own draft.** The longer digest reviewer finished in 106.6 task seconds (116.9 s dispatch). It tried setting `cwd_clipped` to a constant false in a scratch copy and correctly reported that all ten submitted tests still passed. The receiver had already spotted missing coverage of recent checks and added a test. That draft checked a long command beside a short working directory. All eleven tests **still passed with the proposed mistake**.

The receiver inspected the one-line change and independently confirmed both results in isolation. We used a directory of 43 copies of `é` instead of the suggested 300-character component. Its name takes 86 bytes on disk, but its escaped JSON string takes 260 bytes. The final test checks the visible prefix, the positive clipping flag and the identity of the full directory. The same one-line mistake now fails. The reviewer supplied the missing contrast. It found a weakness in coverage, not a defect in the implementation.

**The other review stopped with time left.** The longer workload reviewer made two shell calls. Three successive reasoning interruptions then exhausted the format retry allowance. It stopped after 122.4 task seconds (131.9 s dispatch) with no challenge. The raw status was `RepeatedFormatError`. The interruption receipts explain what happened. [Observatory follow-up](https://github.com/othercriteria/harness-lab/issues/418)

The two diagnostics added 248.9 s of dispatch, bringing all eight jobs to 659.5 s. The first isolated replay of the digest proposal took 0.09 s inside the evaluator. We separately tested the receiver's draft and final revision. The probe driver initially selected the common sizing helper and stopped before execution because the proposed text was absent. We corrected the target to the digest. None of this checks how often a longer review helps, or whether the original attempts would have recovered if extended.

## What changed over the campaign

We started with a question about authority. Could a local model take over some of the receiver’s decisions? The studies made a more specific question useful. **What observation would let the receiver spend less time reconstructing this change?**

| What the receiver needs | What we learned | Practice worth keeping |
| --- | --- | --- |
| A judgment on a disputed claim | [Three independent first reads](maintainer-first-read.md) reversed after seeing the same unsupported recommendation. | Keep the original source, the observation and the proposed conclusion distinguishable. |
| A check that matters | [Four reviewers](maintainer-evidence.md) endorsed a patch after seeing the module it left behind. Four shown the subsequent broken import asked for repair. | Test the next consumer. A passing producer can leave unusable state. |
| A compatibility check | [A local planner](compare-first.md) supplied two inputs that exposed a regression despite seven passing Worker tests. | Give the planner a stable comparison target and say which differences are allowed. |
| Evidence against a plausible mistake | [Two of four challenges](review-challenge.md) isolated their intended defects. Ordinary reviews made the right decisions on all four, twice for faulty reasons. | Ask for one example and a prediction when there is a concrete doubt. Inspect the premise before trusting a match. |
| A second attempt | [Commissioned repairs and direct repairs](sequential-assignments.md) each won one pair. Splitting a small test job took longer and caught less. | Split for a specific constraint. Charge both attempts and check their integrated result. |
| Help choosing inputs | [The scope planner](scope-selection.md) found the right edit paths and assigned an impossible full-suite check to the reduced workspace. | Give each check an owner who has the files needed to run it. |

[Replaying an assignment](../../examples/maintainer-decisions/README.md#follow-an-assignment-across-jobs) and [returning from one live check](../../examples/maintainer-decisions/README.md#yield-for-one-live-verifier-check) let us trace who asked, what ran and which bytes the result concerns. Those capabilities remain useful when the receiver chooses the next step manually. A denial tells the caller what evidence is missing. It says nothing about whether a patch works.

## The next assignment

1. **Start direct.** For a bounded refactor, give Worker the focused test command and have the receiver compare old and new behavior. For test work, identify one wrong implementation that should fail. Keep a check of that mistake independent of the test author.
2. **Commission a question, if one is still open.** A useful request names the disputed behavior, the exact candidate and a result that would change the next action. Ask for a small distinguishing input or use an existing check. Avoid asking a reviewer to rediscover the workspace or produce a general endorsement.
3. **Stop when the receiver can decide.** An authorized observation may already settle the question. Ask for a return when it contradicts the predictions or leaves a choice of repairs. Preserve failures and charge the extra work even if the receiver eventually lands the original patch.

The next reason to automate more of the call sequence would be a recurring assignment where the receiver repeatedly approves the same narrow action and can show which work it saves. Until then, keep the authority to commission a child with the receiver.

## What we paid for

The same hosted receiver (OpenAI GPT-6.3-Astra) wrote both issues in the preceding exercise, selected the files and prepared one brief per issue. Each pair started from [the same base](https://github.com/othercriteria/harness-lab/tree/fd10c8a00665aa7c7af13abac7fb1715b3cb5dde). Both routes used Swift-Inkling `apprentice-swift-32k-dspark7-v3` and the same implementation seed within a pair. We reversed route order for the second issue. Workers could see their own budgets. Changing the time available can change a submission before any reviewer sees it.

| Allowance per issue | Direct | With local review |
| --- | ---: | ---: |
| Implementation, including 12 s for verification | 300 s | 190 s |
| Fresh local review, including 6 s for format checks | — | 100 s |
| Optional receiver-authorized probe | — | 10 s |
| Total dispatch allowance including setup and cleanup | 600 s | 600 s |

These were job reservations. Receiver preparation, manual gaps, independent controls and integration sat outside the clocks. Dispatch measures time from job submission through cleanup. It approximates exclusive GPU time and includes work on the CPU. No service or model setup costs are added twice. Neither human attention nor hosted inference was metered.

The reviewer got the issue, staged files, diff and handoff from its own Worker. It could inspect and run public material in isolation. We asked for one plausible change to production code, a distinguishing input, predictions and advice. The receiver could reject the proposal or replay the exact change once in a disposable copy. A format check alone couldn't establish the example was useful. We reserved no second opinion or automatic repair.

We fixed acceptance criteria before dispatch. During execution, before reading submissions or advice, the receiver wrote additional diagnostic checks. For each pair the receiver read both patches and handoffs under shuffled labels, recorded provisional decisions and only then consulted the advice. A shorter diff for the digest exposed file timestamps before the decision, making its route order inferable. We suppressed timestamps on the workload pair. One hosted model assessed both submissions, had seen the original code and knew the two budgets. It could learn from the first submission while reading the second. These are development examples with experimental admission and no separate blind reference.

## What did the receiver still do?

The hosted receiver began work on both issues at 04:38:03 UTC on December 19, 2026. About 102 seconds elapsed before the first job submission. That included reading the issues and source, choosing the inputs, setting the budgets, registering four packages and opening the session. The six frozen jobs took 410.6 s of dispatch, including 38.4 s loading models and 1.3 s of in-task verification. The last job closed at 04:46:40 UTC. Both provisional choices were on record by 04:46:59 UTC.

Those clocks overlap receiver work. We wrote diagnostic checks during inference and reviewed the first pair while the second was running. Subtracting the jobs from elapsed time would hide that work. No human adjudication was requested. We can count decisions but cannot convert this exercise into minutes of human or hosted attention saved.

The live operation would need one scope choice, one acceptance standard and one integration per issue. The receiver here also had to compare two implementations, conceal their routes, design fault controls and audit the experiment. Those last costs belong to this study. On an ordinary assignment the incremental burden of the reviewed route would still include preparing the review inputs, screening the response and checking any proposed example before relying on it.

[Full study receipt](../../results/receiver-effort-407.json) · [Assignment design](../assignments.md) · [Receiving checklist](../delegate-preparation.md)

In the receipt, each issue number has a direct Worker (`d`), a Worker selected for review (`m`), the original reviewer (`r`) and the additional reviewer (`x`). The `mapping` links shuffled labels to jobs. Compare `provisional` with `resolution`, then follow the two `application` records to the accepted hashes. Under `replays`, a pass on a deliberately altered version means the mistake escaped detection.
