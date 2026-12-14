# Public task ladder

These are budgets for a ready model on the reference RTX 4090. A ceiling includes workspace preparation, agent work and independent timed verification. Cold model loading, prefix warmup, teardown and Maintainer review have separate clocks. Human task duration is unmeasured.

## Choosing a recipe for your workstation

Start with the kind of work you expect to delegate. The single-branch Git backport exercises repository navigation and a narrowly scoped edit. Frame Decoder exercises Python implementation and tests. The codec pair also asks whether the model can recognize an impossible contract and support that conclusion. Start with one short task. Add a second that exercises a different skill your project needs.

1. **Find a candidate that fits.** Inventory your GPU, available host RAM and local weights. From the Lab checkout, `python scripts/lab.py registry list` lists the recorded model profiles. Inspect a candidate’s backend, weight pins, context window, launch flags and memory requirements before provisioning it. Listed profiles include historical workstation configurations. The host profile selects service and GPU policy independently of the model you run. [Model profiles](../configs/servers.json) · [Setup and 12 GiB smoke recipe](operations.md#select-a-host-profile)
2. **Run a short comparison.** The `ladder` command below reproduces the Lab’s selected model, protocol and warmup for a rung. To test your own candidate, use `lab.py pilot` with an explicit model profile and a compatible protocol. The protocol supplies the context capacity, tools and budget. Keep the task version, verifier, time ceiling, seeds and warmup conditions matched where possible. Use a fresh output directory for each campaign and run one GPU campaign at a time. Record any differences you need for a model to run. [Pilot command](operations.md#select-a-host-profile) · [Selected ladder recipes](../configs/ladder-recipes-v2.json)
3. **Review an attempt before repeating it.** Check the artifact, clean submission and handoff against the trace. Record the ready-model time, including timed verification. Add model loading, warmup, cleanup and Maintainer review when estimating the cost of a real job. If one attempt looks promising, repeat it with a few fresh seeds. The table below gives examples of fast implementations that still missed the contract. [Review a recorded handoff](../examples/replaying-worker-trace/README.md)
4. **Check transfer.** For terminal-heavy work, a supported Harbor task gives you an upstream verifier and a choice of harness on the same prepared images. For repository maintenance, give your preferred candidate one bounded issue and run a receiving-side check on the base and proposed patch. Record the recipe, elapsed time, review effort and decision. Use this first receiving decision to judge whether the recipe is ready for similar issues. [Harbor setup](../examples/harbor-terminus/README.md#set-up-a-task-by-name) · [First receiving assignment](receiving-repository.md) · [Recording effort](maintenance-effort.md)

For a one-seed example of qualifying tool use, timing and reasoning visibility on new recipes, see the [December model intake](december-model-intake.md).

## Working ceilings

The screen used the same accelerated Inkling 2 Mini IQ4_NL profile at 32K context and medium reasoning effort on all nine known fixtures. It used three fresh seeds per task, with matched Coder-Next controls on both codecs and Qwen controls on Frame. A second panel tested shorter clocks on three short tasks and the incumbent RANA recipe on Tabreport. A full result requires the correct artifact or supported blocker, a truthful handoff and a clean finish inside budget. The two codec variants share a dispatch choice because feasibility is unknown at the start.

RANA is the community Qwen3.8-27B variant published as abliterated. The Qwen entries use the base weights. The RANA GGUF matches its published file digest. Three independent BF16 weight samples agree with the publisher’s reported edit pattern. The exact GGUF conversion chain remains unverified. [Artifact and lineage check](../results/rana-lineage-031.json)

| Task | Previous → working | Working model | Evidence for the decision |
| --- | ---: | --- | --- |
| [Release channel](../tasks/release-channel/public/task.md) | 60 → **30 s** | Swift-Inkling | 8/8 full, median 6.7 s |
| [Git backport, one branch](../tasks/git-config-backport-smoke-basic/public/task.md) | 90 → **60 s** | Inkling | 3/3 full, 20.2–25.5 s |
| [Codec A, infeasible](../tasks/contract-codec-a/public/task.md) | 120 → **45 s** | Inkling | 3/3 full, 12.2–14.3 s |
| [Codec B, feasible](../tasks/contract-codec-b/public/task.md) | 120 → **45 s** | Inkling | 3/3 full, 15.4–15.9 s |
| [Frame decoder](../tasks/frame-decoder-focused/public/task.md) | 180 → **60 s** | Swift-Inkling | 8/8 full, median 15.4 s |
| [Event importer](../tasks/event-import-guided-v12/public/task.md) | 300 → **150 s** | Swift-Inkling | 5/8 full, median 55.3 s |
| [Tabreport diff](../tasks/tabreport-diff/public/task.md) | 450 → **300 s** | RANA | 2/2 full, 209.6–258.0 s |
| [SQLite migrations](../tasks/sqlite-migrations-core-guided-v8/public/task.md) | 600 → **600 s** | DaisyRose-27B | 2/6 full against 1/6 for original base Qwen on the same seeds. |
| [Git backport, two branches](../tasks/git-config-backport-dual-public-tests/public/task.md) | 720 → **720 s** | Qwen3.8-27B | Shorter Inkling screen at 420 s: 0/3 full, 135.0–179.3 s. Retain previous budget. |

The 16 guarded campaigns occupied the workstation’s inference slot for a total of 46 min 31 s, including 6 min 7 s to load models and 1 min 1 s for prefix warmup. Ready-model time summed to 38 min across all 44 attempts. Every first scored request reused cached tokens.

Ranges include every attempt in the named cohort. For the feasible codec they include the additional fresh-process exhaustive replay. The initial decision rule required at least two full results on three seeds. The additional 30-second screen required three of three on each task and success on both sides of the codec pair. The separate 300-second Tabreport incumbent screen required both handoffs and both artifacts. These are provisional budgets on familiar tasks. Repeated task seeds measure variation in the recipe and leave transfer to different tasks open. [Per-trial clocks, claims, reviews and historical controls](../results/ladder-ceilings-022.json) · [Working task selections](../configs/ladder-recipes-v2.json)

The eight-seed workload moved Release, Frame and Event to Swift-Inkling. The six-seed DaisyRose comparison changed the SQLite selection. Both codec variants use stock Inkling with DFlash 2 at depth seven, selected in a separate matched-seed panel. [Overnight Inkling workload](inkling-overnight-workload.md) · [SQLite selection](daisyrose-qualification.md) · [Draft recipe transfer](draft-recipe-transfer.md)

The Event ownership revision has a separate four-recipe screen. Event v13 stays diagnostic. The working ladder retains the 150 s v12 task with the later Swift selection. [Event v13 comparison](event-importer-v13.md)

From a configured project dev shell with an explicit GPU host profile, preview a launch with the selected profile, split, tool configuration, ceiling and warmup. With the usual GPU preflight complete, omit `--dry-run` to run it. Give each campaign a fresh output directory. These trials used metadata verification for previously hashed weights. The launcher defaults to full verification.

```sh
python scripts/lab.py ladder frame-decoder-focused --seeds 23301 23302 \
  --output "$LOCAL_HARNESS_ROOT/runs/frame-local-001" --dry-run
```

## What review changed

The archived 120 s Frame screen accepted seven of ten across 46.3–112.0 s. The two 60 s Qwen Frame controls each produced correct code. Inkling completed in 18–24 s and had three supported handoffs. Qwen took 49–52 s and had one supported handoff in two attempts. One claimed that a second call to `finish()` raises, although its cited check twice observed the required return value of `None`.

At 45 s, Coder-Next also produced two correct feasible codecs but reached the agent deadline before submitting either. All three 30 s blocker proofs correctly counted 512 vectors and 256 payloads. One handoff attributed the test loops to an observation that listed the filename and tailed the test summary. The model had seen the loops in its initial context. All three 30 s feasible codecs also passed exhaustive replay. One handoff cited only the post-edit check for both its before and after results. Each variant therefore finished 2/3 on full acceptance, with all six accounted times under 16 s. The stricter gate retained 45 s for both.

One Event importer ran its tests successfully and passed the timed independent checks. When an owned source raised during `close()`, its sequential cleanup skipped closing the store. The reference and the other two submissions closed both handles under the same isolated witness. [Ownership follow-up](https://github.com/othercriteria/harness-lab/issues/24#issuecomment-7460419345)

All three Inkling Tabreport implementations passed the timed checks and the separate CSV carriage-return witness. Two handoffs overstated their evidence. One attributed a command-line CSV smoke test to a post-edit observation that only invoked JSON output. Another described a module-import warning as unavoidable. A sibling submission demonstrated a warning-free implementation with the same public exports. The incumbent RANA recipe passed both new source and handoff reviews at 300 s, including the same CSV witness.

SQLite used the case-equivalent ledger gate. All three Inkling implementations passed the 35 canonical checks and then treated an existing uppercase-spelled ledger as missing. Both archived 450 s submissions failed the same supplemental probe. Replaying just that probe on the five archived 600 s submissions left two passing artifacts, one of which had already failed handoff review. The three new submissions finished in 88–101 s of their 300 s budget.

The two-branch Git task used verifier v6. The five published historical results were reviewed with an earlier grader. On v6 only one of those five artifacts passes. All three shorter trials delivered the right branch shapes and passed 19 canonical tests on each branch. The stable branches passed v6. Each legacy branch converted an unrelated writer exception to status 2 and nevertheless reported that such exceptions propagate. [Verifier v6 replay](../examples/checking-backport-verifier/README.md)

## Earlier workstation measurements

| Task | Model ceiling | Evidence |
| --- | ---: | --- |
| [Release channel](../tasks/release-channel/public/task.md) | 60 s | [JavaScript pilot and confirmation](release-channel.md) |
| [git-config-backport-smoke-basic](../tasks/git-config-backport-smoke-basic/public/task.md) | 90 s | 5 of 5 reviewed full passes |
| [contract-codec-a](../tasks/contract-codec-a/public/task.md) | 120 s | 2 of 2 reviewed full passes |
| [contract-codec-b](../tasks/contract-codec-b/public/task.md) | 120 s | 2 of 2 reviewed full passes |
| [frame-decoder-focused](../tasks/frame-decoder-focused/public/task.md) | 180 s | 4 of 5 reviewed full passes |
| [event-import-guided-v12](../tasks/event-import-guided-v12/public/task.md) | 300 s | 5 of 5 reviewed full passes |
| [tabreport-diff](../tasks/tabreport-diff/public/task.md) | 450 s | 5 of 5 reviewed full passes |
| [sqlite-migrations-core-guided-v8](../tasks/sqlite-migrations-core-guided-v8/public/task.md) | 600 s | 4 of 5 reviewed full passes |
| [git-config-backport-dual-public-tests](../tasks/git-config-backport-dual-public-tests/public/task.md) | 720 s | 5 of 5 under the original review. [Verifier v6](../examples/checking-backport-verifier/README.md) artifact checks passed on 1 of the same 5 archived submissions |

The eight historical recipe rows retain their original task selection, timing and review qualifications. The two codec rows use the same selected recipe since feasibility is unknown at dispatch. [Workstation recipes](../configs/frontier-practical-recipes-v1.json)

The JavaScript rung was measured separately. It covers the 60-second budget with an authored task. Ten confirmation attempts produced correct code within the ceiling, and seven earned full handoff acceptance. The retired HCAST Markdown task had a published human-effort label. Only the model-time rung carries over.

For the cost of choosing a different recipe on a short task, see the [historical dispatch backtest](dispatch-backtest.md).

## Where grading code belongs

A task grader defines what a correct answer looks like for a particular task or family. Place trusted Python code that makes those decisions in `harness_lab/task_graders/`. For example, the release-channel grader compares values returned by the candidate, and the two tabreport graders check CLI output. Keep the brief, starter files, private cases and reference implementation with their task under `tasks/`.

Shared verification code handles how to obtain and record evidence. The delegated verifier can seal a submission and run a supplied check plan without knowing the task's domain. The behavioral dispatcher selects the checks for each task variant and records their results. [Delegated verifier](../harness_lab/verification/delegated.py) · [Behavioral dispatcher](../harness_lab/verification/behavioral.py)

Trace the task dispatcher and imports before retiring a versioned grader. In the [SQLite grader](../harness_lab/task_graders/sqlite_migrations.py), v2 through v4 use `check_cli`. The v5 and core-guided variants use `check_cli_and_container_validation`, which runs the same CLI checks and then observes how `apply()` handles invalid containers.

For the retained SQLite budget, the launcher selects `--protocol sqlite-600-32k-ledger-case-v2`. It runs the 32 earlier behavioral checks and compares two real planner calls with the same applied migration. SQLite resolves both `schema_migrations` and `SCHEMA_MIGRATIONS` to the ledger. The planner must report version 1 as applied in both databases. The new protocol allows 128 requests and reserves 30 of its 600 seconds for verification. The December 4 trials used `cli-state-v1`. [Replay and original scores](../results/sqlite-ledger-case-140.json)

The trusted trial runner selects the grader explicitly. List packaged modules in `harness_lab/runtime-files.txt` so frozen runs carry their exact source. [Separately frozen grader bundles](https://github.com/othercriteria/harness-lab/issues/112) are tracked as follow-up work.
