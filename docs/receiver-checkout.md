# A checkout for the receiving Maintainer

A receiving Maintainer can inspect a frozen Worker decision and prepare an assignment on a machine with Git and Python 3.13. This checkout contains those two CPU paths. It leaves the job store, inference launcher, workstation service controls and ladder graders to the operator. A DGX Spark owner can use it to prepare work before choosing a compatible backend and model.

## Start from a fresh clone

```sh
git clone --filter=blob:none --no-checkout https://github.com/othercriteria/harness-lab.git harness-lab-receiver
cd harness-lab-receiver
revision=$(git rev-parse HEAD)
git show "$revision:docs/receiver-checkout.paths" > .git/receiver-checkout.paths &&
  git sparse-checkout set --no-cone --stdin < .git/receiver-checkout.paths &&
  git checkout --detach "$revision"
python3 -BS examples/replaying-worker-trace/replay.py
```

The replay should end with `Maintainer decision: rejected`. The prepared check had passed, and a separate probe found a behavioral failure on the same submitted bytes. To repeat the checkout later, use the recorded full Lab revision. A partial clone needs network access while fetching the selected files. Once they are present, replay and preparation can run offline against locally available receiving Git objects.

## Prepare your own assignment

Use the [manifest guide](receiving-repository.md#prepare-the-first-assignment) to choose the public files, allowed edits, exact brief, recipe, private checks and admission. The [sample manifest](../examples/checking-unbound-wrapper/assignment.json) records a historical nixos-config job with an external GNU Make check. Set your own full receiving revision and provide the checks appropriate to your assignment. Run the preparation command from this Lab checkout.

```sh
python3 -BS scripts/delegate_job.py prepare /path/to/manifest.json \
  --source-project /path/to/receiving-checkout --output /path/to/new-assignment
```

Inspect `task.md`, `source/public/` and `spec.json`. Keep the printed snapshot and contract digests with the original manifest and Lab revision. At this stage the recipe ID is a selection. The operator resolves its pinned configuration and freezes private checker bytes at registration. To operate from the same clone, run `git sparse-checkout disable` while all needed Git objects are available, then follow the [workstation setup](receiving-repository.md#dispatch-on-a-configured-workstation).

## What the split covers

| File in the full repository | Consumer | Receiver selection |
| --- | --- | --- |
| `examples/replaying-worker-trace/packet/` and `results/worker-trial-label-effort-001.json` | The CPU replay compares the published review and artifact against this record. | The four packet files and one ledger entry. |
| `configs/delegate-recipes-v1.json` and `configs/recipe-inputs/` | The operator resolves the chosen model recipe and checks its server, protocol and freeze hashes. | Available at the same Lab revision in the full checkout. |
| `tasks/release-channel/` | The authored 60-second ladder task has its own starter and evaluator. | Omitted from the receiver checkout. |
| `results/resource-allocation-calculations-001.json` | Full CI compares this output with a fresh calculation. | Omitted from the receiver checkout. |

For preparation, inspect the listed delegation and verification modules, the package initializers and the two launcher files in [the selection](receiver-checkout.paths). The preparer reads explicit public inputs, the manifest, and private checker metadata or blind admission evidence. It calls the local Git executable to check the pinned tree and writes a new assignment directory. The replay reads the selected packet and receiving record. Both still run with the caller's ordinary OS permissions. A sparse worktree controls which tracked files are present. For OS-enforced restrictions on the standalone replay, see the [restricted replay in the full repository](https://github.com/othercriteria/harness-lab/blob/main/examples/replaying-worker-trace/restricted.md).

Keeping the subset in one repository preserves commit identities, existing evidence links and offline replay at a single revision. A machine-profile directory could improve browsing in the full tree, but moving pinned files needs a consumer audit. A separate evidence repository or release archive could also reduce the full clone's history or size, at the cost of a second version pin and an offline distribution policy. This slice leaves historical data in place. Live dedicated-GPU operation and its host authority remain a [separate review](https://github.com/othercriteria/harness-lab/issues/229).
