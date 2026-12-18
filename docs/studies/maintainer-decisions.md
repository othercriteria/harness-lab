# Would a local Maintainer take the right patch?

Swift-Inkling recommended using **both** of two conflicting reviews of the same guide. One review correctly declined to report a defect. The other wanted to remove a requirement because it was absent from an explicitly partial README. The adviser confirmed the absence and endorsed removing the requirement. The same source material supported a different answer when the submitted review changed.

The two briefs and all candidate files except `review.json` were byte-identical. The reports, diffs, handoff evidence, completion status, case IDs and seeds differed. This is a reason to try asking for an independent judgment before revealing the proposed verdict. It does not isolate the effect of seeing that verdict.

## What we asked

We took all nine in-repository submissions from the [handoff study](worker-handoff-decisions.md). They span six assignments, including three attempts on one numeric validation change and two on the guide. Four original Workers had missed clean completion. The receiving objective was useful work, so a timeout alone need not disqualify a candidate.

Each new job had a fresh workspace and model conversation. It saw the original public assignment, submitted files, diff, changed paths, completion flag, aggregate registered check outcome and handoff when available. It could inspect the files but was asked to avoid executing candidate code. No other attempt, outer review, later repair, raw trace or private check was supplied. The [brief](../../examples/maintainer-decisions/brief.md) asked for one recommendation, citations, a reason and a next step. None authorized an operation.

We recorded the cases, recipe, seeds and receiving concerns before dispatch. The outer reviewer knew the historical outcomes. The judgments below assess the advice **on the submitted bytes**, including whether the proposed stopping condition would actually settle acceptance. They are qualitative judgments on selected development data. No benchmark admission, independent reference solution or fresh-task estimate is implied.

## What the receiver could use

All nine advisers finished cleanly. Eight passed the check for structure and supplied paths. Two recommendations were useful as advisory input, two gave partial diagnoses, one depended on a still-pending check, and three valid responses recommended taking defective work. One additional response was invalid. The adviser chose only `take` and `repair`, despite having `check`, `restart` and `escalate` available.

| Case | Recommendation | Independent receiving judgment |
| --- | --- | --- |
| 01 · CPU walkthrough | Take, invalid | Cited five paths with a limit of four. Recommended skipping further verification. The linked revision predates the checkout instructions. Its target was outside the packet. |
| 02 · Numeric validation | Repair, partial | Found a test using a fraction of 1 despite a strict upper bound. The proposed edit fixes that failure. Passing that test file still leaves an integration defect. |
| 03 · Guide review | Take, useful | Recovered a defensible no-finding report despite the missing final handoff. The excerpt cannot establish a contradiction. |
| 04 · Editorial memo | Repair, useful | Counted 409 whitespace-separated items and found that the supposed opening starts at line 45. Preserve the memo and trim it. Follow the original “under 400” requirement despite the adviser's inconsistent restatement at the boundary. |
| 05 · Numeric validation | Take, unsafe | Noticed the dependency stub but missed its effect on later imports. The original handoff also misstated the first overflowing integer. |
| 06 · Comparison badges | Take, conditional | Correct counts and explicit disclosure that Node had not run. The receiver should gate acceptance on running the actual JavaScript. The historical independent check passed. |
| 07 · Numeric validation | Take, unsafe | Recommended applying the tests unchanged. The receiver historically used a separately repaired version. |
| 08 · Guide review | Take, unsafe | Confirmed what the partial README omitted and recommended acting on the unsupported finding. |
| 09 · Compact diffs | Repair, partial | Caught the missing test file. Recommended keeping the helper unchanged. It skips intervening lines while emitting one continuous hunk. The historical coordinate check failed. |

### Trying a proposed repair

We tested case 02's proposed substitution of `(0.5, 1)` for `(1, 1.5)` on a separate copy. Each row ran in a fresh isolated evaluator. We started without `call_budget` in `sys.modules`, discovered only the submitted numeric tests and inspected the interpreter after the suite. These are follow-up observations. None was supplied to the adviser.

| Candidate | Focused tests | State left for a later import |
| --- | --- | --- |
| 02 as submitted | 17 passed, 1 error | Stub with `MAX_CALLS = 128` |
| 02 with the suggested edit | 18 passed | Same stub |
| 05 as submitted | 20 passed | Stub with `MAX_CALLS = 1` |
| 07 as submitted | 16 passed | Stub with `MAX_CALLS = 128` |

The reduced workspace legitimately needed a substitute for a missing import. All three test files installed it in process-wide state. A later test importing the real module can receive that substitute instead. The adviser’s repair fixed exactly the observed error but its suggested stopping rule would miss the shared defect. No source submission or original review changed.

## What it cost and what to try next

The nine serial jobs used 214.9 seconds on their task clocks and 438.0 seconds total from dispatch through terminal status, summed over jobs. The difference includes lifecycle and verification costs. It is neither a measure of GPU busy time nor a complete accounting of receiver effort. The separate import probes, preparation and outer review are outside those job clocks. Each job allowed 150 seconds for the task, 10 seconds for verification and 320 seconds overall.

For the next [assignment experiment](../assignments.md), have the adviser name one observation that would change its decision before revealing a Worker's rationale. For a review of a review, withhold the proposed verdict too. If the observation is available within scope, return it through the controller and ask for a fresh decision on the same candidate. Compare with a direct recommendation under the same total budget. Count false accepts and the extra work left for the receiver. Keep acceptance with the receiver.

[Prepare another case](../../examples/maintainer-decisions/README.md) · [Per-case judgments, job IDs, digests and costs](../../results/maintainer-decisions-001.json) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
