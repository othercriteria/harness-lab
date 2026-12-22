# Local Harness Lab

What would you let a local coding agent change in your repository? Harness Lab gives the agent an isolated copy of selected files and brings back a patch, a record of its work and the results of your checks. You decide what to apply.

You can also compare models and coding harnesses on one GPU. The Lab records time, clean completion and check results separately. A reviewer can then record what still needs work.

In one [Footsteps repair](examples/receiving-footsteps-243/README.md), the game counted an automatic opening as a player choice. The local agent wrote the one-line fix. The reviewing agent replaced its regression test. The receiving project checked another edge case before [merging the change](https://github.com/othercriteria/footsteps/pull/245).

[Try it offline](#see-why-a-passing-patch-was-rejected) · [Delegate a change](#try-a-change-of-your-own) · [Use a Nix flake](examples/consuming-flake/README.md) · [Findings](#what-have-we-learned) · [Architecture](#where-does-the-code-run)

## See why a passing patch was rejected

From a clone on Linux with Python 3.13, run this offline. You need no model, GPU or installed Python packages.

```sh
python3 -S examples/replaying-worker-trace/replay.py
```

Look for `Maintainer decision: rejected`. The submitted file passed its prepared check. A second probe showed that duplicate fields could override the recorded summary and a malformed exit status could crash the reader. The replay reads saved evidence. To inspect the commands, diff and review together, run `python3 -S scripts/observe.py --example` and open the printed loopback address. [Walk through the decision](examples/replaying-worker-trace/README.md) · [Replay with restricted access](examples/replaying-worker-trace/restricted.md)

## Try a change of your own

Start in the repository where you would accept the change. If you use Nix on x86-64 Linux, you can [pin the Lab as a flake input](examples/consuming-flake/README.md) and register a first package on CPU without cloning the Lab.

For an agent-led setup, give your coding agent an issue and this brief.

> Use the GitHub repository `othercriteria/harness-lab` and follow `docs/receiving-repository.md` in that checkout. Read our repository instructions. Rehearse preparation on CPU, then pin our base commit, choose the files a local Worker needs and specify which it may edit. Prepare a check that exposes the defect on the base. With an authorized GPU host and a suitable recipe, dispatch the job. Review the staged patch, run the check in isolation and tell me which revision you tested, what you found and whether you would take it. Leave application and publication for a separate decision.

| I want to… | Start here |
| --- | --- |
| Prepare a package without a GPU | [Bundle a real Makefile fix](docs/receiving-repository.md#try-the-path-on-cpu) or [use a small receiver checkout](docs/receiver-checkout.md). |
| Run a local model | [Set up the operator host](docs/operations.md), then [choose a recipe on a short task](docs/ladder.md). |
| Compare models or harnesses | [Run selected Terminal-Bench 2.1 tasks](examples/harbor-terminus/README.md) or [measure a queue of accepted results](examples/whole-workload/README.md). |
| Inspect or change the Lab | [Browse the guides](docs/README.md), [run developer checks](docs/development.md) or [find an issue](https://github.com/othercriteria/harness-lab/issues). |

Live native runs have been exercised on x86-64 Linux with Nix, a user systemd manager, Bubblewrap and one NVIDIA GPU. Model weights and live experiment stores are separate. The [host profile](docs/operations.md#select-a-host-profile) determines which services the Lab manages. Harbor uses Docker and its own task environments.

**Before using private code**, review [what the commands access](docs/command-access.md) and [who can read a job](docs/review-disclosure.md). The outer agent and operator can see selected source. Traces can retain it, and a live Observatory can serve it to other processes on the host.

## What have we learned?

### Most of the time we saved came from failing faster

On one RTX 4090 we ran nine [local tasks](docs/ladder.md) once each with Muse Glimmer 1.5 at medium effort and once with the recipe we had picked for each task. The clock ran from model readiness through verification. We reviewed the code and the agent’s claims separately, outside that clock.

| Work | Glimmer | Previous recipes |
| --- | ---: | ---: |
| First seven tasks | 7 accepted in 125 s | 5 accepted in 304 s |
| SQLite migration and two-branch Git backport | 0 accepted in 103 s | 0 accepted in 732 s |

Two tasks neither side solved accounted for **78% of the time saved**. On the first seven, both sides delivered six working implementations and correctly explained one impossible request. Two inaccurate handoffs cost the earlier recipes two acceptances. On the last two, **all four submissions passed the public tests**. Both migration planners missed a ledger with an uppercase name. Both backports swallowed an unrelated exception.

We then shortened the deadlines on six promising tasks. Across three fresh seeds per task, Glimmer earned 17 of 18 acceptances. The one miss committed partial data after an insert failed. [Paired runs, follow-up checks and timing boundaries](docs/studies/glimmer-ladder.md)

### The same benchmark score can hide very different runs

On three previously explored Terminal-Bench 2.1 tasks, Worker, pi and Terminus-2 each earned full upstream reward with Glimmer on every task. Here are the **agent seconds** for one run per combination, excluding model startup and verification.

| Task | Worker | pi | Terminus-2 |
| --- | ---: | ---: | ---: |
| Prove addition commutes in Coq | 14 | 17 | 39 |
| Cancel queued and running async tasks | 181 | 248 | 720 |
| Write one file that compiles as Rust and C++ | 168 | 148 | 197 |

The 720-second run included a costly retry. Terminus-2 recovered from an output-length error. Its trajectory omitted the discarded generation, which cost **268 seconds** and 44% of the output tokens recorded by the model server. The three solutions also behaved differently when a job failed with an ordinary exception, a case the task left open. [Compare the traces and independent probes](examples/harbor-terminus/glimmer-replay.md)

### Ask a reviewer for a concrete way the code could be wrong

In a [four-harness comparison](docs/studies/standard-worker-comparison.md), all 32 issue exporters passed the original code checks. Only one handled a valid spelling of issue 7 with 4,500 leading zeroes. We added that input to the verifier and replayed the archived submissions on CPU.

Can a local reviewer help find gaps like that? Glimmer recommended accepting all six submissions in a general review, including tests that missed a required limit. In a separate exercise we asked it to **propose a small mistake and predict which tests would catch it**. One proposal made a truncated preview claim it was complete. All 10 submitted tests and all 11 tests we had actually landed missed the mistake. [Review prompts and isolated checks](docs/studies/glimmer-maintainer.md)

For a change to a real system, the receiving project can supply the decisive check. In [nixos-config](https://github.com/othercriteria/harness-lab/issues/199), a VM started a service and checked its log. Restoring the old module still let the service start, but the log assertion failed.

### What should you measure on your own machine?

Decide whether you need more successful jobs or coverage of every kind of job. In a [five-task queue](docs/studies/inkling-overnight-workload.md), Swift-Inkling delivered 21 accepted results in 52 minutes. Stock Inkling delivered 19 in 76 minutes. But we needed four successes **on each task**. Stock came closer, 13 of 20 versus 12, because it solved one SQLite migration. Extra wins on easier tasks could never fill that gap.

These are development experiments. We tune on familiar tasks and assume public benchmarks may have appeared in training. To make your own choice, [pick tasks like yours](docs/ladder.md#choosing-a-recipe-for-your-workstation) and [replay a workload score on CPU](examples/whole-workload/README.md).

[More studies and their limitations](docs/studies/README.md) · [What travels with a clone](SNAPSHOT.md)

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

## License

The Lab’s original code and documentation are available under the [MIT License](LICENSE). [Third-party attributions and license notices](docs/third-party-attribution.md)
