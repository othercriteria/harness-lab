# Composing maintenance assignments on one GPU

**[What we would use again](studies/glimmer-maintainer.md).** Start with one Worker. If the receiving decision depends on a claim, ask a local Maintainer for a specific example that could disprove it. In the Glimmer study a general review approved a weak test. A focused review found a gap even in the receiver’s revision and proposed a repair. The [earlier Swift study](studies/receiver-effort.md) explains why we count the cost of the extra jobs.

When the receiver has no specific question, [let the local Maintainer select one](studies/claim-selection.md). Keep its observation and the revision it applies to alongside the question. Ask for the smallest missing fact if the answer depends on information outside the assignment. Measure unnecessary escalations and unsupported decisions separately. [Five returns to a local Maintainer](studies/maintainer-requests.md) suggest asking for the factual finding separately from the proposed action. A reviewer may correctly withhold credit while the outcome remains unknown.

For questions about a sealed record, try [static review](delegate-preparation.md#limit-a-review-to-supplied-evidence). The [replay study](studies/static-review.md) covers a denied check, the cost of switching roles and mistakes that a valid report can still contain. [Give evidence a source](studies/evidence-references.md) and distinguish that source from the reviewer asking for it.

**Design proposal for [#216](https://github.com/othercriteria/harness-lab/issues/216), [#217](https://github.com/othercriteria/harness-lab/issues/217) and [#284](https://github.com/othercriteria/harness-lab/issues/284).** For today's operating procedure see [Receive a patch](receiving-repository.md). You can already [ask a local model for advice](../examples/maintainer-decisions/README.md). The [first nine decisions](studies/maintainer-decisions.md) and [two-stage follow-up](studies/maintainer-first-read.md) illustrate where it needs help. The [live example](../examples/maintainer-decisions/README.md#yield-for-one-live-verifier-check) implements one yield to Verifier and a fresh return. Deeper nesting remains a proposal.

A receiving Maintainer wants a change it can defend. Can local models deliver more of that change if they can commission smaller pieces of work and decide what to do with the results? A useful test is an assignment a single Worker struggles with, under the same total resources and the same independent review.

## A decision worth delegating

Suppose a Worker times out after editing a Makefile. An independent check shows that the patch propagates generation failures, skips validation after a failed generation and preserves host selection. Should we spend the next GPU minute repeating the implementation?

For a receiver who needs the wrapper fixed, inspecting the surviving patch may settle the matter. For a study of clean completions, a new attempt answers a different question. [Both happened on the same assignment](https://github.com/othercriteria/harness-lab/issues/215). The parent must say what counts as delivery. Record the timeout even when the change lands.

A second case runs the other way. A completed patch passes the supplied tests. A reviewer suspects a test has replaced a dependency for the rest of the Python process. A valuable next result is a small import-order check on that exact tree. If it fails, preserve the production fix, commission a test-only repair and rerun integration. If it passes, inspect which import order the check exercised before dismissing the concern.

## The unit of work

An **assignment** describes an outcome. An **attempt** is one expenditure toward it. A **candidate** is a particular proposed result. A single attempt can leave a usable candidate without a handoff. Several attempts may contribute to a single delivered revision.

| The caller supplies | The callee returns |
| --- | --- |
| Objective, intended recipient and acceptance conditions | A result, a supported blocker, or an unresolved question |
| Pinned inputs, permitted changes and visible evidence | Exact candidate identities, changes and evidence references |
| Permitted operations, disclosure limits and a resource allowance | What ran, costs, failures, remaining uncertainty and suggested next action |

An assignment can ask for an investigation, a test, a change or a judgment. The caller should be able to replace a single Worker with a Maintainer managing several steps without changing the original acceptance conditions. An extra layer earns its cost only if it improves delivery or reduces what the receiver has to reconstruct.

| Role | Responsibility on this assignment |
| --- | --- |
| Maintainer | Interpret the objective, choose the next question, assess evidence and recommend a disposition. Only the authorized receiver decides what lands. |
| Delegate | Admit permitted operations, stage inputs, run jobs, account for resources and return sealed results. A replaceable policy can choose among authorized Workers or checks. |
| Worker | Produce a bounded artifact or finding in a disposable workspace. |
| Verifier | Run specified checks on specified bytes in isolation. Report observations and limits. |

Roles attach to a particular call. A local model can maintain one assignment and implement another. A deterministic policy may commission a repair after a public test failure. The same outer code enforces permissions, budgets and cleanup whether a rule, model or person proposed the action.

## Yield and return

A model sees its immediate caller's objective and a menu of allowed operations. It can **return** a result to that caller or **yield** a request to its own outer harness. For example, a repository Maintainer can authorize a local Maintainer to resolve a test failure. That local Maintainer can in turn ask a Delegate to commission a test repair. The local Maintainer is a child on the first call and the decision maker on the second. Each harness owns its own admission decision. A parent can offer a narrower menu than it was given.

A parent has one active child at a time in the first design. Logical nesting can be deep while GPU execution remains serial. This example shows a parent commissioning a child Maintainer to resolve an integration concern.

```mermaid
sequenceDiagram
    participant P as Receiving Maintainer
    participant D as Delegate
    participant M as Local Maintainer
    participant V as Verifier
    participant W as Worker
    P->>D: Assess candidate A within this scope
    D->>M: Issue, A and available evidence
    M-->>D: Yield for import-order check on A
    D->>V: Run approved check
    V-->>D: Failure on A
    D->>M: Resume with result and remaining allowance
    M-->>D: Yield for test-only repair starting from A
    D->>W: Narrow brief and selected files
    W-->>D: Patch and handoff
    D->>V: Check integrated candidate B
    V-->>D: Results bound to B
    D->>M: Resume with B, results and remaining allowance
    M-->>D: Recommend B with qualifications
    D-->>P: Return candidate, evidence and costs
```

At a yield, save the question, current candidate, pending operation, relevant evidence references and what the result would change. End the inference turn and release its execution slot. The outer controller checks and records the request before dispatch. It resumes the parent after the child is closed, including when the child fails. A parent must never wait on a GPU lease it still holds.

The stack lives in durable records. A saved model context is an optional optimization. A fresh invocation can read the original objective, prior decision, child result and current limits. Retain the full trace separately. Prior observations describe an earlier state. Never imply that discarded text is still visible or that a child preserved the workspace unchanged.

For a first implementation, keep a journal with one entry for each decision, authorization, dispatch and return. A decision names the visible evidence and the candidate under consideration. Authorization binds the exact arguments, cost reservation and permitted disclosures. Dispatch links the child job. Return releases the reservation, charges actual costs and names any new evidence. Denial is also a result the caller can act on. If the candidate changes before authorization, reconsider the request. A recommendation such as “take A after testing” leaves a pending check, never a standing permission to take whichever revision passes.

A crash between dispatch and recording a return must not repeat the operation. Derive an idempotency key from the assignment and the particular authorized action. Reconcile the existing job and cleanup before retrying. Restoring the stack cannot extend its deadline. Today's [job lifecycle](delegation-artifacts.md) provides single-job primitives. Keeping weights resident across jobs is a separate optimization that must preserve isolation.

## Responsibility forms a tree. Evidence can be shared.

Each child has one caller that commissioned and pays for it. Several children can read the same observation or propose changes against the same base. Keep the following relations distinct.

- **Purpose.** Who requested this work, what would it settle, and what information was visible then? Identical public contracts establish similarity. They cannot distinguish a retry from an independent replication.
- **Derivation.** Did an attempt start from the original base, a sealed candidate or an integrated tree? Identify the exact input and output bytes and which edits survived. A later attempt does not acquire credit for every earlier contribution.
- **Support.** Which check, environment, revision and observations support this claim? Preserve contradictions, truncation and negative results. A model's interpretation is separately attributable.

For a planned split, two Workers may write disjoint files yet invalidate each other's assumptions. Compare each child's read dependencies with the integrated change. Rerun required checks on the final revision. If the receiving base moves, revalidate the proposal against the new base before application. Count delivery once, even if several jobs and several successful checks contributed.

### Choosing a Worker’s scope

[Compare a local proposal with the admitted assignment](studies/scope-selection.md). The planner found both edit paths and the necessary imports. The receiver still had to decide which checks the reduced workspace could run.

### Replay an assignment offline

[Follow four assignments from the public clone](../examples/maintainer-decisions/README.md#follow-an-assignment-across-jobs). A small JSON record selects jobs from a pinned receipt. In one repair the receiver accepted the patch and rejected the local advice to take it. In another the receiver rejected the patch and accepted the advice to repair it again. The split example shows why the receiver needs separate evidence for the submitted files, the integrated tests and the version eventually applied.

The reader checks recorded links and costs. The receiver still supplies the grouping and identifies whose reviews decide the outcome. The examples use fixed per-action slots. They cannot show how a live scheduler would reallocate unused time.

## What cannot be delegated away

- **Authority narrows.** The controller intersects the requested read, write, check, dispatch and disclosure permissions with the caller's authority and host policy. An unavailable resource yields a denial or escalation. A child cannot appoint itself the receiver, authorize a merge, add a mount or grant access to the job store.
- **Information has an audience.** Give each child selected inputs. A blind reviewer may need the contract and candidate without the implementer's rationale. A Worker may see a public failure but no private grading details. A parent can only pass on evidence cleared for that recipient. Keep model text, patch contents and tool output inert outside isolation.
- **Checks have owners.** A local model can propose a discriminating check. Approved checks run by identity. A generated test is an untrusted artifact requiring review and isolation, even when a Maintainer wrote it. Test it against the base and a known good or deliberately broken case where possible. The final acceptance standard stays with the receiver.
- **Costs accumulate.** All descendants share an absolute deadline and finite call, GPU and job allowances. Reserve time for integration, verification and return. Debit failed work, model changes and resumption. Charge shared work once and return unused reservations. Bound depth and total descendants separately. A child that cannot finish within the remaining allowance returns partial evidence or escalates.

If a recommendation is malformed, stale, unsupported or outside scope, the safe outcome is an unresolved decision. Never infer acceptance from a successful JSON check, a clean exit, an absent objection or a timeout.

## How to learn whether it helps

1. **Replay receiving decisions** ([#216](https://github.com/othercriteria/harness-lab/issues/216)). Hide the historical reviews. Ask a local model whether to take the submitted bytes, request a check, commission a repair, restart or escalate. Compare the reasons and evidence as well as the action. A historical rejection may reflect a different objective. Review disagreements explicitly.
2. **Act on one decision** ([#217](https://github.com/othercriteria/harness-lab/issues/217)). The [repair and split rehearsals](studies/sequential-assignments.md) used existing commands and a single-Worker baseline. Preserve the authorized operation, actual inputs, remaining budget and final integration check. Before giving a child Maintainer more authority, check whether it can distinguish its Worker's claims from independent observations.
3. **Compare policies across a queue** ([#284](https://github.com/othercriteria/harness-lab/issues/284)). Compare fixed retries, a policy learning pooled performance and one using the full visible history. Freeze quotas, task mix, acceptance criteria, clocks and allowed information. Retain incomplete workloads and deficits by task. A replay cannot establish the result of an action never taken. Run those branches prospectively and include unseen assignments before claiming first-time routing skill.

Track incorrect recommendations, missed recoveries, unnecessary checks, accepted changes and work the receiver had to redo. Separate [human attention, hosted assistance, GPU occupancy and elapsed time](maintenance-effort.md). Report model loading, time spent deciding and time spent doing the requested work. Compare under the same total budget, including failed children. Keep fully local delivery distinct from delivery after a hosted rescue.

A useful early success is a correct, independently reviewable recommendation on a real change after a local Maintainer commissions work and reacts to evidence. A more ambitious test is whether the organization succeeds on assignments that direct attempts repeatedly miss. A simpler workflow winning either comparison is informative.

## Related ideas

[Temporally extended actions](https://www.ece.uvic.ca/~bctill/papers/learning/Sutton_etal_1999.pdf) suggest a common interface for a single step and a policy that takes many steps. [Skyframe](https://bazel.build/reference/skyframe) shows how an evaluation can discover dependencies as it goes. An agent's answers can vary even on identical inputs, so record the actual attempt. [Orchestration and evaluation loops](https://www.anthropic.com/research/building-effective-agents) offer two patterns to try behind that interface.
