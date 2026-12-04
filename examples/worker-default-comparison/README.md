# Rebuild the Worker default comparison

The panel compares Qwen3.8-27B and Inkling 2 Mini running the same Worker on one RTX 4090. Three assignments come from Terminal-Bench 2.1. Two were prepared for this panel from repository maintenance requests. Each maintenance assignment gives both models the same brief, files and edit permissions. The package IDs differ because each package binds its model recipe.

## Which model to dispatch

Keep Qwen3.8-27B as the general Worker default on this workstation. Inkling was faster and delivered more usable first submissions, including both startup-guard assignments. It also introduced two material problems on the second seed. Its Coq proof failed to compile and its LaTeX edits included substitutions outside the permitted families. The decision rule required every material regression unique to Inkling to be resolved before a promotion trial.

| Across ten dispatches per model | Qwen | Inkling |
| --- | ---: | ---: |
| Original implementation and supported handoff accepted | 2 | 5 |
| Accepted after permitted repairs | 7 | 7 |
| Total dispatch time across all ten | 2,940 s | 2,234 s |
| Dispatch time per accepted result after repair, predeclared work mix | 305 s | 222 s |
| Active hosted review and repair per accepted result, same mix | 0.78 min | 0.36 min |

Inkling saved 27% on the weighted dispatch measure after repairs. The difference varied by seed: Inkling saved 48% on the first and took roughly 1% longer on the second. Each weighted numerator includes failed dispatches. The weights give the two maintenance tasks 60% of ordinary work. Early hosted judgments and the time spent on actual corrections stand in for Maintainer labor. Human review time was unmeasured.

Both models needed help on dependency-pin parsing. All four original patches passed their package tests, and independent review identified violations on each. Inkling completed asynchronous cancellation with the required cleanup on one seed; Qwen missed it twice. These results support trying Inkling on bounded maintenance with separate acceptance review. The panel used five task types, two seeds each, three previously explored public tasks and one workstation. We stopped at the predeclared first-stage decision. [Per-dispatch results, clocks, review and paired sensitivity](../../results/worker-default-stage-one-087.json)

## Maintenance assignments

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

The Harbor Worker adapter sent temperature 0.6 and inherited the other sampler settings from its backend. For example, the Inkling Coq server log at seed 20732 reports top-k 50, top-p 1.0 and repeat penalty 1.0. The registered profile lists top-k 20 and top-p 0.95. Reproduction of that Harbor cell requires the original request builder and backend. The rendered prompt used medium reasoning effort (0.7). [Sampling provenance follow-up](https://github.com/othercriteria/harness-lab/issues/135)

| Dispatch | Starting state | Bounds and clocks |
| --- | --- | --- |
| Harbor on the three terminal tasks | Fresh server for each dispatch. One discarded output token primes the first public prompt and tool definitions. | Worker has 131,072 cumulative output tokens. The agent limits are 900 seconds for Coq and cancellation and 750 seconds for LaTeX. The verifier has its own limit. Full dispatch includes server startup, warm-up, the trial and server close. |
| Delegate on the two maintenance assignments | Fresh backend for each dispatch. The task's first model request sees a cold prompt cache. | The ordinary 128-request recipe uses a 360-second task ceiling with 40 seconds reserved for verification, and a 540-second end-to-end deadline. The dispatch clock runs from job submission through terminal state and verified cleanup. |

To repeat a Harbor cell on a prepared workstation, use its task, profile and seed from the freeze with `pair.py ROOT FRESH_LABEL TASK worker --profile PROFILE --seed SEED --worker-total-tokens 131072` inside the restoring GPU wrapper. The recorded agent and verifier image IDs are in the identity file. A newly prepared build can produce different image IDs. [Harbor setup and wrapper](../harbor-terminus/README.md#run-one-warm-attempt-per-task) · [Harbor phase clocks](../harbor-terminus/timing.md)

## Separate graded ladder

Both models delivered four independently accepted originals across six known local tasks. Both correctly reported the impossible contract. Inkling was faster on all six fresh matched seeds. Across the panel its full dispatches totaled 533 seconds, compared with 1,241 seconds for Qwen. SQLite accounted for most of the difference in ready-task time. One seed per rung provides a routing lead; it cannot establish a reliability rate. [Reviewed arms, clocks and linked receipt hashes](../../results/graded-worker-ladder-087.json) · [What accounts for the time between GPU requests](overhead.md)

| Graded task | Qwen ready-task seconds | Inkling ready-task seconds | Independent original result for both |
| --- | ---: | ---: | --- |
| Short Git backport | 43.4 | 29.5 | Accepted |
| Frame Decoder | 56.1 | 27.9 | Accepted |
| Feasible byte codec | 44.7 | 17.9 | Accepted, including exhaustive checks |
| Impossible byte codec | 35.9 | 14.8 | Accepted blocker with a counting argument |
| SQLite migrations | 585.5 | 123.7 | Both missed an existing ledger with a case-equivalent table name |
| Dual-branch Git backport | 305.2 | 157.1 | Both legacy branches swallowed an unrelated exception |

Both SQLite submissions passed the existing canonical and behavioral checks. The same supplemental probe reproduced the failure in both sealed originals and passed on the frozen reference. Both long Git submissions passed canonical checks and failed the independent behavioral test on the legacy branch. No repairs entered this screen. CPU verification and timing probes overlapped portions of the long attempts. Each GPU dispatch ran alone. [SQLite grading follow-up](https://github.com/othercriteria/harness-lab/issues/140)
