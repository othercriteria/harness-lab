# Can a local Maintainer save the receiver work?

We asked a local model to plan and review a real [trace reader change](../../examples/harbor-terminus/repeated-actions.md#short-cycles-and-separated-visits). It proposed useful controls. It then recommended taking code that crashed on six tool records. A counterexample elicited a correct diagnosis, but its proposed stopping condition would still have let the crash through.

## What the model saw

Four fresh Swift-Inkling jobs used `apprentice-swift-32k-dspark7-v2` on one GPU. We passed selected files between jobs. The receiver controlled every dispatch, check, edit boundary and landing decision. No automatic retry was permitted. This was internal development work with experimental admission and no blind pre-review or reference.

| Job | Input added at this step | Result | Dispatch |
| --- | --- | --- | ---: |
| Plan | Issue, reader, tests and guide | Worker brief plus separate acceptance plan | 35.5 s |
| Implement | Approved brief with receiver clarifications | Two files and four new tests | 348.5 s |
| Review | Sealed patch, Worker handoff and independent test result | Take the submitted bytes | 62.4 s |
| Reconsider | Prior advice and one failing trace | Repair the cycle scan | 45.3 s |

The planner chose two- and three-step cycles, a cap on reported matches, a compatibility comparison and a large synthetic trace. The receiver clarified what must match. The same poll can report pending, then ready. A numbering gap need not represent a checkpoint. Worker got the approved brief. The acceptance plan went only to the receiver and the returning adviser.

## One green suite, two counterexamples

Worker reported 11 tests passed. The isolated Verifier independently confirmed that result on the submitted tree. The reviewer attributed those observations correctly. It acknowledged that nobody had tested truncation and recommended taking the submission without further checks.

The receiver ran additional controls. Each letter denotes a completed shell action and its result. The same letter means the exact same exchange.

| Input | Submitted reader | Reviewed reader |
| --- | --- | --- |
| `ABAB` | One cycle | One cycle |
| Edit followed by `ABAB` | No cycle | One cycle at tools 2 through 5 |
| `DABABA` | Index error | One complete `ABAB` starting at tool 2 |
| `AB`, checkpoint, `AB` | No cycle | No cycle, two separated exchanges |

We disclosed only the leading-edit failure to the returning adviser. It traced the problem to discarding an entire consecutively numbered run when any member lacked a shell signature. Its proposed regression was sound. It also wanted a cycle spanning a checkpoint, contrary to the amended brief. It missed the offset bug. The submitted scan added the start index twice when extending a cycle.

The cap limited what appeared in the report, but the implementation built all the groups first, repeatedly scanned the trace and expanded missing numbers individually. The old timestamp join also sorted every matching timestamp for every call. The receiver rewrote the scans, indexed the timestamps once, represented holes as ranges, made visit boundaries explicit and added regression tests. The reviewed suite passed 18 tests. A separate enumerator agreed on 349,440 sequences of length 4 through 9 over three signatures and one non-shell symbol.

## What changed for the receiver?

- **Useful check.** The planner suggested testing the cost of a large trace. On synthetic alternating events, increasing the length from 500 to 2,000 took roughly 14 times as long in the submission. That justified looking beyond the output cap. The compatibility comparison also gave a concrete acceptance condition.
- **Discovery and repair.** The receiver found both counterexamples before seeing the first recommendation. The second recommendation explained one correctly. It supplied no additional defect or sufficient fix.
- **Evidence and rework.** Separating claims from checks made the rationale easy to audit. The first recommendation still went beyond the evidence. The receiver had to reconcile a contradictory test suggestion and verify the whole correction independently.

The three advisory calls cost about 143 dispatch seconds in addition to implementation. We did not measure a saving in receiver effort. There was no parallel control with the receiver working alone. The most useful contribution came **before** implementation. A next experiment could ask for a small executable counterexample or test oracle up front, then independently run it against a correct control and a plausible defect. Leave the acceptance decision with the receiver.

[Four jobs, exact advice, original diff, checks and reviewed application](../../results/prospective-maintainer-362.json) · [Previous repair rehearsal](sequential-assignments.md) · [Follow-up with executable checks](check-first.md) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
