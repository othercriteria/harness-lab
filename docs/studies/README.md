# Studies and evidence

These reports describe decisions at the time of each experiment. For a new run, use the [working ladder](../ladder.md), [operator guide](../operations.md) and [Harbor setup](../../examples/harbor-terminus/README.md). The linked receipts preserve measured attempts, including failures. The [release notes](../../SNAPSHOT.md) explain which inputs and traces travel with the clone.

## Which setup should I try?

| Question | What the study compares |
| --- | --- |
| [What did a passing command establish?](worker-evidence.md) | Eight advisory reviews, a missing character and a way to inspect a Worker’s cited outputs. |
| [How do harnesses differ?](standard-worker-comparison.md) | Worker, Aider, OpenCode and mini-SWE-agent on one local model, with a smaller pi follow-up. |
| [Which Inkling recipe fills a queue?](inkling-overnight-workload.md) | Stock, Swift and variable-loop on the same 40 task and seed combinations. Compare total accepted work with credit toward per-task quotas. [Replay the score](../../examples/whole-workload/README.md). |
| [Does DaisyRose improve on base Qwen?](daisyrose-qualification.md) | A five-task queue that stops attempting each task at quota. The sample sizes differ by arm. |
| [What qualifies a new model?](december-model-intake.md) | Tool compatibility, fit, reasoning visibility and first assignments, including Qwen4. |
| [When would I delegate to Muse Glimmer?](glimmer-delegation.md) | Matched Swift and Glimmer fixes, tests and reviews, including one risk that disappeared at the CLI. |
| [How did three harnesses use Glimmer?](../../examples/harbor-terminus/glimmer-replay.md) | Coq, async cancellation and a Rust/C++ polyglot, including the cost of a discarded generation. |
| [Where did Glimmer shorten the ladder?](glimmer-ladder.md) | Nine matched tasks, two high-effort probes and a shorter-budget check on fresh seeds. |
| [Does lower effort still pay after review?](glimmer-effort.md) | Three matched Worker assignments, independent review and the faults each suite caught. |
| [Can Agnes 3.1 Flash do local Worker jobs?](agnes-flash.md) | CUDA placement, tool fidelity, and a passing workspace without a handoff. |
| [What does lower effort cost?](january-worker-screen.md) | Glimmer effort and draft length, the defects that new tests caught, and an Agent Venus comparison with Qwen4. |
| [What changed with a newer llama.cpp build?](backend-placement.md) | A placement regression on Glimmer, faster stock Inkling vision and a [CPU replay of the comparison](../../examples/backend-replay/README.md). |
| [When would I try Mistral 5 Nano?](nano-qualification.md) | CPU expert placement, startup costs and a test gap exposed by paired Worker submissions. |
| [What changed with faster local models?](../../examples/harbor-terminus/winter-intake.md) | Nano’s expert cache, Glimmer 1.5 with a draft model, and three new Terminal-Bench cases with independent checks. |
| [Does faster decoding transfer?](draft-recipe-transfer.md) | Compare the [inference measurements](draft-decoding-267.md) with finished work on the ladder and terminal tasks. |
| [Where does short-job time go?](dispatch-timing.md) | Server startup, verification and cleanup across recent jobs, plus four fresh-server loading probes. |

## Where can a score mislead me?

- [Can a local Maintainer catch an extra file write?](receiving-side-effects.md) compares selected command output, source and a disposable probe.
- [Which job actually ran the tests?](evidence-references.md) compares local reviews with and without receiver-checked evidence links.
- [What can a reviewer decide without a shell?](static-review.md) compares restricted reviews with sandbox observations and measures cache reuse.
- [When does a local Maintainer ask for help?](maintainer-requests.md) follows missing source, misleading shell statuses and five returns to a local reviewer.
- [Let the local Maintainer choose a question](claim-selection.md) follows a lost finding through a handoff and tests when to ask for help.
- [Glimmer as a local Maintainer](glimmer-maintainer.md) compares general review with a focused challenge and follows the resulting test repairs.
- [When to ask a local Maintainer for help](receiver-effort.md) brings the assignment studies together and compares direct delivery with review on two fresh changes.
- [Event ownership](event-importer-v13.md) and [its verifier](../../examples/checking-event-verifier/README.md) show how cleanup failures can escape a passing suite.
- [Release selection](../../examples/checking-release-verifier/README.md) and [Git backport](../../examples/checking-backport-verifier/README.md) replay stronger checks against earlier submissions.
- [Handoff decisions](worker-handoff-decisions.md) compare what a reviewer would do near the deadline with what Worker did. [Replay reviewer objections](../../examples/replaying-review-objections/README.md) or [inspect a landed change](../../examples/reviewing-worker-output/README.md).
- [Local Maintainer decisions](maintainer-decisions.md) compare nine recommendations with independent checks on original Worker submissions.
- [Independent first reads](maintainer-first-read.md) test whether a local adviser can resist a misleading handoff and choose a revealing check.
- [Interpreting supplied evidence](maintainer-evidence.md) compares seeing a test's leftover state with seeing a later import fail, then checks the proposed repairs.
- [Sequential assignments](sequential-assignments.md) compare a commissioned repair and a planned split with giving the same work to one Worker.
- [A prospective local Maintainer](prospective-maintainer.md) plans and reviews a real trace reader change, then revisits its advice after one failing example.
- [Acceptance checks before implementation](check-first.md) compare tests written by a local Maintainer with Worker coverage on two changes. Both suites missed a compatibility regression.
- [Comparing two decoders](compare-first.md) follows a local comparison that caught a real regression through diagnosis, repair and a second failure at the edge of the checker's own capabilities.
- [Six examples for Observatory](compare-first.md#six-examples-for-observatory) tests whether a local Maintainer can turn a short change request into reviewable expectations.
- [Pairing examples](compare-first.md#pairing-examples) asks what a nearby case that must remain quiet adds to a diagnostic test. Two local implementations passed all ten examples and made different mistakes.
- [Recovering a looping reviewer](swift-recovery.md) follows the same Swift reviewer from interrupted reasoning to repeated tool calls and eventual submission.
- [What did the tests rule out?](repeat-total.md) compares a local planner’s examples, Worker tests and independent checks against eight mistakes in a new trace counter.
- [Choosing Worker files](scope-selection.md) compares a local scope proposal with the files and checks the receiver admitted.
- [Challenging a claim](review-challenge.md) follows a reviewer that spotted a defect, predicted the wrong result, then corrected its own example.
- [Review by comparison](contrast-review.md) asks whether a reviewer who sees both implementations can find and explain the mistakes that the examples missed.
- [Terminal-Bench studies](../../examples/harbor-terminus/README.md#experiments-by-question) separate the upstream verifier, transfer conditions and independent checks. [Worker controls](../../examples/worker-default-comparison/README.md) explore changes to the harness.

For earlier Flint and Tinfield screens, dispatch and serial retry studies, and superseded procedures, use [the earlier docs tree](https://github.com/othercriteria/harness-lab/tree/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/docs) or `git log --all -- docs/`. Historical recipes and timings describe their original conditions.
