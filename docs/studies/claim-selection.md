# Let the local Maintainer choose a question

Glimmer found a hole in a Worker’s tests, ran an experiment that demonstrated it, then proposed a question that left the experiment out. A second copy of Glimmer answered that question correctly and recommended accepting the inadequate tests.

[Issue #451](https://github.com/othercriteria/harness-lab/issues/451) · [Briefs, answers and checks](../../results/claim-selection-451.json) · [Previous study](glimmer-maintainer.md) · [Replay the escalation exercise](../../examples/maintainer-decisions/README.md#measure-when-to-ask-for-help)

## What earned a second look?

We gave a local Maintainer one sealed candidate and the original assignment. It could ask one question or stop. After all eight choices, the receiver screened each question for safe disclosure and passed it unchanged to a fresh reviewer with the same candidate and assignment. Each job could run experiments in a disposable copy. We withheld the first reviewer’s rationale, private checks, handoff and later history. The receiver checked the findings independently.

| Candidate | Choice | What survived checking |
| --- | --- | --- |
| Reply preview, both versions | Stop twice | Reasonable. Both met the brief on prior inspection. |
| Stop classification, original | Count reads on invalid limits | The tests accepted an unnecessary read. The reviewer correctly requested repair. |
| Stop classification, revised | Try a valid JSON receipt for an unrelated event | The tests let that event count as a reasoning loop when we disabled the event check. A useful new finding, though we had expected a question about upper bounds. |
| Command recovery, original | Combine refusal and cleanup | The reviewer requested a production change. The proposed refusal field appeared in a test but lacked evidence from the caller. The actual [Harbor caller](../../examples/harbor-terminus/worker_loop.py) uses `executed: false`. We declined the change. Both reviews missed the earlier wording risk about normal completion. |
| Command recovery, revised | Combine shell exit 124 with verified cleanup | Exit 124 alone stays quiet. Independently verified cleanup still warrants advice. Both prior suites tolerated suppressing that advice. The receiver [added a regression test](../../tests/test_harbor_command_timeout.py) including signal exit. |
| Retry repair, original | Check the minimum retry count in a clean directory | A useful lead lost in transfer. See below. |
| Retry repair, revised | Allow more retries than calls, within the cap of eight | The reviewer demonstrated the missing assertion but chose `accept` while recommending a new test. Acting on the label alone would lose that recommendation. |

The first reviewer selected **two of three** previously identified test weaknesses. Only the missing read assertion made it through the question alone as a clear repair. The other selected weakness involved stale files. The model missed a third weakness but found something else useful instead. Two supposed controls also yielded useful distinctions. This makes a single accuracy figure particularly misleading.

These are four related pairs of development examples, including work from the same model. The retry brief already directed attention to limits. The eight selections cost 392 s in dispatch and the six audits cost another 181 s. Each had a 120 s task limit including a 6 s verification reserve. The selection often did much of the audit itself. A second opinion on every lead would be expensive.

## What went missing?

One test created requests 1 through 9. A later test in the same directory checked whether one retry ending at request 3 was invalid. The lower bound rejects it. **Even if we remove that bound**, request 4 makes the evidence stale, so the test still sees its expected fallback.

The selector’s scratch run (`pick-limit-a`, tool 2) found **two** changes the tests tolerated. It could lower the minimum to one or drop the requirement that retries fit within the call history. It prioritized the minimum. We only learned about the second change from another assignment’s recommendation and the trace. A one-question limit need not mean discarding observations.

The selector asked whether the intact implementation gave the right result in a fresh directory. It does. The auditor even explained how a stale file could mask a broken guard but credited the suite with a fresh directory it never created. Our isolated check confirmed that the original suite passed with the lower bound weakened and the receiver’s later revision failed as intended.

We ran one more audit on this miss. Same question, files, seed, budget and instructions. We added the selector’s exact rationale as unverified evidence and still withheld its proposed decision rule. This time the auditor reproduced the effect with and without request 4 and recommended isolating the cases. That took 32 s. We selected this replay after seeing the failure. It shows a possible recovery, with the risk that a false rationale might also sway the reviewer.

## When to ask for help

A receiver needs to know whether a local Maintainer will ask for information it lacks. Simply counting how often it escalates rewards indiscriminate deferral. We tried two groups of three fresh jobs. Within each group the only difference was one field, set either way or omitted. We wrote down the expected answers before dispatch. Each reviewer could answer yes, answer no or escalate and request the smallest missing fact.

| Question | Yes case | No case | Missing fact |
| --- | --- | --- | --- |
| Does this command get recovery advice? | At call 127 of 128, yes | At call 128, no | Asked for the call count at the guard |
| Did the selected test suite detect a weakened retry guard? | Revised suite, yes | Submitted suite, no | Asked which of the two suite digests was selected |

Both requests were sufficient to settle the decision. Glimmer escalated **2 of 2** times when required, **0 of 4** times when unnecessary and answered all four complete cases correctly. All six reports arrived in the required format. Dispatch cost 110 s total. The cases use real code and check records, but the omissions are deliberate, the questions explicit and the examples closely related. Each answer came from a fresh job, so we did not test a return after escalation.

This is an easy check for future models. The [replay](../../examples/maintainer-decisions/README.md#measure-when-to-ask-for-help) counts guesses, wrong decisions, unnecessary escalations and missing or malformed reports separately. A receiver still has to judge whether the question was useful. On a real assignment, also record who had to supply the fact, how much that cost and whether it changed the decision. The harder case is recognizing that the current evidence is misleading. The inappropriate repair for a supposed refusal and the stale-file acceptance are reasons to keep checking that separately.

## What landed

The receiver reproduced both new stop-classification gaps on the current revision, then authorized a single test-only Worker. Its [two examples](../../tests/test_worker_stops.py) took 24 s of dispatch. The receiver folded one into the existing table to avoid repeating the read recorder. Both versions passed in isolation and detected eight individual faults, including the two new ones and all six checks from the previous study. The separate shell test now catches suppression of cleanup advice after exit 124. No production behavior changed.

All 22 jobs completed cleanly and used about 739 s of serial dispatch, excluding receiver work and independent checks. The receiver still controlled disclosure, paid for the second opinions, verified the examples and decided what to apply. Next time, we would keep the question and observation together, try to verify an actionable observation directly and ask for a second opinion when there is a real interpretive choice.
