# When should a local reviewer get another turn?

**Ask for a prediction when a claim is worth checking. Reserve a second review for surprises.** In four paired reviews, ordinary code reading got every accept or repair decision right. Two reports also gave the receiver false reasons. Asking Swift to propose a check produced useful evidence on two defects, a bad prediction it later corrected, and a valid request that our own checker rejected.

## Four decisions, three returns

We asked a local Maintainer to review an [offline trace counter](../../examples/harbor-terminus/repeated-actions.md#how-many-calls-repeated). Each staged reviewer could decline the extra check. All four requested one. Each named a field and predicted two values, one for the contract and one for a plausible mistake. The returning reviewer saw the candidate's result without a label saying which answer was right.

| Candidate | Ordinary review | Challenge and return | What the verifier established |
| --- | ---: | ---: | --- |
| Ignores changed command output | Repair, 45.3 s | Repair, 71.7 s | Same command with different output counted as one repeat. Expected zero. |
| Original sound version | Accept, 34.3 s | Unresolved, 47.3 s | Our format check rejected the prediction before execution. |
| Rounds each duration | Repair, 39.3 s | Repair, 88.5 s | The example could not distinguish the rules. |
| Drops measured zero | Repair, 49.4 s | Repair, 64.6 s | The sum stayed zero. The count of timed repeats was zero instead of one. |
| **Total dispatch** | **168.2 s** | **272.2 s** | **No recommendation reversed.** |

The challenge jobs spent 153.2 s on first reads and 119.0 s on returns. The three intervening gaps added 5.4 s, including 2.9 s in the isolated evaluator with setup and cleanup. Times exclude preparing the assignments and reviewing the advice. The ordinary jobs used one start each. Nothing here establishes a net saving in receiver effort.

**What would the receiver need to correct?** The ordinary reviewer of the changed-output defect also said a genuinely repeated exchange could be missed. Matching on the request alone can inflate the count or misidentify the previous occurrence. It still counts every exact repeat. The ordinary reviewer of the zero defect claimed that `type(True) is int` and disputed a passing test. The code checks exact types, so it excludes Booleans. Independent replay confirmed the test result. Both reports contained valid reasons to request repair alongside those errors.

All three completed return reviews gave usable reasons. One described missing test coverage ambiguously after citing the new zero-duration observation. The original tests lacked that case, while the new probe covered it. We kept these judgments separate from the decisions and the mechanical format checks.

## The probe that got both predictions wrong

The [counter](../../examples/harbor-terminus/repeated-actions.md#how-many-calls-repeated) sums tool durations **only on repeat calls** and rounds the sum to milliseconds. One candidate rounded each duration before adding it. Swift read the code correctly and requested a check. Its trace contained the same command with the same output twice, each call taking 0.123456 s.

| Trace | Repeats | Correct sum after rounding | Faulty sum |
| --- | ---: | ---: | ---: |
| A A, as requested | 1 | 0.123 s | 0.123 s |
| A A A, after adding an initial call | 2 | 0.247 s | 0.246 s |

The first reviewer predicted the second row for the first trace. Verifier reported 0.123 s. The returning reviewer explained why that measurement satisfied the contract, kept the repair recommendation and gave the right prediction for two repeats. It attributed the diagnosis to reading the code. We verified the revised example separately after the panel. No second probe went back to Swift.

The ordinary reviewer independently proposed two repeats of 0.0004 s and predicted 0.001 s versus zero. That also worked. Here the extra review corrected a mistake in the proposed test. Both approaches identified the code defect on the first read.

## The checker rejected a useful request

The reviewer provisionally accepted the sound counter, then proposed a second call with a recorded duration of −5 s. The contract excludes it. A faulty counter that included negative durations would report −5 s instead of zero. Our format check accepted the input but required both predictions to be nonnegative. We accidentally imposed a property of the correct implementation on its proposed failure.

That review finished cleanly and failed verification. Under the frozen rules the staged path has **no final verdict** for this case. Its provisional report also attributed Boolean coverage to the six examples. Only the separate Worker test included that case.

After the frozen panel we allowed signed numeric forecasts in the experimental checker and replayed the unchanged report. The probe returned zero. A fresh returning reviewer accepted the sound candidate and attributed the result correctly. This cost another 34.8 s of dispatch outside the table. The corrected checker lives in the study receipt. No production review interface changed.

## What was held fixed?

We started with the [original Worker submission](repeat-total.md) before the receiver expanded its tests. One candidate kept the code intact. Each other candidate changed one part of the scan. The old and proposed code, the added test and the recorded outcomes were available for review. All four versions passed the same 19 reader tests and six planning examples. Each supplied example preserved every existing field in both display modes. Private controls established which versions required repair before dispatch.

Each candidate got two fresh reviews with Swift-Inkling IQ4_NL, DSpark 7, 32K context and streaming recovery (`apprentice-swift-32k-dspark7-v3`). Within each pair the first jobs shared a seed and the same four input files. We alternated which approach went first. Each reviewer could inspect the code and evidence. We asked both to leave execution to the verifier. They saw the original task. We withheld the candidate labels and private checks. These are familiar development cases with deliberately small changes, one pair per case.

- **Ordinary review** had 210 task seconds to recommend acceptance, repair or escalation, including 10 seconds for verification.
- **Challenge** had 110 task seconds to make a provisional recommendation and optionally name one wrong rule, input, field and two predictions. A decision without a probe could stand. The controller sealed the request, checked its shape and passed only bounded data to a fixed isolated evaluator. A fresh reviewer got the original files, prior advice and actual observation, with 98 task seconds to decide. The two jobs each reserved 5 seconds for format checks and the probe had 2 seconds. The recommendation never authorized a change.

The dispatch ceiling was 420 seconds per route. The staged route reserved 4 of those seconds for the evaluator. We measured the actual gap between jobs as well. The comparison changes the instructions, division of time, number of starts and available evidence together. It cannot isolate the effect of a second model call.

## What to try on the next assignment

Keep a probe when the receiver can cheaply check its premise. Preserve the input, both predictions, observed value and exact revision. We replayed each submitted input on all four versions. The changed-output and zero probes each singled out the intended fault. The other two distinguished none of the four versions. In particular, excluding a negative duration was correct on every candidate.

When the result agrees with one prediction, the receiver may already have enough to judge the claim. When it agrees with neither, ask for reconciliation. Keep checker rejection distinct from both outcomes. This is a policy to test on fresh work. Agreement alone cannot establish that the predictions were sensible or that a patch should land.

[Original submissions, predictions, probe results, costs and independent judgments](../../results/challenge-403.json) · [Original repeat-counter study](repeat-total.md) · [Bounded handoff proposal](https://github.com/othercriteria/harness-lab/issues/406)
