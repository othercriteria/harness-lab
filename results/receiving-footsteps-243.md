# Two handoffs for the same Footsteps proposal

The [live Footsteps PR](https://github.com/othercriteria/footsteps/pull/245) carries its own before/after observations, revision, repair and limitations. A reader can decide whether to take the change on GitHub. Its optional packet link points to exactly the bytes available at dispatch to the receiver. The alternate below moves the details into the packet. Both lead to the same receiving PR for corrections and use the same reviewed patch.

## Alternate PR body for the reader rehearsal

Closes Footsteps #243. Please review the offline audit fix at [00324c6](https://github.com/othercriteria/footsteps/commit/00324c6546668b6e130fbb17042d8f180bd69334). A blocked final turn now counts zero choices and a proposed and approved final step counts two. The [review packet](https://github.com/othercriteria/harness-lab/tree/796693c0441cbb89b0beacc4cccace2a54faa306/examples/receiving-footsteps-243) contains the exact patch, independent before/after check, Worker contribution and scope. Reply on [the Footsteps PR](https://github.com/othercriteria/footsteps/pull/245) with the revision examined.

## First delivery clocks

The registered job was dispatched at 15:36:25 UTC on December 7, 2026. It closed at 15:39:10. Rounded elapsed dispatch time was 165 seconds, including 140 seconds of Worker task time. Dispatch serves as a proxy for GPU occupancy. The Maintainer then reviewed the original, reworked the regression, verified the revised tree and prepared the two placements. The receiving PR opened at 15:41:37. The receiving decision was pending at opening. Human attention, packet preparation alone and eventual receiver latency were unmeasured.

Applying the packet from a disposable local clone of the pinned Footsteps base reproduced the reviewed Git tree. The isolated portable probe failed on the base and passed on the revised tree. These were sender checks. Unaided discovery, handling a superseding revision, and the recipient’s actual decision remain separate observations. [Prototype issue](https://github.com/othercriteria/harness-lab/issues/198)
