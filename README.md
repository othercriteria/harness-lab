# Local Harness Lab

Local Harness Lab lets your usual coding agent delegate a small repository change to a model running on your workstation. Your agent acts as **Maintainer**. It chooses the files the local **Worker** can see and edit, supplies a check, and reviews the result against your project’s standards. The Lab records the diff, tool calls, check output and handoff so the receiver can inspect what happened.

For example, a Footsteps game audit counted an automatic opening as a player choice. Worker supplied the one-line production fix. The Maintainer rewrote the regression test, checked the fix against three game states, and sent it back. Footsteps tested an additional vote-timeout case before merging. You can inspect the original and reviewed patches alongside the failing and passing outputs. [Worked handoff](examples/receiving-footsteps-243/README.md) · [Receiving PR](https://github.com/othercriteria/footsteps/pull/245)

## Try the Lab

**Give this to your coding agent**, starting in the repository where you would take a patch. Supply its issue or describe a small change you want.

> Use the GitHub repository `othercriteria/harness-lab` to try this change with a local Worker. Read our repository instructions and `docs/receiving-repository.md` in the Lab checkout. From a Lab checkout, rehearse package preparation on CPU. Identify the files Worker needs, what it may change, and a check we can run on both the base and its proposal. If model choice is still open, use a short ladder task or a relevant Harbor evaluation to compare candidates on our hardware. Once we have an authorized GPU host and a suitable recipe, dispatch the assignment and review the returned patch. Tell me which revision you checked, what passed or failed, and whether you would take the change.

The [receiving guide](docs/receiving-repository.md) walks through that process with a real Makefile defect. A receiving repository can operate its own Lab checkout. The GPU operator and the receiving Maintainer can be the same agent.

| Where you are starting | First step | What you get |
| --- | --- | --- |
| Curious about the review workflow | Replay the command below from a clone on Linux with Python 3.13. | A real rejection you can inspect offline, including the check that passed and the defect the Maintainer found. [Open the same trace in Observatory](examples/replaying-worker-trace/README.md#open-the-job-in-observatory) |
| Have an issue and a working model recipe | Rehearse the bundled assignment on CPU, then prepare your own against a pinned commit. | A bounded package, a separate acceptance check, and a path through dispatch to a receiving PR. [Start on CPU](docs/receiving-repository.md#try-the-path-on-cpu) |
| Have a workstation and need to choose a model | Configure the operator directories and host profile, then try a short task representative of your work. | Local evidence about time, correctness and handoff quality for the model and harness together. [Workstation setup](docs/operations.md#select-a-host-profile) · [Choosing a recipe](docs/ladder.md#choosing-a-recipe-for-your-workstation) |

```sh
python3 -S examples/replaying-worker-trace/replay.py
```

To try the replay with access limits you impose yourself, use the [restricted CPU walkthrough](examples/replaying-worker-trace/restricted.md). For preparation and replay alone, the [receiver checkout](docs/receiver-checkout.md) omits the GPU runner, workstation configs and most of the experiment ledger. The live checkout path has been exercised on x86-64 Linux with Nix and a single NVIDIA GPU. On a second workstation with a 12 GiB RTX 3080 Ti, the Lab dispatched Gemma and verified cleanup. Both delegated jobs exhausted context before submitting. [Cross-host rehearsal](https://github.com/othercriteria/harness-lab/issues/219#issuecomment-7498783442)

Before granting an agent workstation access, inspect what each first-run command reads, writes and contacts. For private assignments, the review guide follows selected source into model requests, Observatory and a receiving packet. [Command access](docs/command-access.md) · [Who can read a Worker assignment?](docs/review-disclosure.md)

## How work reaches the repository

- **Maintainer** chooses the input files and allowed edits, then reviews the patch, handoff and check results to decide whether the change should land.
- **Delegate** freezes the selected files, dispatches the job and collects the proposal. On approval, it checks that the original inputs still match before writing to the checkout.
- **Worker** edits an isolated copy using a coding loop built on mini-SWE-agent and returns its changes with a handoff.
- **Verifier** checks the submission in a separate sandbox and reports the results.

[Delegation mechanics](docs/delegation-artifacts.md) · [Isolation and limits](docs/isolation.md)

```mermaid
---
config:
  sequence:
    mirrorActors: false
    diagramMarginY: 90
    actorMargin: 14
    width: 78
    height: 36
---
sequenceDiagram
    accTitle: Who prepares, edits, checks and applies a Worker submission
    participant M as Maintainer
    participant D as Delegate
    participant W as Worker
    participant V as Verifier
    M->>D: Brief, files<br/>and edit scope
    D->>W: Frozen snapshot
    Note over W: Edit an<br/>isolated copy
    W-->>D: Edits and handoff
    D->>V: Submitted files
    Note over V: Run checks in a<br/>separate sandbox
    V-->>D: Check results
    D-->>M: Patch, handoff<br/>and results
    Note over M: Review. Stop<br/>if rejected.
    M->>D: Authorize<br/>application
    Note over D: Write only if<br/>inputs still match.
```

For new model-assisted changes, `git log --grep='^Model-Author:'` shows which model wrote which part of a landing and where to find its evidence. [Model credit guide](docs/model-credit.md)

## A change the Worker made

Worker wrote the function that offers final submission when a model reaches a context checkpoint, plus 14 tests. The Maintainer integrated it. Both Workers offered that choice in follow-up trials submitted directly. One handoff still failed review. [Inspect the accepted patch and the rejected handoff](examples/reviewing-worker-output/README.md) · [Experiment results](results/checkpoint-finalization-conclusions-001.json)

## Explore the lab

- **See what another project accepted.** In nixos-config, three files from a Worker submission reached the receiving commit. Its VM test started the production service in a guest and checked the resulting log entry. Restoring the old module made that assertion fail. [Build and VM evidence](https://github.com/othercriteria/harness-lab/issues/199)
- **Compare coding harnesses.** Worker, Aider, OpenCode and mini-SWE-agent took assignments on the same local model. On an issue exporter, all 32 artifacts passed the frozen checks and one handled a valid input the checks missed. [Comparison and results](docs/standard-worker-comparison.md)
- **Try an external evaluation.** The Harbor examples run selected Terminal-Bench 2.1 tasks with Worker, Terminus-2 or pi. Compare model and harness combinations on the same task image, then inspect the upstream verifier and the execution trace. [Task setup and results](examples/harbor-terminus/README.md) · [What the calendar verifier checks](examples/harbor-terminus/scheduling.md#what-the-scheduling-verifier-sees)
- **Develop the Lab.** Run `poe check` in the configured dev shell. The release notes describe the public history and which evidence travels with the clone. [Developer checks](docs/operations.md#portable-developer-checks) · [Release scope](SNAPSHOT.md) · [Issue tracker](https://github.com/othercriteria/harness-lab/issues)

## License

The Lab’s original code and documentation are available under the [MIT License](LICENSE). Third-party material carries its own license terms. [Third-party attributions and license notices](docs/third-party-attribution.md)
