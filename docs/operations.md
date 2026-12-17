# Operating the Lab

## Environment

For the CPU walkthrough, start in the repository root with Linux, Git and Python 3.13. No model download, private storage or GPU is needed. [Reader walkthrough](../examples/reviewing-worker-output/README.md)

For developer tooling on x86-64 Linux, enter the pinned shell with `nix develop`. The flake supplies Git, Python, Node and the pinned quality tools. Live inference also needs local model weights and a compatible inference backend. Live recipes use a Linux user service manager with delegated cgroup v2 memory control and Bubblewrap. The host profile selects which other GPU workloads the operator manages. Verify the backend, service bindings and isolation on a new host before dispatch. [Host checks](../scripts/lab.py) · [Sandbox boundary](isolation.md)

### Choose the operator directories

Set both variables before entering the dev shell. Use dedicated absolute paths on storage provisioned for the experiment. For example, on a second workstation:

```sh
export LOCAL_HARNESS_ROOT=/srv/harness-lab
export BIG_MODELS_ROOT=/srv/model-store
nix develop
python scripts/lab.py setup
python scripts/lab.py doctor --probe-write
```

- `LOCAL_HARNESS_ROOT` holds runs, session restoration records, delegated packages and jobs, verification receipts and the uv cache. Observatory reads `runs/` here. Setup checks the backing mount and creates `runs/`, `sessions/` and `cache/uv/`.
- `BIG_MODELS_ROOT` must exist and allow the operator to open or create `gpu-experiment.lock`. Put each pinned file at `$BIG_MODELS_ROOT/models/<artifact.id>/<revision>/<file.path>`, including the draft when the recipe declares one. The launcher verifies each file against its recorded size and digest. All launchers sharing a GPU must use the same physical lock file and experiment store so they also see outstanding jobs and restoration records.
- The original defaults are `/bulk/dlk/local-harness` and `/bulk/dlk/big-local-models`, respectively. The original experiment directory retains its `slowdisk/bulk` mount check. With the original model-store default, profiles that historically placed weights in `/bulk/dlk/local-harness/models` still find them there. An alternate model store consolidates both layouts.

### Select a host profile

A fresh checkout can prepare packages, replay traces and run the CPU doctor with the host profile unset. Before probing or launching live GPU work, export the profile alongside the two storage roots, for example `export LOCAL_HARNESS_HOST_PROFILE=dedicated`. On the reference workstation, set `LOCAL_HARNESS_HOST_PROFILE=skaia` in the operator launcher or export it in the calling shell. Worker sees its usual isolated workspace.

| Profile | Intended host | What the operator can exercise |
| --- | --- | --- |
| `cpu` | Linux checkout without a GPU | Prepare a package, replay a trace, or run the CPU doctor. GPU session and campaign entry points refuse dispatch. |
| `dedicated` | One NVIDIA GPU available for exclusive compute | Check device and compute clients, take the shared lease, and run the memory supervisor, Worker and independent evaluator. The Lab manages zero background services. |
| `skaia` | The reference workstation | Gate the configured voice and background workloads for the session. The campaign verifies Ollama residency and restores it when needed. |

For a CPU demonstration, follow [the package preparation walkthrough](receiving-repository.md#try-the-path-on-cpu) or run `python3 -S examples/replaying-worker-trace/replay.py`. On a dedicated GPU host, provision a writable model root, run setup, then `python scripts/lab.py session probe`. An existing compute client or inference server blocks admission. Other schedulers can start work after a probe; reserve the device with its operator. The Lab also checks for conflicts during inference. A failed inspection or a missing Skaia helper never selects the dedicated profile automatically.

The dedicated native backend launcher requires Linux seccomp filters and enabled Landlock TCP support (ABI 4 or later) on native x86-64 or arm64. Run `python3 -BS -m unittest -v tests.test_backend_tcp` to check this on your operator host. A skip means the live restriction still needs verification there. Policy installation failures appear in the experiment’s `server.log`. [Dedicated job and host controls](dedicated-worker-authority.md)

The `gemma4-12b-b12966-16k` profile requires 36 GiB of available host RAM at admission. It uses the flake backend built by `nix build .#inkling-llama-server`. Stage the pinned Gemma Q4_K_M file in the model-store layout above. Invoke `python scripts/lab.py registry verify --profile gemma4-12b-b12966-16k` to hash it. A single standalone trial runs with:

```sh
python scripts/lab.py pilot --profile gemma4-12b-b12966-16k --protocol mvp \
  --tasks config-overlay --output "$LOCAL_HARNESS_ROOT/runs/first-gemma-smoke"
```

This recipe is available for lifecycle checks. Qualify model performance separately on the tasks you plan to delegate.

For a delegated job select `apprentice-gemma4-12b-16k-v1` and follow the [session open, submit and close procedure](receiving-repository.md#dispatch-on-a-configured-workstation). Keep the storage roots and physical GPU lease consistent across launchers. A dedicated session records an empty service plan. Its job still requires independent evidence of supervisor, server, client and sandbox cleanup. Closing a session uses its saved profile; historical plans use the Skaia rules.

## Publishing a workload campaign

Publish a workload receipt alongside the outer campaign’s `command.json` to follow a queue across independent runs. Observatory shows per-task quotas, remaining deficits, review times and links to the original attempts. The worked example includes both a retrospective replay and live dispatch-to-verdict clocks. [Receipt format and examples](../examples/whole-workload/README.md#observe-a-workload-campaign)

## Publishing an unscored inference replay

For a campaign that measures inference without executing returned tools, set `classification` to `diagnostic_replay` in `command.json` and include a short `command` description. Observatory recognizes that record before a result exists. An optional `experiment/profile.json` can identify the common `artifact.name` and `context_capacity_tokens`. Keep settings that vary across arms in each arm’s receipt.

Publish measurement updates atomically to `experiment/summary.json` as arms finish if readers need live timings. The placement replays use `blocks`, each with a `label`, `calls`, and an explicit `complete` or `prospective_skip` outcome. The UI shows the recorded timings and any skip reason. With a final-only writer, measurements first appear at closure. The campaign wrapper exit and restoration receipt remain separate from the measurements.


## Guarding the outer session on a Linux workstation

Start a new interactive session with `./lab codex`, or resume one with `./lab codex resume`. The launcher puts the installed Codex CLI and its inherited shell processes in a user systemd scope with a 32 GiB aggregate RAM ceiling and zero swap allowance. Codex receives its ordinary arguments, terminal, environment and working directory. Separately managed jobs such as Docker containers and inference services need their own limits. Both launchers check the kernel settings before running their payload and require a user manager with delegated cgroup v2 memory control.

Run ad hoc host searches, tokenization utilities and trace diagnostics with `./lab diagnose`. It accepts trusted Bash from standard input, prints the owned unit name, and streams output and the exit status back to the caller. Quote the heredoc delimiter so expansions take place inside the guard. For example, this checks which executable the current development shell selected.

```sh
./lab diagnose <<'SH'
command -v llama-server
SH
```

For Nix tools and headers, start with the dependency path in the recipe or launch receipt, the package output link, or the closure of that specific output. A store-wide shell glob expands before the first pipeline command starts. Piping its result into `head` cannot bound the expansion.

Diagnostics have a 512 MiB ceiling shared by the shell and its children, zero swap and a 60-second deadline. Use `--memory-mib` or `--seconds` to lower those ceilings. A group OOM, timeout, or explicit `systemctl --user stop UNIT` stops the entire diagnostic. For incident cleanup, verify the owning unit is inactive and its cgroup is empty or gone before declaring closure. Checking a single PID missed a parent shell which continued to a second expansion in the original incident. These are outer operator commands. Model-generated code belongs in the usual disposable sandbox and independent verifier.

On a systemd workstation, `LAB_TEST_HOST_GUARD=1 python -S -m unittest tests.test_guarded_host` exercises an actual group OOM, cancellation, timeout, and normal exit. The OOM test requests at most 64 MiB.

## Importing shared Python code

Import shared modules by their package names, such as `harness_lab.bounded_diff` and `harness_lab.observatory.diff`. This works from the repository root and when launching a script by filename with `python -S` from another directory. For filename launches, Python searches the script’s directory first. A single bootstrap there loads the sibling package. [Filename bootstrap](../scripts/harness_lab.py)

Capital `-S` skips Python’s automatic `site` initialization. The receiver uses it to exercise preparation and replay with the standard library and the checked-out Lab sources. For example, try `python3 -S scripts/delegate_job.py prepare --help` before installing any dependencies. Actual Worker execution uses the locked virtual environment. The execution boundary for submitted code is the sandbox. [Python startup options](https://docs.python.org/3.13/using/cmdline.html#cmdoption-S) · [Receiver checkout](receiver-checkout.md)

Use `./lab --help` in a configured checkout to discover operator commands. For example, `./lab observe --help` includes the Harbor source options, `./lab registry --help` lists the weight and timing commands, and `./lab results --help` describes campaign summaries. The receiving guide uses filename entry points so it also works from outside the Lab checkout. [Receiving guide](receiving-repository.md)

Run package tools from the Lab root with `python -m`. The dispatch replay is `harness_lab.inference.backtest_dispatch`, the residency analysis is `harness_lab.inference.residency`, and reviewed application is `harness_lab.delegation.apply`. Each accepts `--help`. The scripts directory also holds the issue exporter, the developer checks, and launchers used by frozen campaigns. The outer evaluator copies its standalone Git object reader from `harness_lab.verification` into the isolated grade environment. [Git verifier](../harness_lab/verification/git.py)

Worker registration takes its Python modules from the runtime file list, omitting ladder graders. It takes its filename launchers from a separate list covering the job process, campaign, both GPU host profiles, inference, optional prefix warm-up, and the trial itself. When a delegated job starts a subprocess by filename, add that script to the entry-point list and exercise it from the frozen package. A standalone ladder campaign still captures the full scripts directory. [Runtime file list](../harness_lab/runtime-files.txt) · [Delegated entry points](../harness_lab/delegated-entrypoints.txt)

Each package receipt records the hashes of the files actually copied. Later verification uses that receipt, so an older package can still be checked with its original set of files. The sandbox mounts the individual Worker payload from the frozen package. [Package registration and verification](../harness_lab/delegation/package.py)

## Inkling 2 Mini on the reference workstation

The optional `inkling-llama-server` flake package installs upstream llama.cpp b12966 and its CUDA 12.8 backend on x86-64 Linux. We used the text-only fixed-loop IQ4_NL model. Build the server and fetch the pinned file into the directory that the workstation profile verifies. Run the download in the outer operator shell. The weights are public.

```sh
nix build .#inkling-llama-server --out-link /bulk/dlk/local-harness/inkling-llama-server
revision=e8a2cecf0e78914f07cc27b9be711a9b2c7561d9
HF_HOME=/bulk/dlk/local-harness/cache/huggingface hf download \
  ggml-org/Inkling-2-Mini-GGUF Inkling-2-Mini-IQ4_NL.gguf \
  --revision "$revision" --local-dir "/bulk/dlk/local-harness/models/inkling2-mini-iq4nl/$revision"
```

After the usual GPU session preflight, run one development attempt with a fresh output directory. The launcher checks the weights and backend digest. This invocation measures a ready model with a cold task prefix. The historical evidence-reader trials used a verified warm prefix. [Smoke results](../results/inkling-mini-worker-smoke-080.json)

```sh
.venv/bin/python scripts/launch_pilot.py \
  --profile inkling2-mini-b12966-32k-q8kv-fit1536 --protocol inkling-worker-240-v1 \
  --tasks git-config-backport-smoke-basic --seeds 19550 \
  --output /bulk/dlk/local-harness/runs/inkling-public-git-example-001
```

On the reference RTX 4090, IQ4_NL on b12966 took less time than the established Qwen3.8-27B recipe on all five paired ladder attempts. Both models passed the independent checks and submitted cleanly. Times below start with a ready model and include verification. Each column lists the same seeds in the same order.

| Development task | Seeds | Inkling | Qwen |
| --- | --- | --- | --- |
| Git backport smoke | 19603, 19604 | 25.7 s, 34.4 s | 39.3 s, 39.0 s |
| Frame Decoder | 19603, 19604 | 33.4 s, 40.7 s | 48.9 s, 66.5 s |
| SQLite migrations | 19603 | 127.3 s | 305.4 s |

Harbor gave a different ordering on the Coq proof. Qwen took 28.7 s of agent time and Inkling took 67.8 s. Both submitted proofs passed the four upstream tests and an independent kernel check. Both scored zero on asynchronous cancellation, where an extra cancellation interrupted the tasks' cleanup. These are single attempts on two previously studied Terminal-Bench 2.1 tasks. Use both models on subsequent Harbor panels. Qwen remains the general Worker default. Try the registered Inkling recipe on bounded maintenance assignments and retain the original patch, independent review and any repairs. [Qualification results, configurations and timing definitions](../results/inkling-mini-qualification-001.json)

For a long input, Inkling fit a 196,608-token slot with Q4 KV and all 49 layers, the token embeddings and model state on the GPU. It returned three keys in order from 188,718 prompt tokens in 274 s, with 801 MiB free at the lowest sample. A 262,144-token slot exhausted device memory during startup. At 131,072 tokens with Q8 KV, Inkling found the keys in its reasoning and exhausted a 160-token output allowance before answering. Qwen also answered correctly at 131,072 tokens with Q4 KV and its speculative draft removed. The long-input experiments disabled host prompt caching and context checkpoints. The normal 32k recipes retain more headroom for multi-turn work. [Context settings and measured buffers](../results/inkling-mini-qualification-001.json) · [Trigger and budget for a default-model comparison](https://github.com/othercriteria/harness-lab/issues/87)

On Footsteps #184, Inkling recovered the correct guest-board projection at 32k and 64k. Both attempts left the requested regression and handoff unfinished. The Maintainer supplied the missing regression for the first PR. Qwen submitted its own regression, although its blinded reader misread the correct board. Footsteps received both alternatives. On #28, both 32k models reached the 64-request limit with empty diffs while investigating persistent-seat recovery. The unchanged upstream suite passed and the independent polling check failed. These cases separate a fast ladder result, a usable partial edit and a complete external assignment. [Five transfer attempts](../results/footsteps-inkling-qwen-transfer-001.json) · [Inkling contribution and repairs](https://github.com/othercriteria/footsteps/pull/226) · [Qwen alternative](https://github.com/othercriteria/footsteps/pull/227)

For new Qwen and Inkling 32k delegate assignments, select a 128-request recipe and set the task and verification clocks for the work. On the broad Footsteps transport task, Inkling used 111 requests and eight resets without saving an edit. On the polling-only variant its first edit came on request 82. Its five new tests passed against the session helper, while the CLI caught the helper’s final error and continued polling. Exercise the actual caller during acceptance. [Recipe selection](delegate-preparation.md#preparing-the-assignment) · [Request-cap and task-scope trials](../results/worker-long-request-replay-001.json)

### Optional DSpark decoding

For Harbor, select `--profile inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512`. For a delegate job, select `apprentice-inkling-iq4nl-32k-dspark2-ub512-128req-v2`. The target verifies up to two proposed tokens from a Q8_0 DSpark draft and processes prompts with a physical microbatch of 512. The delegate recipe reuses Inkling’s 128-request protocol.

On the RTX 4090, eight requests with fixed 512-token completions took 40.5 and 41.6 s across two launches. The two baseline launches took 60.3 and 60.0 s. DSpark raised decoding from 99–100 to 137–140 tokens/s with the wider microbatch. Widening the microbatch alone raised cold prefill from about 1,905 to 3,367 tokens/s. Immediate repeats evaluated only four prompt tokens. All 49 target layers and four draft layers fit on the GPU, with 1,123 MiB free at the lowest sample for the combined recipe. [Per-block timings, draft acceptance and pinned artifacts](../results/inkling-throughput-124.json)

On one warm `constraints-scheduling` attempt per profile, both Workers submitted in six requests and passed all three upstream tests. The combined profile took 34.9 s of agent time and 68.5 s for the full trial. The baseline took 57.8 and 91.3 s. Measured decoding rose from 99.6 to 137.6 tokens/s, and the accelerated Worker generated 4,343 tokens compared with 5,207 for the baseline. Both found the earliest meeting and preserved the input calendars. An independent audit found LF line endings in both exports and a missing `DTSTAMP` in the accelerated export. [Matched task clocks, token counts and calendar checks](../results/inkling-throughput-124.json)

To provision the draft on the reference workstation, run the following in the outer operator shell. The launcher verifies the target and draft independently.

```sh
revision=8078d149286eec7193795413b9e0643da6d11fa1
HF_HOME=/bulk/dlk/local-harness/cache/huggingface hf download \
  unsloth/Inkling-2-Mini-GGUF dspark-Inkling-2-Mini-Q8_0.gguf \
  --revision "$revision" --local-dir "/bulk/dlk/local-harness/models/inkling2-mini-dspark-q8/$revision"
```

## Delegated work (MVP)

The preparation example reconstructs a complete historical assignment offline. The portable spec identifies the starter files, allowed edits, structural check, budgets and historical recipe. The included registries resolve profile and protocol inputs relative to the project and verify their original content hashes. The launch arguments still identify hardware, weights and backend paths on the measured workstation. Registration and dispatch check the frozen Python dependency digests against the checkout’s selected virtual environment. New packages select the GPT-OSS external chat template only for recipes that use it. Lab-owned dependency paths follow the experiment root. Nix store paths and dependency digests remain pinned. A host with different inputs needs a new verified freeze. On a port, document a new recipe identity for changed model or configuration bytes. [Preparing a package](../examples/preparing-worker-package/README.md) · [Delegate recipes](../configs/delegate-recipes-v1.json) · [Review and application](delegation-artifacts.md)

A live operator schedules one GPU workload at a time and checks active requests. On Skaia, record the session-entry state of `gpu-voice` and `ollama-background` and verify restoration on exit. The Worker gets only the selected workspace; the verifier gets its own isolated execution. The Maintainer separately reviews the patch and its handoff. [Preparing an assignment](delegate-preparation.md) · [Evidence and review](handoff-receipts.md)

A live rehearsal on the reference RTX 4090 used a clean public clone and a fresh virtual environment installed from its lockfile. The Worker corrected the walkthrough’s landing-commit link. The independent evaluator checked the entire edited file, and the Maintainer verified the public destination before applying the patch. Worker time was 34.5 seconds and dispatch through cleanup was 55.9 seconds. The run used the workstation’s existing model store, inference backend and service controls. [Rehearsal receipt](../results/public-worker-rehearsal-001.json)

### Ask Worker to review a proposed change

The Maintainer can give Worker a frozen diff, the relevant callers and the public contract as a normal delegated assignment. Include the consuming code when the change affects a value another component reads. Record the source revision and the exact files in the packet so the Maintainer can reproduce a finding against the same revision.

Allow one new file, `review.json`. Ask for a source location, triggering input, expected and observed behavior, and a check that would distinguish them. An empty findings list is valid. Keep the maximum number of findings small so each one can be checked. Worker needs only its ordinary isolated workspace. The Maintainer owns the GitHub review and merge decision.

The package verifier can check the file shape. Before acting on a finding, follow the cited path through the code or reproduce the behavior in an isolated check. Record confirmed findings, false alarms and known misses independently of the job's clean finish. Report anytime a limited packet leaves the question unresolved.

In a matched review of two actual revisions, Qwen found the incorrect Observatory display in the original and returned zero findings on the fixed reader. Its second illustrative number needed correction. In a separate prospective review of a reproduction guide, Worker reached its deadline after 20 model requests and submitted no review file. A missing file carries no recommendation. [Reviewed packets, independent controls and outcomes](../results/worker-advisory-review-132.json)

### Attribution for landed Worker contributions

For new contributions, put the model and the part it wrote in the landing commit and PR. This also applies when a hosted agent writes the change directly. The [model credit guide](model-credit.md) gives examples, receipt fields and the squash-merge check.

For Worker, keep the six delegation trailers alongside the model credit. Use the registered recipe ID and a review receipt accessible from the receiving repository. For example, a message can end with this block.

```text
Model-Author: <target model and variant> | <landed contribution>
Delegate-Job: <job ID>
Delegate-Package: <frozen package ID>
Delegate-Recipe: <recipe ID>
Delegate-Review: <versioned receipt path or permalink>
Delegate-Completion: clean
Delegate-Repairs: none
```

Use `clean` when Worker completed its handoff. If it timed out with useful edits on disk, record `incomplete (timeout)` and say which edits the Maintainer recovered and accepted. Replace `none` with a short description when the Maintainer repairs the submission. Preserve the original artifact and record the independent checks separately from Worker's claims. A withheld reference solution belongs in the review history. If its code ships, credit its author for that code.

- **Accepted as submitted.** Worker supplied the checkpoint eligibility predicate and 14 tests. The Maintainer verified the helper in isolation and checked that implementations that always allowed or always denied finalization failed the controls. Caller integration was separate Maintainer work. [Landing commit](https://github.com/othercriteria/harness-lab/commit/1410543b7ca025d219d6d9400272a64d9ca01d0f) · [Receipt](../results/checkpoint-finalization-worker-landing-001.json)
- **Accepted with repairs.** Worker supplied the residency estimator's adjacency and pricing tests. The Maintainer corrected inconsistent timings, consolidated duplicate cases, expanded boundary and batch coverage, and registered the reviewed suite in portable CI. The original tests caught eight faulty implementations. The landed suite caught nine. [Landing commit](https://github.com/othercriteria/harness-lab/commit/967265eeaf33f72fa0f7501fd7ba007bfa66e5e5) · [Receipt](../results/worker-residency-accounting-tests-001.json)

### Integrate through a pull request

Give each independently reviewable change its own branch and worktree. For example, run `git fetch origin` and `git worktree add -b fix-viewer ../lab-fix-viewer origin/main`, then edit, check and commit in `../lab-fix-viewer`. This lets CPU checks and documentation review proceed while another worktree owns a GPU experiment. For Worker landings, verify the frozen inputs before applying the patch and carry the review receipt, contribution scopes and trailers above into the landing commit and PR.

Push the topic branch and open a PR against `main`. The Maintainer can review and merge their own PR once its branch is current and the GitHub Actions job `Portable checks` passes. If another PR lands first, merge the latest `origin/main` into the topic, resolve any conflicts, push and wait for the new check. For a failed check, inspect the failing step, reproduce it locally and push the fix. Rerun a transient infrastructure failure on the same revision. A regression discovered after merge goes through a revert PR with the same check.

The `Reviewed integration on main` ruleset covers `refs/heads/main`, requires a PR with zero required approvals and an up-to-date `Portable checks` result from GitHub Actions (app ID `15368`), and blocks deletion and non-fast-forward updates. It has no bypass actors. If the rule itself prevents recovery, a repository administrator can record the blocker and rationale in the issue or PR and edit the affected requirement under **Settings → Rules → Rulesets**. Restore any temporary exception, verify the rule on a fresh PR and record the final setting. [Repository ruleset](https://github.com/othercriteria/harness-lab/rules/28769036)

**December 4 pilot.** While a GPU panel ran, CPU review and documentation work overlapped. PR #129 merged 115 seconds after opening. Its portable job began after 6 seconds, ran for 22 seconds and finished 87 seconds before merge. The base was already an ancestor of the topic, the merged tree matched the topic, and the PR recorded no review findings. An earlier direct push of Harbor work (`8d6a376`) ran the same named job in 18 seconds, after the change had reached `main`. These were different changes. The records give no matched estimate of integration overhead, prevented conflicts or review catches. The pilot supports keeping the pre-merge check while parallel work continues. [PR #129](https://github.com/othercriteria/harness-lab/pull/129) · [PR check](https://github.com/othercriteria/harness-lab/actions/runs/47387434976/job/145231443927) · [Direct-push check](https://github.com/othercriteria/harness-lab/actions/runs/45278992816/job/138058151254)

### Retire merged topic branches

GitHub automatically deletes the remote head branch after a pull request merges. Use a new topic branch from current `origin/main` for the next change. Local branches, worktrees and the durable Worker evidence have independent lifetimes. Run `git fetch --prune origin` to refresh local remote-tracking refs.

For an older remote branch, check that it is unprotected, has no open PR and still points at the exact head of a PR merged into `main`. Verify that the head is an ancestor of current `origin/main`. A squash merge can have a different commit ID. In that case, verify that the PR landing is on `origin/main` and compare the complete tree IDs with `git rev-parse '<head>^{tree}' '<landing>^{tree}'`. Matching trees establish that the tracked contents and file modes reached the landing. Preserve ambiguous branches and any tip with subsequent work.

When pruning a verified remote ref, bind the deletion to the checked head SHA. For example, `git push --force-with-lease=refs/heads/TOPIC:CHECKED_SHA origin :refs/heads/TOPIC` rejects a deletion if someone has since moved the tip. Check linked worktrees and uncommitted files separately before retiring a local checkout.

## Stage a Worker submission for review

On the Worker host, give the staging command a closed job ID and a new directory under an existing parent. It verifies the frozen package and the original submission, reconstructs the public files with their execute bits, and prints the package, snapshot and artifact identities and changed paths. This works before an outer review has been written.

```sh
python3 -S scripts/delegate_stage.py "$job_id" ./candidate
```

To replay the version selected by a recorded acceptance decision, pass `--reviewed` and a different destination. For an acceptance with repairs the two trees can differ. Inspect the files as data and run candidate checks in the isolated evaluator. Staging leaves the checkout, review decision and application journal alone.

After applying the reviewed patch, run `python3 -S scripts/delegate_landing.py "$job_id"` to start a landing receipt. The JSON joins the frozen recipe and target files, request seed, recorded times, completion and checks, original artifact digest, accepted review and application journal. Inspect the output before publishing it. Add the receiving checkout's base commit, contribution scopes, verification performed outside the job and any repairs when preparing the credit trailers.

For a narrow post-application receipt, add `--disclosure-preview` to the landing command. Preview it locally before approving a destination. [Fields, recipients and limits](review-disclosure.md#preview-a-disclosure-locally)

## Watch the outer harness

When a local application becomes a receiving PR, [record the checked revision and receiving observation](delegation-artifacts.md#follow-a-delivery-into-the-receiving-repository). Refresh that observation when the recipient acts. Observatory displays the latest recorded observation on the job page.

From a clean clone, `python3 -S scripts/observe.py --example` opens a bundled Worker job with the same timeline and review displays. [Inspect the recorded job](../examples/replaying-worker-trace/README.md#open-the-job-in-observatory)

To end only the active Harbor Worker and still grade the workspace, [inspect and stop the selected attempt](../examples/harbor-terminus/README.md#stop-one-worker-and-let-harbor-grade-it) with `poe harbor-stop`. Use a fresh trial for any retry.

For live or completed Harbor trials, run `./lab observe --harbor /path/to/experiment` and open the printed address. Each experiment root must contain a Harbor `trials/` directory. [Inspect Harbor traces](../examples/harbor-terminus/README.md#follow-a-harbor-trial-in-observatory) To grow a long-running viewer, start it with an operator-owned registry and use `poe harbor-register REGISTRY PANEL` for each addition. [Register panels at the usual address](../examples/harbor-terminus/README.md#watch-additional-panels-at-the-same-address)

On the original workstation, `./lab observe` starts the read-only loopback dashboard. It reads the experiment store, displays timelines and tool calls, and distinguishes a submitted patch from its verified review and application. The portable examples include selected records that can be read without running that service. [Replay a trace](../examples/replaying-worker-trace/README.md)

### Hosted reviewers during a campaign

The outer Maintainer owns the experiment queue, the single GPU lease and session restoration. Keep a standing reviewer for each of the four areas below. They can work on CPU while a trial runs. Reuse each reviewer's thread when a relevant question comes up and rotate assignments through the available concurrency slots.

- **Security and isolation** reviews changes to agent privileges, mounts, tools or artifact transfer, and investigates isolation failures.
- **Efficiency** examines phase timings and representative traces after a panel, or earlier when retries, stalls or resource use change unexpectedly.
- **Issues and backlog** checks open questions against current receipts when planning the next block and at handoff. It identifies duplicates and looks for small Worker assignments with a clear write boundary and an independent acceptance check.
- **External documentation** follows the path from the README to the evidence when a panel or its reproduction steps change. It checks that counts, clocks and limitations in the guide match the recorded attempts.

Record actionable findings with their evidence and next owner in the existing issue or handoff. Reviewers propose GPU work to the Maintainer, who schedules it with the other experiments.

## Portable developer checks

Enter the pinned dev shell with `nix develop` or direnv. On Linux with
Python 3.13, you can also activate a separate virtual environment and run
`python -m pip install -r requirements-dev.txt`. Run these commands from the
repository root. The flake checks its five tool versions against the CI pins.

| Command | What it runs |
| --- | --- |
| `poe lint` | Ruff 0.16.4 with rules E4, E7, E9, F, I and UP on the shared package, all Python files in `scripts/`, selected checkpoint tests, the portable test list and the ATIF replay example. |
| `poe typecheck` | ty on the checkpoint policy, its evidence auditor and the focused policy tests. The live controller also consumes the same parsed policy. |
| `poe test` | The portable Python unittest selection in `tests/portable.py`. |
| `poe check` | Lint, type checking and the portable Python tests. |
| `poe coverage` | The same Python test selection under coverage.py, with statement and branch measurements for `harness_lab/` and `scripts/` and a per-module report. |

CI records covered and total statements and branches in each run summary.
Compare runs with the same test selection and source scope. The report measures
the test process. Standalone example commands, subprocesses, Node rendering,
workstation checks and model runs can exercise additional paths. Inspect
callers and runtime evidence before treating an uncovered path as dead code.

Run `poe --help` to list the tasks. To opt in for a clone, run
`poe install-hooks` in the developer environment. The installed hook needs
`poe`, `ruff` and `ty` on the commit process's PATH. With Nix, commit from the
dev shell or use `nix develop --command git commit` from a plain shell.
Both hooks run their full Poe
selection, including files outside the commit. Pre-commit temporarily stashes
unstaged tracked changes, so it checks the indexed versions. Untracked files
remain visible. Both checks are read-only. Use `pre-commit run --all-files` for
a manual check and `pre-commit uninstall` to remove the hook. Tests, coverage,
historical examples, prose checks and Node rendering run separately in CI.

### Workstation checks

On x86-64 Linux with Nix and direnv, review the checkout’s `.envrc` and allow it
with `direnv allow`. In the project dev shell, run `uv sync --locked` once
to install the runtime needed by full test discovery. If the workstation’s
shared uv cache is unavailable, use `uv sync --locked --cache-dir .cache/uv`.
Then run `./lab check` from the repository root.

The command runs the same maintained lint and type checks as CI, a Ruff pass
for syntax and likely execution errors across `scripts/`, `tasks/` and
`tests/`, and full Python test discovery using the checkout’s virtual
environment. Live cgroup tests require explicit opt-in via
`MEMORY_SCOPE_LIVE_ROOT` and ordinarily appear as skipped. The fixture stage
runs the trusted authored starters and references against their public and
acceptance suites, checks expected test counts and outcomes, and verifies the
fixture bytes remain intact. It names each task requiring isolated evaluation
or outer adjudication. Those tasks have no host validation result. A failed
stage returns a nonzero exit status. To inspect the fixture test counts and
outcomes, run `python scripts/check_fixtures.py --host-eligible --report fixture-report.json`.

For a repository-wide style inventory, run `ruff check scripts tasks tests` and
`ruff format --check scripts tasks tests` separately. Both include historical
source and frozen fixtures with known style differences. Preserve their
recorded bytes when addressing findings.
