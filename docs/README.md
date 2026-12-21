# Harness Lab guides

[Start with an offline replay](../README.md#see-why-a-passing-patch-was-rejected) or pick the decision you need to make. The [study index](studies/README.md) collects past experiments separately.

## Receive a patch

1. **Define the job.** [Prepare a first assignment](receiving-repository.md) from a pinned commit. A [receiver-only checkout](receiver-checkout.md) suffices for inspection and preparation.
2. **Set the contract.** [Choose files, checks and admission evidence](delegate-preparation.md). For recurring work, [record preparation and review effort](maintenance-effort.md) starting at intake.
3. **Inspect the result.** [Wait for a job and interpret its result](delegation-artifacts.md). Compare [checkpoint reports](progress-reports.md) and [the final handoff](handoff-receipts.md) with what actually ran.
4. **Decide and record.** [Review and apply](receiving-repository.md#decide-what-to-take), [credit the work](model-credit.md) and [track what the recipient used](delegation-artifacts.md#follow-a-delivery-into-the-receiving-repository).

## Compare coding harnesses

Start with the [architecture diagram](../README.md#where-does-the-code-run)
and [identify the runner and adapter](../examples/harbor-terminus/README.md#which-harness-ran).
For examples of how tool access and verification affect the result, see the
[repository comparisons](studies/standard-worker-comparison.md).

## Operate a workstation

- Before granting access, review [first-run commands](command-access.md), [execution boundaries](isolation.md), [dedicated GPU permissions](dedicated-worker-authority.md) and [trace disclosure](review-disclosure.md).
- [Configure storage and the host profile](operations.md). [Follow work in Observatory](operations.md#watch-the-outer-harness) or [stop a Harbor Worker and grade its workspace](../examples/harbor-terminus/README.md#stop-one-worker-and-let-harbor-grade-it).
- Try a [native ladder task](ladder.md) for a small controlled job. Use [Harbor](../examples/harbor-terminus/README.md) for terminal tasks with upstream verifiers. Use [whole workloads](../examples/whole-workload/README.md) when retries, missed quotas and occupancy matter.

## Develop the Lab

[Design for composing maintenance assignments](assignments.md) describes how a local Maintainer could commission work, yield the GPU and resume from evidence. [When to add a second job](studies/receiver-effort.md) summarizes what worked in practice.

[Development and PR workflow](development.md) · [Grader boundaries](ladder.md#where-grading-code-belongs) · [Third-party sources](third-party-attribution.md) · [Public history](../SNAPSHOT.md)

Keep commands and defaults in the operating guides. Put a comparison in a study with its revision, scope and evidence. Link to the selection in configuration when it changes. Track proposed work and conditions for revisiting it in [Issues](https://github.com/othercriteria/harness-lab/issues).
