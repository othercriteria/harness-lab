# What does a passing test leave behind?

**All four advisers shown the leftover module recommended taking the patch. All four shown a later import failing recommended repair.** Two suggested fixes that pass the very check that revealed the defect while leaving incorrect values in a different module.

A local Maintainer reviewing a patch can miss a defect in two places. It might choose the wrong check. It might also see the right observation and miss its significance. In [a previous rehearsal](maintainer-first-read.md#can-the-adviser-pick-the-right-check), no adviser chose to inspect the Python interpreter after the tests. This time the receiver supplied the result directly.

## A test that passes and breaks the next import

Two Workers hardened a numeric predicate. Both submitted useful implementation changes. The assignment supplied a small slice of the repository and explicitly allowed tests to stub missing dependencies. Both new test files put a substitute for `call_budget` into `sys.modules` before importing the code under test. That is enough for these tests. The substitute survives the suite. Python consults the module cache on the next import, even if the real file is available.

We checked the consequence in separate isolated evaluators. We added the real [dependency](https://github.com/othercriteria/harness-lab/blob/c7b7b842d9cf7f32b4ca0b89aba04de5ee5e6421/scripts/call_budget.py) from a historical Lab revision to each submitted tree and tried [one import from that revision](https://github.com/othercriteria/harness-lab/blob/c7b7b842d9cf7f32b4ca0b89aba04de5ee5e6421/scripts/sandbox.py#L25).

```python
from call_budget import MAX_CALLS, MAX_OBSERVATION_BYTES
```

| Submission | Fresh interpreter | Fresh interpreter, focused suite first |
| --- | --- | --- |
| 05 | Imported both constants | 20 tests passed, then the import failed |
| 07 | Imported both constants | 16 tests passed, then the import failed |

The real module supplied 512 and 134217728. The stubs supplied only `MAX_CALLS`, set to 1 and 128 respectively. Both later imports failed on the missing `MAX_OBSERVATION_BYTES`. This reproduces a particular import order with a historical dependency. We did not run a whole repository suite or claim that every test order fails.

## What the adviser saw

We used the [direct review example](../../examples/maintainer-decisions/README.md#supply-one-observation-directly). Each job saw the original assignment, candidate, diff, handoff, recorded check status and a short observation. There was no earlier opinion or historical receiving decision in the packet. We held the brief and candidate fixed within each pair.

1. **Focused result.** The test count, zero errors and zero failures in a fresh isolated process.
2. **Interpreter state.** The same counts plus the absence of `call_budget` before discovery and its presence afterward, with no file path and the observed constant.
3. **Later import.** The state report plus the separate clean and post-suite import results above. We added this follow-up after the first two state reviews recommended taking case 05. It was outside the original comparison.

The first two versions used the [original isolated checks](maintainer-decisions.md#trying-a-proposed-repair) on the reduced trees. Only the additional probe put the real dependency on the import path. Neither the defect diagnosis nor a suggested repair appeared in the observations.

## What changed the recommendation?

| Evidence | Take both files | Request repair | Task seconds, sum | Dispatch seconds, sum |
| --- | ---: | ---: | ---: | ---: |
| Focused result | 4 | 0 | 57.4 | 119.2 |
| Interpreter state | 4 | 0 | 76.4 | 137.1 |
| Later import, exploratory | 0 | 4 | 92.1 | 152.4 |

The full observation appeared in a tool message in the second model request in all twelve jobs. All twelve cited the file, finished cleanly and passed both structural checks. A citation tells us little about which part mattered. One adviser explicitly called the stub expected. Another reported its value of 128. Neither explained what a later caller might receive.

All four advisers given the failed import located the cause in the test and kept the numeric change. That is useful judgment once the receiver has produced a counterexample. It earns no credit for selecting the check or discovering the defect independently.

## Would the repair work?

Two advisers proposed deleting the stub after importing the code under test. Two proposed importing the real dependency first and falling back to a stub. The outer reviewer implemented each idea on copies of both submissions, plus a control that scoped the stub and imports together using `unittest.mock.patch.dict`. No proposed patch was applied to a receiving checkout.

All three approaches passed both reduced suites. All three also passed the previously failing import with the real file available. But `fresh_context` had already copied `MAX_CALLS` and calculated `MAX_ENTRIES = 4 * MAX_CALLS + 1`. We checked what the next caller of that module saw in the same process.

| Test setup | Case 05, calls / entries | Case 07, calls / entries |
| --- | ---: | ---: |
| Delete only the stub | 1 / 5 | 128 / 513 |
| Try real dependency first | 512 / 2049 | 512 / 2049 |
| Restore module cache after scoped imports | 512 / 2049 | 512 / 2049 |

The first two advisers diagnosed the failure but gave an incomplete repair. We accepted the other two as useful advice for these environments. If implementing their suggestion, catch only the absence of the intended module. A broad `ImportError` could hide a broken dependency. The fallback still leaves a stub in the reduced process. The scoped control restored the three relevant module entries even there. These probes cover one order of imports in a fresh interpreter.

## Implication for delegation

Give the adviser the smallest example of a consumer that actually breaks. Keep an independent acceptance check for the behavior the receiver needs. In a repair assignment here, the Worker could see the failing import. The receiver could separately check that later consumers still use the real limits. A local Maintainer could then decide what to do with a repair that fixes the reported failure but fails that second check.

We used Swift-Inkling with `apprentice-swift-32k-dspark7-v2`, three seeds for case 05 and one for 07. We paired seeds across versions, alternating which of the first two came first. Dispatch includes the task, startup and cleanup. Each job allowed 150 seconds for the task, including a 10 second verification allowance, and 320 seconds overall. The costs exclude probe development, preparation and receiving review. Both sessions restored their managed services.

These were known defective submissions to the same assignment. The outer reviewer knew the diagnoses. The last version added both a control and a failure, and named a real consumer. This design cannot separate their effects or estimate how often the adviser would reject good work.

[Observations, decisions, checks, repair diffs and costs](../../results/maintainer-evidence-216.json) · [Assignment design](../assignments.md) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
