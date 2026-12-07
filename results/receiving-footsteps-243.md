# Two handoffs for the same Footsteps proposal

The [live Footsteps PR](https://github.com/othercriteria/footsteps/pull/245) carries its own before/after observations, revision, repair and limitations. A reader can decide whether to take the change on GitHub. Its optional packet link points to exactly the bytes available at dispatch to the receiver. The alternate below moves the details into the packet. Both lead to the same receiving PR for corrections and use the same reviewed patch.

## Alternate PR body for the reader rehearsal

Closes Footsteps #243. Please review the offline audit fix at [00324c6](https://github.com/othercriteria/footsteps/commit/00324c6546668b6e130fbb17042d8f180bd69334). A blocked final turn now counts zero choices and a proposed and approved final step counts two. The [review packet](https://github.com/othercriteria/harness-lab/tree/796693c0441cbb89b0beacc4cccace2a54faa306/examples/receiving-footsteps-243) contains the exact patch, independent before/after check, Worker contribution and scope. Reply on [the Footsteps PR](https://github.com/othercriteria/footsteps/pull/245) with the revision examined.

## First delivery clocks

The registered job was dispatched at 15:36:25 UTC on December 7, 2026. It closed at 15:39:10. Rounded elapsed dispatch time was 165 seconds, including 140 seconds of Worker task time. Dispatch serves as a proxy for GPU occupancy. The Maintainer then reviewed the original, reworked the regression, verified the revised tree and prepared the two placements. The receiving PR opened at 15:41:37. The receiving decision was pending at opening. Human attention, packet preparation alone and eventual receiver latency were unmeasured.

Applying the packet from a disposable local clone of the pinned Footsteps base reproduced the reviewed Git tree. The isolated portable probe failed on the base and passed on the revised tree. These were sender checks. Unaided discovery, handling a superseding revision, and the recipient’s actual decision remain separate observations. [Prototype issue](https://github.com/othercriteria/harness-lab/issues/198)

## Receiving-side rehearsal

Two fresh hosted readers each started at a local copy of a Footsteps PR body. One got the actual inline handoff above, the other the short alternate. Each could follow its issue and packet links. Both saw the packet at the revision linked from the PR, including its original wording. We asked for the checked revision, decisive evidence, claim ownership and remaining scope. Both then had to respond to the same hypothetical objection on a new head: the regression passes on old code. Readers inspected records without running the code or posting comments.

| Starting handoff | Answers available on the PR alone | Observed reading path |
| --- | --- | --- |
| Inline evidence | Reviewed commit, short base, before/after counts, unchanged Crossing control, who verified and repaired what, untested throughput and where to object | PR → packet README → base output → reviewed output → receipt (5 items) |
| Short PR with pinned packet | Proposed commit, two desired counts, packet link and where to object | PR → packet README → base output → reviewed output → receipt → issue → patch (7 items) |

Both identified the requested behavior, base `b2a3e41`, proposed commit `00324c6`, reviewed tree `713ad223` and Footsteps as the decision owner. Both separated Inkling’s original regression from the Maintainer’s replacement. Both proposed replying on the receiving PR, asking which revisions, test and output produced the disputed pass. They would verify test discovery and run the same regression against old production code and the new head. The packet reader also pointed out that reading the PR and receipt supplied the commit and tree IDs without independently checking their mapping.

Both readers stumbled over “passed on both versions” in the pinned packet. The saved logs show two failures on base and three passes on the reviewed tree for the **independent probe**. The receipt names the submitted and revised trees as the two passing versions and separately reports failures when the **revised regression** was paired with old code. The raw probe outputs alone do not establish that last assertion. The current packet README now names the trees. [Original packet](https://github.com/othercriteria/harness-lab/tree/796693c0441cbb89b0beacc4cccace2a54faa306/examples/receiving-footsteps-243) · [Wording correction](https://github.com/othercriteria/harness-lab/pull/207)

The inline reader could answer the initial decision questions on the first page. Both readers followed the evidence links when challenged. The counts above include optional corroboration each chose to do. One hosted reader per placement, mirrored pages, a single patch and no attention timing give us a reason to put the decisive result inline, but no estimate of minutes saved or general reader preference.

### What the live decisions add

Footsteps merged #245 after its maintainer tested the reviewed revision, including a vote timeout beyond the sender’s cases. On #246 the handoff and detailed receipt stayed in Footsteps. Its maintainer reproduced the mutation bug on base, exercised both ballots through reveal and accepted a measured cost in view construction. Neither review identifies exactly which links the maintainer followed. We know both arrangements supported a real decision. [Review on #245](https://github.com/othercriteria/footsteps/pull/245) · [Review on #246](https://github.com/othercriteria/footsteps/pull/246)

### Where each part should live

| Placement | What it buys the receiver | Cost or limit |
| --- | --- | --- |
| Receiving PR and linked issue | The PR is where the pending decision, objections and revised head already meet. A short inline before/after result survives loss of the sender’s workstation. | PR text can be edited and a plain clone omits GitHub discussions. Name the checked commit and date or append later corrections against a new head. |
| Tracked files in the target repo | A regression test or enduring project decision travels with the code, inherits its access rules and can be pinned to a commit. | Landing per-job logs here adds history and review burden. Keep a file when future project maintainers will use it. |
| Companion packet | Exact patch, checker, outputs and identities can travel together. Pin its commit or digest and preserve the required base object for offline replay. | Packaging duplicates some PR content and creates a second access and retention dependency. A public packet cannot carry private receiver evidence. |
| Observatory or another service | Detailed traces and job diagnostics help an operator investigate a disputed claim. | An online service needs hosting and credentials. A workstation-local URL stops being useful when the host goes offline. Export the evidence needed to decide. |

For an ordinary delivery use a decision-ready receiving PR, keep durable regression tests with the target, and take replies on that PR. Add a packet when independent replay, offline access or several contributing runs justify it. For a private receiver, use its own restricted storage or transfer the packet and base directly. Agree on a return channel for objections and bind corrections to the revision examined. [Receiving instructions](../docs/receiving-repository.md#hand-off-on-the-receiving-pr)
