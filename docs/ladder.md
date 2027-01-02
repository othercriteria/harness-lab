# Public task ladder

These are budgets for a ready model on the reference RTX 4090. A ceiling includes workspace preparation, agent work and independent timed verification. Cold model loading, prefix warmup, teardown and Maintainer review have separate clocks. Human task duration is unmeasured.

If the first scored prompt differs from the warmed prefix, generation stops. Inspect `prefix-warmup-match.json` in the trial for the render hashes, input comparison and private artifact locations. A template can cross midnight even when the only request change is a smaller output allowance. Keep the failed run. For a paired comparison, start both arms again under new IDs on the same date. Date masking is diagnostic only.

## Choosing a recipe for your workstation

Start with the kind of work you expect to delegate. The single-branch Git backport exercises repository navigation and a narrowly scoped edit. Frame Decoder exercises Python implementation and tests. The codec pair also asks whether the model can recognize an impossible contract and support that conclusion. Start with one short task. Add a second that exercises a different skill your project needs.

1. **Find a candidate that fits.** Inventory your GPU, available host RAM and local weights. From the Lab checkout, `python scripts/lab.py registry list` lists the recorded model profiles. Inspect a candidate’s backend, weight pins, context window, launch flags and memory requirements before provisioning it. Listed profiles include historical workstation configurations. The host profile selects service and GPU policy independently of the model you run. [Model profiles](../configs/servers.json) · [Setup and 12 GiB smoke recipe](operations.md#select-a-host-profile)
2. **Run a short comparison.** The `ladder` command below runs the selected model and protocol with the current Worker prompt. To test your own candidate, use `python scripts/lab.py pilot` with an explicit model profile, a compatible protocol and `--warm-current-prefix`. The protocol supplies the context capacity, tools and budget. Keep the task version, verifier, time ceiling, seeds and warmup conditions matched where possible. Use a fresh output directory for each campaign and run one GPU campaign at a time. Record any differences you need for a model to run. [Pilot command](operations.md#select-a-host-profile) · [Selected ladder recipes](../configs/ladder-recipes-v2.json)
3. **Review an attempt before repeating it.** Check the artifact, clean submission and handoff against the trace. Record the ready-model time, including timed verification. Add model loading, warmup, cleanup and Maintainer review when estimating the cost of a real job. If one attempt looks promising, repeat it with a few fresh seeds. [Review a recorded handoff](../examples/replaying-worker-trace/README.md)
4. **Check transfer.** For terminal-heavy work, a supported Harbor task gives you an upstream verifier and a choice of harness on the same prepared images. For repository maintenance, give your preferred candidate one bounded issue and run a receiving-side check on the base and proposed patch. Record the recipe, elapsed time, review effort and decision. Use this first receiving decision to judge whether the recipe is ready for similar issues. [Harbor setup](../examples/harbor-terminus/README.md#set-up-a-task-by-name) · [First receiving assignment](receiving-repository.md) · [Recording effort](maintenance-effort.md)

## Working ceilings

The [ladder registry](../configs/ladder-recipes-v2.json) selects a **server profile and task protocol** for each task. Its stored warmup files document the historical selection runs. Each new ladder launch writes `inputs/current-prefix.json` from the public fixture and current tools before loading the model. Worker checks that the rendered prompt matches before generating. The first response’s `prefix-warmup-usage.json` reports observed cache reuse when available.

A delegated job uses a [separate recipe catalog](../configs/delegate-recipes-v1.json). [Compare the two](#compare-a-rung-with-delegate) before transferring a choice.

| Public brief | Ceiling | Selected recipe on the reference workstation | Evidence at selection |
| --- | ---: | --- | --- |
| [Release channel](../tasks/release-channel/public/task.md) | 30 s | Swift-Inkling, DSpark 7 | 8 of 8 accepted |
| [Codec A, infeasible](../tasks/contract-codec-a/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2 | 3 of 3 supported blockers |
| [Codec B, feasible](../tasks/contract-codec-b/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2 | 3 of 3 accepted |
| [Reserve space](../tasks/reservation-proof/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2, [KVM setup](#learn-an-unfamiliar-proof-language) | 3 of 3 accepted |
| [Batch two reservations](../tasks/reservation-batch/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2, [KVM setup](#learn-an-unfamiliar-proof-language) | 3 of 3 accepted |
| [Verify an accumulator loop](../tasks/reservation-loop/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2, [KVM setup](#learn-an-unfamiliar-proof-language) | 3 of 3 accepted |
| [Single-branch Git backport](../tasks/git-config-backport-smoke-basic/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2 | 3 of 3 accepted |
| [Frame decoder](../tasks/frame-decoder-focused/public/task.md) | 30 s | Glimmer 1.5, medium, DFlash 2 | 3 of 3 accepted |
| [Status board, PNG](../tasks/status-board-visual/public/task.md) | 60 s | Glimmer 1.5, high, DFlash 2, [vision setup](#read-a-status-board) | 3 of 3 accepted |
| [Status board, text](../tasks/status-board-text/public/task.md) | 60 s | Glimmer 1.5, high, DFlash 2 | 3 of 3 accepted |
| [Switchyard, PNG](../tasks/switchyard-visual/public/task.md) | 120 s | Glimmer 1.5, high, DFlash 2, [vision setup](#trace-the-switchyard) | 3 of 3 accepted |
| [Switchyard, text](../tasks/switchyard-text/public/task.md) | 120 s | Glimmer 1.5, high, DFlash 2 | 3 of 3 accepted |
| [Event importer v12](../tasks/event-import-guided-v12/public/task.md) | 150 s | Swift-Inkling, DSpark 7 | 5 of 8 accepted |
| [Tabreport diff](../tasks/tabreport-diff/public/task.md) | 120 s | Glimmer 1.5, medium, DFlash 2 | 3 of 3 accepted |
| [SQLite migrations v8](../tasks/sqlite-migrations-core-guided-v8/public/task.md) | 600 s | DaisyRose-27B, MTP 2 | 2 of 6 accepted |
| [Two-branch Git backport](../tasks/git-config-backport-dual-public-tests/public/task.md) | 720 s | Base Qwen3.8-27B, RANA tensor layout | Retained. The same 1 of 5 archived artifacts passed verifiers v6 and v7. |

Acceptance requires correct work or a supported blocker, a clean finish in budget and a handoff supported by evidence. These small development samples came from different campaigns. The last row has no new qualifying run. Keep both codecs on the same recipe because feasibility is unknown at dispatch. Event v13 remains a [diagnostic variant](studies/event-importer-v13.md).

See the [Glimmer comparison and shorter-clock trials](studies/glimmer-ladder.md) for the current one-seed screen and provisional three-seed choices. The [original ceiling screen](../results/ladder-ceilings-022.json) covers the Git smoke and initial budgets. Later decisions draw on the [draft comparison and Tabreport replay](studies/draft-recipe-transfer.md), [Swift workload](studies/inkling-overnight-workload.md), [DaisyRose comparison](studies/daisyrose-qualification.md) and [Git v7 regrade](../examples/checking-backport-verifier/README.md). RANA is a separate weight artifact. The two-branch Git recipe uses base weights quantized with a similar tensor layout. [RANA lineage audit](../results/rana-lineage-031.json)

## Learn an unfamiliar proof language

The three [AnTT pilots](../examples/antt-guest/README.md) need a provisioned KVM guest and `LAB_ANTT_GUEST`. Run the CPU controls first. Worker fills a small recursive definition and certifies that it grants exactly the requested amount up to available space. The second task asks why splitting a request into two leaves the same total grant. The [loop task](../examples/antt-guest/README.md#choosing-the-induction) removes the proof cases. Worker must prove that a loop carrying an accumulator agrees with a recursive grant. Only `Lib.antt` is writable. The first two tasks permit expression edits. The loop task also permits restricted helper theorems and proof equations. All three use a fresh guest for final proof checking.

## Check the tests a Worker delivered

On `tabreport-diff`, **Test delivery** is a separate requirement for success. After product verification, the Lab runs `python -m unittest discover -s tests` in a fresh sandbox copy with no private fixtures. Discovery gets up to 5 seconds within the remaining task clock. The supplied test files must be unchanged and the count of passing tests must exceed the 21 supplied cases. Skips and expected failures do not count toward that increase.

Inspect `test_delivery` in the outcome, `summary.json` or `finalization-review.json` to distinguish a failed discovery, a changed suite, no additional pass and unavailable evidence. Each prevents success even if **Verified correctness** passes. Older runs retain their original scores. Discovery output comes from the submission and can be spoofed. Review the changes for relevance and sensitivity to actual regressions.

## Check which files changed

Both status board tasks allow changes only to `board.py`. Both Switchyard tasks allow only `switchyard.py`. Each declares these exact paths in `task.json` under `allowed_write_paths`. Worker can use scratch files during the attempt and remove them before submission. There is no warning at finalization.

After the attempt, the outer harness compares the frozen public files with the submitted workspace by path, contents and executable bits. A rename counts as a deletion and an addition. Empty directories do not count. An extra test can therefore give **PASS** for verified correctness and **FAIL** for file scope. Either a violation or an unavailable inventory prevents overall success. The checker refuses to follow links.

Look for **File scope** in Observatory or `write_scope` in `summary.json` and `finalization-review.json`. The receipt counts all violations and lists up to 12. Use `changes.diff` and the saved workspace to inspect the changes. Older runs and tasks without a declared policy have no scope score.

## Read a status board

The two tasks ask Worker to repair the same Python renderer. The visual task supplies this board. The top row associates five named states with glyphs. The lower row determines display order. The [text control](../tasks/status-board-text/public/board.txt) gives the same rows in words. Both start with identical code and tests.

![Two rows of five dark geometric symbols, with the same symbols in a different order on the lower row](../tasks/status-board-visual/public/board.png)

Use the usual [host preparation](operations.md#select-a-host-profile) and the `muse-glimmer-15-int4-b13494-32k-high-dflash7` target and draft. For the visual task, place the [pinned Glimmer projector](../configs/projectors.json) alongside the target weights. In the Lab dev shell, build the isolated reader and run each arm with a fresh output directory.

```sh
mkdir -p .cache
nix build .#ladder-image-decoder --out-link .cache/ladder-image-decoder
python scripts/lab.py ladder status-board-visual --seeds 43101 43102 43103 \
  --output "$LOCAL_HARNESS_ROOT/runs/board-visual-example"
python scripts/lab.py ladder status-board-text --seeds 43101 43102 43103 \
  --output "$LOCAL_HARNESS_ROOT/runs/board-text-example"
```

The text arm needs neither the reader nor the projector. Only the visual protocol enables `view_image`. Its warmup includes the tool definition and public brief. Worker must request the image. The reader passes file bytes to a separate networkless Bubblewrap process with a read-only Python and Pillow closure, no workspace mount, a 512 MiB address-space cap and a five-second timeout. The [same PNG rules as Harbor](../examples/harbor-terminus/vision.md#what-reaches-the-model) apply. In Observatory, expand an **IMAGE** card for the historical preview. Check the following **MODEL** card for the actual attachment. Keep the snapshot directory and raw traces private.

Two independent blind readers derived the same order. Both sealed solutions passed. The unchanged starter and a solution tailored to the public tests failed both graders. The external grader checks six selections with opaque labels, including repeated entries, and compares results outside the candidate process.

| Glimmer 1.5 | Accepted | Median ready-to-verified | Successful views | Requests carrying pixels |
| --- | ---: | ---: | ---: | ---: |
| PNG | 3 of 3 | 13.65 s | 3 | 11 of 17 |
| Text | 3 of 3 | 9.93 s | 0 | 0 of 14 |

The ladder and Harbor readers produced byte-identical normalized PNGs for this board. The [receipts](../results/status-board-431.json) cover one design, three paired seeds and separate servers for the two arms. A red/blue reversal control passed before scoring. All first requests reused all but one to three prompt tokens. All 31 measured prompt counts agreed with backend usage. The server logged one 198-token image decode per visual trial, even though each view stayed attached for several turns. The arms generated different code and checks, so the time gap includes differences in work. Treat the 60 s ceilings as development allowances. These observations establish a working path on this example. They do not measure general visual reasoning or isolate the cost of vision.

## Trace the switchyard

A route starts at one of six stations. Red and blue commands each follow one outgoing arrow. A traveler can undo a move or discard the route history. Since several arrows lead to the same station, finding an incoming arrow is insufficient to undo a move. Worker must remember which way it came.

[![Two directed graphs on six stations. The red and blue panels each define one outgoing arrow per station.](../tasks/switchyard-visual/public/routes.png)](../tasks/switchyard-visual/public/task.md)

The [text control](../tasks/switchyard-text/public/routes.txt) replaces the diagram with a table. The public cases reveal only the two moves from A. The [external grader](../harness_lab/task_graders/switchyard.py) checks all 12 one-step traces separately, then runs six history cases and six longer mixed routes. Check the one-step results before interpreting failures on long routes. A single wrong destination can spoil several traces.

After the [same reader and model setup](#read-a-status-board), run either arm with a new output directory.

```sh
python scripts/lab.py ladder switchyard-visual --seeds 43111 43112 43113 \
  --output "$LOCAL_HARNESS_ROOT/runs/switchyard-visual-example"
python scripts/lab.py ladder switchyard-text --seeds 43111 43112 43113 \
  --output "$LOCAL_HARNESS_ROOT/runs/switchyard-text-example"
```

[Compare the five local recipes](studies/switchyard.md) · [Trial receipts](../results/switchyard-vision.json)

## Compare a rung with Delegate

From a full checkout, compare a rung or a named server profile using only Python and the checked-in files.

```sh
python3 -S scripts/lab.py compare-recipes --task frame-decoder-focused
python3 -S scripts/lab.py compare-recipes --task sqlite-migrations-core-guided-v8
python3 -S scripts/lab.py compare-recipes --profile swift-inkling-iq4nl-b13171-32k-dspark-n7
```

An exact server match requires the same weights, backend, sampling and server record including protocol-dependent launch arguments. Frame matches `apprentice-glimmer15-32k-medium-dflash7-v1`. The Swift server in the last command has two Delegate matches. The v2 recipe enables duplicate-read suppression. The [v3 recipe](delegate-preparation.md#if-the-job-stalls) also streams reasoning and keeps the server awake for cancellation accounting. It appears separately because that changes the launch arguments. SQLite has no exact match. The delegated DaisyRose recipes use a different backend and omit the ladder’s depth-two MTP flags. Entries with a shared profile name or target artifact ID appear separately when their records differ.

A rung includes its protocol. For a pilot, add `--protocol NAME` to `--profile` to compare policy too. Read changes from source to Delegate at the source budget. Registration sets new clocks, omits ladder warmup and uses the assignment’s own checks. Choose an explicit [recipe ID and budget](delegate-preparation.md#preparing-the-assignment). Delegate accepts 30 to 600 seconds, so the two-branch Git ceiling cannot transfer.

The command checks the hashes of the recipe’s server file, protocol and runtime freeze. A complete comparison exits successfully even with zero matches. Unresolved inputs give a nonzero exit. The command never registers a job, opens weights or tests host readiness.

## Inspect the initial request offline

From a checkout with [setup](operations.md) complete, print the public messages and tools without loading weights, opening a server or running candidate code. This also works for a challenger outside the selected ladder recipes.

```sh
.venv/bin/python scripts/lab.py prefix contract-codec-a \
  --profile muse-glimmer-15-int4-b13494-32k-medium-dflash7 \
  --protocol ceiling-codec-ink-45-v1 --seed 42701
```

For timing runs, `ladder` and `pilot --warm-current-prefix` build that request from the campaign snapshot. A batch warms once before the first seed. Every scored first prompt must match the rendered warmup, even if a later seed gets fewer cache hits. Use `pilot --prefix-warmup-request FILE` for a deliberately fixed request. The launcher saves the validated bytes as `inputs/fixed-prefix.json`. Changes to the task ceiling, instructions or tools can invalidate a saved request. Warmup measures a repeated public task, so report setup and first-use latency separately.

## Preview and run a rung

Run `python3 -S scripts/lab.py ladder --list-tasks` to see which tasks have a selected recipe. For all live fixtures, including diagnostics and reserved tasks, use `python3 -S scripts/lab.py pilot --list-tasks`.

To preview a rung, set the [storage root and GPU host profile](operations.md#select-a-host-profile). The profile determines which guards appear in the command. You can inspect the plan before installing the runtime or accessing a GPU.

```sh
python3 -S scripts/lab.py ladder frame-decoder-focused --seeds 23301 23302 \
  --output "$LOCAL_HARNESS_ROOT/runs/frame-local-001" --dry-run
```

The preview shows paths under the future campaign’s `inputs/scripts/`. It creates no files. Before launching, finish setup and operator preflight in the dev shell. Check that the selected model fits and its backend and weights are available. Then omit `--dry-run` and use a fresh output directory for each campaign.

## Why independent review matters

On SQLite, three implementations passed the original canonical checks but treated an uppercase ledger name as missing. SQLite resolves both spellings to the same table. The working protocol exercises both. On Git, a later verifier found that four of five previously accepted artifacts failed a stronger exception check. Keep the verifier version with any claim about reliability. [SQLite replay](../results/sqlite-ledger-case-140.json) · [Git replay](../examples/checking-backport-verifier/README.md)

## Which fixtures are live?

The pilot and fixture checker discover the same `tasks/*/task.json` files. An explicit pilot selection also checks the split and protocol. The ladder is the smaller set with a chosen recipe. A reserved task, a negative control or a useful diagnostic can stay live without being a rung. For instance, v12 is the Event selection and [v13](../examples/checking-event-verifier/README.md) exercises more demanding resource cleanup.

The campaign records each selected fixture once in `inputs/tasks/`, including private checks. Each trial takes its own snapshot from that copy. Worker starts from the public tree only. Never give a Worker the outer snapshot.

For a `release-channel` campaign with a named protocol other than `mvp`, `inputs/configs/` holds the agent settings, Python test library catalog, selected protocol and one server profile. The campaign and trial digests cover that selection. Beside `inputs.json`, `config-source.json` records the names and the original server file and catalog digests. An unrelated profile edit changes this provenance while leaving the execution inputs stable. Other tasks, mixed batches and `mvp` still copy the full catalog. Delegate retains its own recipe freeze.

Use the checkout for discovery and `compare-recipes`. To compare with an earlier run, compare the decoded profile and protocol, including sampling and launch settings. The [paired capture check](../results/config-freeze-468.json) preserved both first requests even though the server file was reserialized and the snapshot digests changed. Historical readers can still look up the selected key in `servers.json`.

Keep the checkout stable until the launcher writes `command.json`. The service wrappers, server, warmup and later trials use the captured scripts and modules. The server checks `inputs.json` at startup and rechecks the captured files before warmup and each trial. Its summary records `campaign_inputs_sha256`. A changed campaign copy stops dispatch. The checks detect accidental drift between steps. They cannot protect against a writer racing execution.

Keep the installed `.venv`, model store, backend and host tools available throughout the run. These remain external. A separate sealed continuation explicitly selects its own historical fixture and budget. Older campaign records retain their original launch paths.

**Retiring a generation.** Check the registry, launchers, protocol and grader dispatch, CI, public examples and historical replays before removing a fixture. Keep a Git pin for inactive versions. A parallel archive would leave duplicate trees in every checkout, and hiding names in the CLI alone would still leave them in other directory scans. Never remap a retired ID to a successor. When only private observations change, keep the public task ID, increment the fixture and evaluator revisions and record a fresh verdict separately.

| Family | Keep live | Recover from Git |
| --- | --- | --- |
| [Event audit](../results/campaign-fixtures-438.json) | Guided v12 for the ladder and v13 for diagnostics | [Original, guided and guided v2–v11](https://github.com/othercriteria/harness-lab/tree/948e11085c1eb41c301559179d3e5e4664c4d2b4/tasks) |
| [SQLite audit](../results/sqlite-fixture-retirement.json) | The reserved original and core-guided v8 for the ladder | [v2–v5, v5-guided, core-guided and core-guided v2–v7](https://github.com/othercriteria/harness-lab/tree/82a33d816527a219f362fbaee45dd018451473d5/tasks) |
| [Build-flow audit](../results/build-flow-placement-retirement.json) | Original, artifacts, core, engine v2 and persistence v2 | [Engine and persistence v1](https://github.com/othercriteria/harness-lab/tree/fea1ead10dda81fac65ac44913ccf2a383919df4/tasks) |
| [Placement audit](../results/build-flow-placement-retirement.json) | Both capacity v2 tasks, with outer adjudication | [Capacity A and B v1](https://github.com/othercriteria/harness-lab/tree/fea1ead10dda81fac65ac44913ccf2a383919df4/tasks) |

Build-flow variants differ in what the Worker must implement. The original checks step fingerprints. The artifacts task adds generated inputs and output verification. To narrow the task, choose [core](../tasks/build-flow-core/public/task.md) for planning and execution, [engine v2](../tasks/build-flow-engine-v2/public/task.md) to include CLI integration, or [persistence v2](../tasks/build-flow-persistence-v2/public/task.md) to include state validation and storage. The last two supply different modules.

Use the family’s pin to resolve historical ancestry fields in task metadata. To inspect Event v10 in a full clone or preview the old catalog in a separate directory, run

```sh
pin=948e11085c1eb41c301559179d3e5e4664c4d2b4
git show "$pin:tasks/event-import-guided-v10/public/task.md"
git worktree add --detach ../lab-event-history "$pin"
(cd ../lab-event-history && python3 -BS scripts/lab.py pilot --list-tasks)
```

For an exact evaluation, verify the digests of the run’s frozen inputs, grader, protocol and submission. A task ID can span several evaluator revisions. For example, the [Tinfield trials](../results/tinfield-role-001.json) on SQLite v4 used revision 2 with 19 private tests. The Git pin contains revision 3 with an additional rollback test. The public inputs match.

## Where grading code belongs

A task grader defines what a correct answer looks like for a particular task or family. Place trusted Python code that makes those decisions in `harness_lab/task_graders/`. For example, the release-channel grader compares values returned by the candidate, and the two tabreport graders check CLI output. Keep the brief, starter files, private cases and reference implementation with their task under `tasks/`.

Shared verification code handles how to obtain and record evidence. The delegated verifier can seal a submission and run a supplied check plan without knowing the task's domain. The behavioral dispatcher selects the checks for each task variant and records their results. [Delegated verifier](../harness_lab/verification/delegated.py) · [Behavioral dispatcher](../harness_lab/verification/behavioral.py)

Trace the task dispatcher and imports before retiring a versioned grader. For example, the [SQLite grader](../harness_lab/task_graders/sqlite_migrations.py) still needs the CLI checks shared with earlier tasks. Its single entry point runs those checks and then observes how `apply()` handles invalid containers. The v8 ladder protocol adds the [ledger spelling check](../harness_lab/task_graders/sqlite_ledger_case.py).

The trusted runner selects the grader. Include packaged modules in [the runtime list](../harness_lab/runtime-files.txt), including probes loaded by filename. Delegated jobs omit ladder graders. [Development guide](development.md#maintaining-a-frozen-worker-package)

### Task graders

For `release-channel`, `tabreport-maintenance` and `tabreport-diff`, the [operator mapping](../harness_lab/runtime/sources.py) selects one grader module per task. The two Tabreport tasks share the behavioral runner and the grader package initializer. Each has its own CLI checks and private acceptance suite. Release-channel uses its own Node probe and private cases. Each visual pair shares a grader across its PNG and text arms. The board and switchyard graders use the same observation comparator. The campaign takes the union of selected modules. A trial only needs its own selection. Any selection containing an unmapped task keeps the full grader inventory.

The [pilot replays](../results/grader-freezes-112.json) matched both successful and failing submissions. Single-task snapshots went from 20 grader files to 2, saving about 2% of total bytes. The main benefit is that editing an unrelated grader leaves the snapshot digest alone. Before extending the mapping, check dependencies loaded by filename, run `python3 -BS -m unittest tests.test_grader_freeze` and replay passing and failing work from the copied runtime.
