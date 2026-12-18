# When should a Maintainer commission another Worker?

We tried two ways to divide work on one GPU. In the first, a local Maintainer decided whether to ask for a repair, supplied advice to a Worker and assessed its return. In the second, the receiver split a test assignment by behavior before any work started. Each had a single-Worker control. We used ordinary Delegate jobs and manual authorization throughout.

## A repair request can help or hurt

Two Workers had previously written passing numeric tests that interfered with subsequent imports. In the [evidence study](maintainer-evidence.md), local advisers recognized the problem when shown an actual downstream failure. Could they steer another Worker to a usable change?

We revisited submission 05. We preserved the implementation and allowed edits to one test file. Each Worker saw the same file tree and the same failing import. In the commissioned path, a local Maintainer first reviewed the original submission. The operator checked its request against the allowed scope and appended the exact suggested next step to the Worker brief as fallible advice. A fresh invocation of the Maintainer then received its earlier request, the sealed child revision, diff, Worker handoff and independent observations. No model controlled a host action.

| Pair and path | Repair on the real dependency | Dispatch, seconds | Between jobs, seconds |
| --- | --- | ---: | ---: |
| A direct | Later import works, cached limit still 1 | 49.25 | — |
| A commissioned | Correct limit of 512 | 98.80 | 30.07 |
| B direct | Correct limit of 512 | 43.20 | — |
| B commissioned | Later import works, cached limit still 1 | 114.79 | 21.02 |

All four passed 20 tests on the reduced checkout and also passed when the real dependency was already loaded. Only two passed when it was available but had yet to be imported. In the failures, removing the stub after use allowed a later import but left `fresh_context` using the fake value. The real dependency had to be available to that consumer when it loaded. Both usable fixes tried the real module first. For production we would narrow their broad `ImportError` handling to avoid masking a broken installation.

### What the receiver could rely on

- **A.** The Maintainer specified the successful strategy and correctly recommended taking the repair. It then asked for verification against the real dependency, overlooking that Verifier had already done that. Worker had used a substitute and disclosed it. The returning adviser confused those two scopes.
- **B.** The Maintainer suggested deleting the substitute. Worker followed that advice. Given the failed consumer check, the adviser revised its own proposal. It now wanted the real dependency tried first and the consumer constants checked explicitly. That is the strategy the direct Worker had used successfully. We did not commission a second repair.
- **Both direct handoffs** described locally constructed two-constant modules as real dependencies without disclosing the substitution. We rejected both handoffs. B's code was usable on independent verification. The commissioned Workers disclosed their substitutes. Their code and claims were reviewed separately.

Each route delivered one usable artifact in two tries. The commissioned route cost 213.60 seconds of dispatch versus 92.45 seconds direct. The additional review gave us a useful diagnosis of a failed repair. It also introduced an unnecessary request to recheck a passing one. Keep direct implementation as the baseline. The next reason to spend another model call would be a concrete unresolved observation.

### How to read the comparison

Each route had 660 dispatch seconds and 330 task seconds including 30 reserved for verification. The staged allowances were 180, 300 and 180 dispatch seconds with 90, 150 and 90 task seconds. Unused allowance stayed with each slot. Intervening time includes manual inspection and preparation. It is outside the dispatch cap and does not estimate active human effort. We ran A commissioned first and B direct first. The Worker seed matched within each pair. All eight jobs closed cleanly and stayed within their limits.

The two earlier adviser seeds produced the opposite suggestions this time. The task allowance changed, and a seed does not fix a trajectory. Both the advice and the smaller Worker budget could have affected the outcome. The receiver already knew the issue. This was one diagnostic case, with no application to a live checkout.

[Replay the recorded links and costs](../../examples/maintainer-decisions/README.md#replay-a-commissioned-repair) · [Eight jobs, exact suggestions, diffs and check results](../../results/commission-repair-217.json)

## Should we split a small coverage assignment?

We needed tests for two contracts. One controls which verification plans the Lab accepts. The other limits evidence text and reports malformed records without echoing untrusted input. We froze nine faults in the first contract and twelve in the second before dispatch. Each fault changed one behavior in a fresh copy of the implementation. Only a failing test on the changed implementation counted as a detection. The five existing tests in this reduced tree caught none of the nine plan faults. There were no evidence tests in the tree.

| Assignment | Dispatch, seconds | Tests discovered | Plan faults caught | Evidence faults caught |
| --- | ---: | ---: | ---: | ---: |
| One Worker, both files | 40.30 | 14 | 9 of 9 | 12 of 12 |
| Two Workers, one file each | 58.52 | 17 | 9 of 9 | 10 of 12 |

All three jobs used Swift-Inkling with the same seed and read the same starting files. We ran plan, combined, then evidence. Each route had 480 dispatch seconds and 240 task seconds including 10 for verification. We divided those allowances equally between the two split jobs. The table sums actual dispatch time, including the focused checks. The independent sandbox runs cost another 1.26 seconds for the combined submission and 1.34 seconds for the split submission, excluding orchestration and review. The intervening control job is outside the split cost.

The evidence Worker checked for leaked **keys**, but missed an error that echoed the rejected **text**. It tested missing and extra fields together, so an implementation that accepted missing fields whenever there were no extras slipped through. Its handoff accurately described the narrower tests. The plan Worker reported five new test classes. It wrote five methods in one class.

Both plan submissions put new tests below `unittest.main()`. Discovery passed, but running the file as a script exercised only the five old tests. We took the combined submission, moved the guard, reused fixtures, tested duplicate names with different commands, separated boundary cases and strengthened key redaction assertions. The reviewed files passed all 16 tests through discovery and ran 10 and 6 tests respectively through their script entry points. They still caught all 21 faults. The Maintainer registered the new suite separately in portable CI.

[Plan, original diffs, handoffs, independent checks and applied file hashes](../../results/split-217.json)

## What to keep between jobs

Both rehearsals used one recipe, `apprentice-swift-32k-dspark7-v2`, on known development work. We used experimental admission without blind review or a sealed reference. A single small split and two repair pairs give us reasons to change a workflow, but cannot estimate how often decomposition helps.

**Start with one Worker when the assignment fits.** Here the split spent an additional 18.22 seconds and missed two faults. A useful reason to split would be a concrete constraint, such as incompatible write permissions or too much material for one context. Check the integrated result even if the edits are disjoint. The evidence Worker could read the original plan tests, which the other Worker changed. Its own green check alone says nothing about that combination.

**Keep one small assignment record outside the jobs.** Observatory can show the trace and disposition for each job and group matching public contracts. The narrower advice, changed write scopes and returning review each produce different contracts. A reader cannot infer those relationships from recency or a shared label. For resumption, keep four things together.

1. The receiving criterion, authorized next action and reason, plus the exact input snapshot or sealed predecessor.
2. Each job ID and idempotency key, recipe, allowed edits and reserved limits. Reconcile an existing submission and its cleanup before dispatching again. For example, after the parent in A, only the 300 second child and 180 second return slots remained authorized, even though the parent used just 37.32 seconds.
3. The child artifact, who observed each result, the dependency or fixture used, and the revision checked. Keep the Worker's report separate from the Verifier's observation. In A the same import was tried in two different environments.
4. The selected contributions and any outer repairs, final file hashes and checks, and the receiving decision. Charge each job once, including rejected work. Keep extra integration time and intervening delays visible.

The [offline replay](../../examples/maintainer-decisions/README.md#replay-a-commissioned-repair) demonstrates the links we could check mechanically. Keep authorization manual for now. The strongest reason to return to a local Maintainer was the failed consumer check in B. A useful next test is whether it can explain conflicting evidence on a fresh change before asking for more work.
