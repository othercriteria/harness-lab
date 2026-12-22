# Local Harness Lab

What would you let a local coding agent change in your repository? Harness Lab gives it a copy of selected files, runs independent checks on the result, and brings the patch and evidence back for review. You can also compare models and coding agents on the same task before trusting one with real work.

In one [Footsteps repair](examples/receiving-footsteps-243/README.md), the game counted an automatic opening as a player choice. The local agent wrote the one-line fix. The reviewing agent replaced its regression test. The receiving project checked another edge case before [merging the change](https://github.com/othercriteria/footsteps/pull/245).

## See why a passing patch was rejected

From a clone on Linux with Python 3.13, run this offline. You need no model, GPU or installed Python packages.

```sh
python3 -S examples/replaying-worker-trace/replay.py
```

Look for `Maintainer decision: rejected`. The submitted file passed its prepared check. A second probe showed that duplicate fields could override the recorded summary and a malformed exit status could crash the reader. The replay reads saved evidence. To inspect the commands, diff and review together, run `python3 -S scripts/observe.py --example` and open the printed loopback address. [Walk through the decision](examples/replaying-worker-trace/README.md) · [Replay with restricted access](examples/replaying-worker-trace/restricted.md)

## Try a change of your own

Start in the repository where you would accept the change. Give your coding agent an issue and this brief.

> Use the GitHub repository `othercriteria/harness-lab` and follow `docs/receiving-repository.md` in that checkout. Read our repository instructions. Rehearse preparation on CPU, then pin our base commit, choose the files a local Worker needs and specify which it may edit. Prepare a check that exposes the defect on the base. With an authorized GPU host and a suitable recipe, dispatch the job. Review the staged patch, run the check in isolation and tell me which revision you tested, what you found and whether you would take it. Leave application and publication for a separate decision.

| I want to… | Start here |
| --- | --- |
| Prepare a package without a GPU | [Bundle a real Makefile fix](docs/receiving-repository.md#try-the-path-on-cpu) or [use a small receiver checkout](docs/receiver-checkout.md). |
| Run a local model | [Set up the operator host](docs/operations.md), then [choose a recipe on a short task](docs/ladder.md). |
| Compare models or harnesses | [Run selected Terminal-Bench 2.1 tasks](examples/harbor-terminus/README.md) or [measure a queue of accepted results](examples/whole-workload/README.md). |
| Inspect or change the Lab | [Browse the guides](docs/README.md), [run developer checks](docs/development.md) or [find an issue](https://github.com/othercriteria/harness-lab/issues). |

Live native runs have been exercised on x86-64 Linux with Nix, a user systemd manager, Bubblewrap and one NVIDIA GPU. Model weights and live experiment stores are separate. The [host profile](docs/operations.md#select-a-host-profile) determines which services the Lab manages. Harbor uses Docker and its own task environments.

**Before using private code**, review [what the commands access](docs/command-access.md) and [who can read a job](docs/review-disclosure.md). The outer agent and operator can see selected source. Traces can retain it, and a live Observatory can serve it to other processes on the host.

## Who decides what lands?

The **Maintainer** can be you or your usual coding agent. **Delegate** packages the assignment and manages the job. **Worker** runs a local coding loop built on mini-SWE-agent. **Verifier** executes the supplied checks in a separate sandbox. The Maintainer decides whether the checks cover the contract and the handoff accurately describes the work.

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

[Execution boundaries](docs/isolation.md) · [Review a handoff](docs/handoff-receipts.md) · [Credit a contribution](docs/model-credit.md)

## Where does the code run?

The Lab keeps the model connection and the run record outside the workspace
where the agent runs commands. The native path uses Bubblewrap for repository
jobs and ladder tasks. The Harbor comparisons use offline Docker containers.
In both paths, a separate environment checks the submitted files.

```mermaid
---
config:
  flowchart:
    rankSpacing: 28
    nodeSpacing: 28
    padding: 9
---
flowchart TB
    accTitle: Where the model, commands and checks run
    accDescr: A controller talks to a local model server and routes tools to an isolated workspace. The Lab transfers selected files to a separate checker. Observatory reads the recorded trace and verdict.
    loop["Controller<br/>Coding harness and Lab adapter"]
    loop -.->|trace| records[("Run records")]
    loop <-->|tool calls| task["Disposable workspace<br/>Agent commands"]
    loop <-->|inference| model["Local model server"]
    task -->|selected files| checks["Separate evaluator<br/>Private checks"]
    checks -.->|verdict| records
    records --> ui["Observatory"]
```

**What does a harness name mean here?** Worker is our coding harness.
For [Harbor comparisons](examples/harbor-terminus/README.md#which-harness-ran),
we also run [mini-SWE-agent with remote Bash](examples/harbor-terminus/mini.md),
[DSPy RLM and two OpenCode versions in isolated clients](examples/harbor-terminus/clients.md),
upstream pi with a Lab extension and Harbor’s Terminus-2 with
either its usual terminal loop or an explicit Lab variant. Tool access,
context settings and recovery can change the outcome. Compare the recorded
configurations before attributing a difference to the model.

## What have we learned?

- **Check the contract beyond the score.** In an issue-export comparison, 32 of 32 artifacts passed the frozen checks. Only one handled a valid issue number with 4,500 leading zeroes. [Compare Worker, Aider, OpenCode and mini-SWE-agent](docs/studies/standard-worker-comparison.md)
- **Choose the measure before the model.** Over 40 attempts each, Swift-Inkling produced 21 accepted results to stock Inkling’s 19. Counting at most four successes per task gave stock the lead, 13 to 12. [See the workload comparison](docs/studies/inkling-overnight-workload.md)
- **Test in the receiving project.** In nixos-config, a VM started the production service and checked its log entry. Restoring the old module made the assertion fail. [Build and VM evidence](https://github.com/othercriteria/harness-lab/issues/199)

These are observations on specific revisions and tasks. See the [study index](docs/studies/README.md) for methods and limitations and the [release notes](SNAPSHOT.md) for what travels with a clone.

## License

The Lab’s original code and documentation are available under the [MIT License](LICENSE). [Third-party attributions and license notices](docs/third-party-attribution.md)
