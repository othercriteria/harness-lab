# Local Harness Lab

**Delegate a change to a local model and decide whether to take it.** Give Harness Lab a brief, selected files from a pinned commit and a list of paths the model may change. The Lab runs your checks in a separate sandbox and brings back the results alongside the proposed patch and the model’s account of its work. Your checkout stays out of the model’s workspace.

The same local Worker can tackle benchmark tasks. Compare models and coding agents on one GPU, then open a trial to see what the agent did, what the grader saw and where the time went.

In one [Footsteps repair](examples/receiving-footsteps-243/README.md), the game counted an automatic opening as a player choice. The local agent wrote the one-line fix. The reviewing agent replaced its regression test. The receiving project checked another edge case before [merging the change](https://github.com/othercriteria/footsteps/pull/245).

[Try it offline](#see-why-a-passing-patch-was-rejected) · [Delegate a change](#try-a-change-of-your-own) · [Use a Nix flake](examples/consuming-flake/README.md) · [Compare tools](#where-does-the-lab-fit) · [Findings](#what-have-we-learned) · [Architecture](#where-does-the-code-run)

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
| Compare models or harnesses | [Run Terminal-Bench, QuixBugs, DABstep or AIME tasks](examples/harbor-terminus/README.md) or [measure a queue of accepted results](examples/whole-workload/README.md). |
| Inspect or change the Lab | [Browse the guides](docs/README.md), [run developer checks](docs/development.md) or [find an issue](https://github.com/othercriteria/harness-lab/issues). |

Live native runs have been exercised on x86-64 Linux with Nix, a user systemd manager, Bubblewrap and one NVIDIA GPU. Model weights and live experiment stores are separate. The [host profile](docs/operations.md#select-a-host-profile) determines which services the Lab manages. Harbor uses Docker and its own task environments.

**Before using private code**, review [what the commands access](docs/command-access.md) and [who can read a job](docs/review-disclosure.md). The outer agent and operator can see selected source. Traces can retain it. The [live Observatory](docs/operations.md#watch-the-outer-harness) requires a password and grants its readers access to the whole selected catalog. The bundled example stays public.

## Where does the Lab fit?

These tools overlap. Pick a starting point by the question you need answered.

| Tool | A good starting question | What you can inspect |
| --- | --- | --- |
| Harness Lab | Would I take this change from a local model? | [Staged files, cited observations and separate decisions](docs/handoff-receipts.md) about verification, acceptance and application |
| [Aider](https://aider.chat/docs/git.html) | Can we edit this repository together? | Git diffs and commits you can review or undo |
| [Hermes Agent](https://hermesagent.com/docs) | Can my assistant reuse what it learned last time? | Persistent memory and reusable skills across sessions |
| [Harbor](https://docs.harborframework.com/) | How does an agent perform across a dataset of sandboxed tasks? | Trials, trajectories, artifacts and verifier rewards |
| [Inspect](https://inspect.aisi.org.uk/) | How should I design and score an evaluation? | Composable tasks, agents and scorers, with [sample logs and transcripts](https://inspect.aisi.org.uk/log-viewer.html) |

The Lab uses Harbor for [benchmark runs](examples/harbor-terminus/README.md#which-harness-ran) and has compared Aider on [repository changes](docs/studies/standard-worker-comparison.md). Hermes and Inspect are reference points here. Even the word *handoff* has two uses. [Harbor can reopen a supported agent session](https://docs.harborframework.com/jobs/handoff). A Lab handoff tells the next reader what the Worker claims, which observations it cites and what remains unverified.

## What have we learned?

### A good score can hide a bad answer

On one RTX 4090, Worker with Muse Glimmer 1.5 at low effort finished all 40 [QuixBugs Python repairs](examples/harbor-terminus/quixbugs.md#all-40-python-tasks) cleanly in one pass. All 40 passed the one-line edit check. **39 earned full upstream reward.**

The lone miss fixed an infinite loop. The next command exited zero and printed `['hello', ' worl']` for `'hello world'`. The handoff pointed to that output and correctly reported termination. It left the reader to spot the missing **d**. [Two local reviewers spotted it](docs/studies/worker-evidence.md). Even a passing repair in the [shortest-path pilot](examples/harbor-terminus/quixbugs.md#when-a-correct-edit-leaves-a-known-defect) returned 4 on a graph with a path of length 3. So did the reference.

The distinction travels beyond code. On [three DABstep payments questions](examples/harbor-terminus/dabstep.md), Worker answered two correctly. Its third explanation stated the right filtering rule but its calculation omitted 24 of 46 matching fee rules. On [five selected AIME problems](examples/harbor-terminus/aime.md), all five answers matched independent solutions. The grader checked only the answer string.

### Measure the work around the model

The QuixBugs panel took **20 minutes 36 seconds**, including just **6 minutes 59 seconds** in the agent. Environment setup, verification and work between tasks took the rest. [Preparation and independent probes had separate clocks](examples/harbor-terminus/quixbugs.md#where-the-time-went).

The harness can change the cost even on a solved task. These are agent seconds for one Glimmer run per combination on three familiar Terminal-Bench 2.1 tasks, excluding startup and verification.

| Task | Worker | pi | Terminus-2 |
| --- | ---: | ---: | ---: |
| Prove addition commutes in Coq | 14 | 17 | 39 |
| Cancel queued and running async tasks | 181 | 248 | 720 |
| Write one file that compiles as Rust and C++ | 168 | 148 | 197 |

All nine runs earned full reward. The 720-second run included a retry. The trajectory omitted a discarded generation that cost 268 seconds and 44% of the output tokens recorded by the server. [Compare the traces and independent probes](examples/harbor-terminus/glimmer-replay.md)

### Spend review time on a specific doubt

In a [general review](docs/studies/glimmer-maintainer.md), Glimmer recommended accepting all six submissions, including tests that missed a required limit. Asked instead to propose a small mistake and predict which tests would catch it, Glimmer proposed flipping a flag so a truncated preview would claim it was complete. All 10 submitted tests and all 11 landed tests missed it.

Our starting choice for a small change is [one Worker and a focused independent check](docs/studies/receiver-effort.md). Try [Glimmer low when you can name that check](docs/studies/glimmer-effort.md). On three maintenance jobs it saved 40 seconds over medium. Both settings delivered three acceptable proposals. Medium’s tests caught one more planted fault.

### What should you measure on your own machine?

Count accepted results for the work you need. In a [nine-task comparison](docs/studies/glimmer-ladder.md), two tasks that neither side solved accounted for 78% of the time saved. In a [five-task queue](docs/studies/inkling-overnight-workload.md), Swift-Inkling delivered 21 accepted results in 52 minutes. Stock Inkling delivered 19 in 76 minutes. With a target of four successes **on each task**, stock came closer, 13 of 20 versus 12, because it solved one SQLite migration.

These are development experiments. We tune on familiar tasks and assume public benchmarks may have appeared in training. To make your own choice, [pick tasks like yours](docs/ladder.md#choosing-a-recipe-for-your-workstation), [replay a workload score on CPU](examples/whole-workload/README.md) and [track the recipient’s effort](docs/maintenance-effort.md) from preparation through review.

[More studies and their limitations](docs/studies/README.md) · [What travels with a clone](SNAPSHOT.md)

## Who decides what lands?

The **Maintainer** can be you or your usual coding agent. **Delegate** packages the assignment and manages the job. **Worker** runs a local coding loop built on mini-SWE-agent. **Verifier** executes the supplied checks in a separate sandbox. The Maintainer decides whether the checks cover the contract and the handoff accurately describes the work. A hosted Maintainer reading a patch or trace can disclose that material to its provider.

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

For a **native assignment**, the Worker loop lives on the operator’s host. Only its commands run in the workspace sandbox. The controller holds the model connection and transfers a sealed candidate to the Verifier. Neither sandbox needs access to your original checkout.

![Native deployment on one Linux workstation. The controller talks to the GPU server, runs commands and checks in separate Bubblewrap sandboxes and records the evidence that Observatory serves on loopback.](docs/native-architecture.svg)

The dashed boxes are separate sandboxes. A fresh namespace runs each Worker command against the same working files. The private checks stay on the Verifier side. The [experiment store](docs/review-disclosure.md) can retain source text, including in prompts and command output, after the sandboxes are gone.

For **Harbor benchmarks**, offline Docker containers replace the two sandboxes in the diagram. The controller still owns the model connection. The pi CLI runs on the host with a Lab extension. [DSPy RLM and OpenCode](examples/harbor-terminus/clients.md) run in a third container and reach the task through a host relay. [Worker and mini-SWE-agent](examples/harbor-terminus/mini.md) share an upstream loop but use different tools and context management. Terminus-2 uses a persistent terminal. [Check the runner and any Lab modifications](examples/harbor-terminus/README.md#which-harness-ran) before comparing results.

## License

The Lab’s original code and documentation are available under the [MIT License](LICENSE). [Third-party attributions and license notices](docs/third-party-attribution.md)
