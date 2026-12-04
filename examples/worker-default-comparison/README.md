# Rebuild the Worker default comparison

The panel compares Qwen3.8-27B and Inkling 2 Mini running the same Worker on one RTX 4090. Three assignments come from Terminal-Bench 2.1. Two were prepared for this panel from repository maintenance requests. Each maintenance assignment gives both models the same brief, files and edit permissions. The package IDs differ because each package binds its model recipe.

| Maintenance assignment | What Worker receives | What it must deliver |
| --- | --- | --- |
| [Startup guard projection](guard/brief.md) | The server-owner source, the Observatory package initializer and a [public test](guard/test_public.py) | An importable function that classifies an owner stop and extracts telemetry, plus regression tests |
| [Offline adapter pin inventory](pins/brief.md) | The Harbor requirements file, the pi package manifest and a [public test](pins/test_public.py) | A Python command that reports both exact dependency pins from a supplied repository root, plus regression tests |

## Rebuild both public assignments

From a full Git clone on Linux with Python 3.13, run the following commands at the repository root. Preparation runs offline. It reads the original files from Git revision `c659558`, adds each assignment's public test and verifies the snapshot, edit permissions, public contract and exact model-visible `task.md` against the registered packages.

```sh
scratch=$(mktemp -d)
python3 -B -S examples/worker-default-comparison/prepare.py "$scratch/tasks"
cat "$scratch/tasks/guard/public/task.md"
cat "$scratch/tasks/pins/public/task.md"
```

Each `public/` directory contains the files Worker could inspect, including the brief with its generated edit scope. The adjacent `snapshot.json` identifies the initial bytes and the permitted new files. The grading plan calls for independent contract cases, the supplied public test and the submitted regression suite in a separate evaluator. Each brief had a blind review and a separately sealed first solution. The example reproduces the public inputs and records the checksum of each private checker. [Snapshot and package identities](identities.json) · [Package preparation and isolated verification](../../docs/delegation-artifacts.md)

## Repeat the frozen order and interpret its clocks

At seed 20731, the task order was `prove-plus-comm`, `cancel-async-tasks`, `overfull-hbox`, `guard`, `pins`. Qwen ran first on tasks 1, 3 and 5. Inkling ran first on tasks 2 and 4. Seed 20732 kept the task order and reversed each model pair. The design assigns weights of 15%, 15%, 10%, 30% and 30% in that order and also calls for an equally weighted report. The freeze lists all 20 planned dispatches, both 32k server configurations, sampling, model and draft weight hashes, and harness file digests. [Original stage-one freeze](freeze.json) · [Registered Worker recipes](../../configs/delegate-recipes-v1.json)

| Dispatch | Starting state | Bounds and clocks |
| --- | --- | --- |
| Harbor on the three terminal tasks | Fresh server for each dispatch. One discarded output token primes the first public prompt and tool definitions. | Worker has 131,072 cumulative output tokens. The agent limits are 900 seconds for Coq and cancellation and 750 seconds for LaTeX. The verifier has its own limit. Full dispatch includes server startup, warm-up, the trial and server close. |
| Delegate on the two maintenance assignments | Fresh backend for each dispatch. The task's first model request sees a cold prompt cache. | The ordinary 128-request recipe uses a 360-second task ceiling with 40 seconds reserved for verification, and a 540-second end-to-end deadline. The dispatch clock runs from job submission through terminal state and verified cleanup. |

To repeat a Harbor cell on a prepared workstation, use its task, profile and seed from the freeze with `pair.py ROOT FRESH_LABEL TASK worker --profile PROFILE --seed SEED --worker-total-tokens 131072` inside the restoring GPU wrapper. The recorded agent and verifier image IDs are in the identity file. A newly prepared build can produce different image IDs. [Harbor setup and wrapper](../harbor-terminus/README.md#run-one-warm-attempt-per-task) · [Harbor phase clocks](../harbor-terminus/timing.md)
