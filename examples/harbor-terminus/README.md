# Run Terminus-2 and Worker on Terminal-Bench tasks

Harbor runs Worker and Terminus-2 on selected Terminal-Bench 2.1 tasks using local Qwen and Inkling models. Terminus-2 sends keystrokes to a persistent terminal. Worker uses its usual native tools and a fresh shell for each command. Both agents work in disposable containers. Harbor transfers each submitted artifact into a separate offline verifier and records the upstream reward. [Terminus-2 baseline](https://github.com/othercriteria/harness-lab/issues/78) · [Worker smoke](https://github.com/othercriteria/harness-lab/issues/79)

If you are qualifying a model on your own hardware, choose one supported task relevant to your workload. Start with the setup and CPU controls below. For the scored comparison, give each candidate the same prepared task and verifier, harness, execution budget and warmup conditions. Save both the upstream reward and the trace so you can inspect what the verifier covered. The restoring GPU command in this guide is specific to the reference workstation. Another host needs an operator-owned local endpoint and appropriate GPU lifecycle controls. For a first GPU checkout with the Lab’s dedicated host profile, the [native task ladder](../../docs/ladder.md#choosing-a-recipe-for-your-workstation) has the shorter setup path.

Read the [timing comparison](timing.md) for task-declared limits, warm execution, whole-trial elapsed time and the CPU timeout controls.

The [eigenvalue panel](largest-eigenval.md) checks a speed requirement by timing the unchanged starter against itself and replaying each submission with alternating measurement order.

The [Fibonacci circuit panel](circuit-fibsqrt.md) traces a passing reference circuit’s first missed Fibonacci update to the simulator clock. The [follow-up experiments](worker-decision-probes.md) test whether changing reasoning effort or suggesting code reuse gets a stalled Worker moving again.

The [portfolio optimization panel](portfolio-optimization.md) compares C extensions against the Python baseline and shows how a passing binary can still crash on a small array.

The [distribution search panel](distribution-search.md) compares five solutions with the same KL targets and checks whether each final script regenerates its submitted array.

The [Scheme interpreter panel](scheme.md) asks Worker to write an interpreter capable of running itself and checks what happens with a modified inner program.

The [Worker recovery experiment](worker-recovery.md) compares what happens after a reply limit, a reasoning loop or repeated source inspection.

The [inference batching panel](batching-scheduler.md) tests whether Workers can satisfy a shared shape budget and explains why the definition of padding changes feasibility.

The [WordNet query panel](query-optimize.md) measures ordered output equality and SQL execution time against a reference query.

The [Git merge panel](arc-merge.md) checks both a grid transformation and whether it landed on the requested branch. A [three-harness follow-up](arc-sweep.md) compares the upstream reward, the actual Git history and the claims in each handoff.

The [repeated tool action analysis](repeated-actions.md) follows matching shell exchanges through checkpoints, resumed work and final handoffs across Harbor, ladder and delegated attempts.

The [SQLite recovery panel](sqlite-recovery.md) compares upstream credit with the records supported by the surviving database page.

The [compressor panel](write-compressor.md) compares local recipes on producing a size-limited binary artifact and checking it against a fixed decoder.

The [G-code transcription panel](gcode-to-text.md) compares Inkling across Worker, Terminus-2 and pi, plus Qwen on Worker, against one independently solved Terminal-Bench 2.1 fixture.

For a Harbor package that already declares artifacts and a separate verifier, see the [original-image layout smoke](native-layout.md).

## Set up a task by name

From the Lab dev shell on Linux with Docker Compose, prepare the locked Worker environment once, then give the setup command a bulk directory and one or more task names.

```sh
uv sync --locked
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-coq-smoke"
poe harbor-setup "$HARBOR_SMOKE_ROOT" prove-plus-comm
```

The command installs the pinned Harbor controller in the experiment directory, resolves short names against the pinned Terminal-Bench 2.1 manifest, downloads the packages from Harbor Hub, verifies their content hashes, builds the offline images and runs three CPU controls. Expect reward 1 for the upstream reference, 0 for the unchanged workspace, and 0 plus a verified edit transfer for the scripted Worker. Results live under `trials/`. The reference and tests stay outside the scored agent workspace.

New Lab overlays use a [bounded separate verifier](timing.md#verifier-resources) on local Linux Docker with a readable cgroup v2 hierarchy. Before freezing a new panel, [upgrade a retained preparation](timing.md#upgrade-an-existing-preparation) if it predates those limits. The upgrade reuses the original images and changes the task digest. Use the same derived preparation for every arm. Historical reproduction and the native-layout pilot are separate paths.

The [overlay registry](overlays.toml) lists the supported tasks and the files or directories each submits. For example, `regex-log` transfers one text file, `fix-git` transfers a repository including its branches, and `prove-plus-comm` transfers both a source file and a compiled proof.

To investigate another task from this release, run `poe harbor-setup "$HARBOR_SMOKE_ROOT" TASK --inspect-image`. It verifies the package, pulls the tag named in its manifest and reports the image digest, working directory and upstream artifact declaration. Use `--fetch-only` to inspect the package without pulling its image. Fetch-only also accepts public packages as `org/name@sha256:<digest>`.

For a task using the standard pytest verifier, pin the discovered digest in the registry, select the outputs the verifier needs, and list any extra agent-side packages. Preparation checks the pinned image's work directory against the expected path (default `/app`). Harbor receives the selected paths as trial artifacts. Use a fresh bulk root for each preparation. New preparations get distinct Docker tags, so a rebuild can coexist with earlier images. Use `--controls-only` to repeat the three checks with fresh trial IDs. Tasks with a different verifier command, special setup or a repository-aware transfer probe still need explicit code. Read the upstream verifier wrapper before admitting a new entry.

For tasks declaring pip dependencies, `--stage-wheels` downloads binary wheels at build time and configures offline pip inside the agent image. The default preinstalls those packages. Select the mode before running controls and use the same prepared images for both agents.

We rehearsed the declarative path with a single text file, a Git repository and a numerical result. All 12 CPU controls across four preparations behaved as expected, including branch and commit transfer. For Raman, neither NumPy nor SciPy was importable before the staged installation. With the network disabled, pip installed both into the Worker user's home in 5.4 and 5.6 seconds. The same command took 0.4 seconds with the packages preinstalled. The reference solution's execution was 7.1 seconds with staged wheels and 2.0 seconds with preinstallation. Use staged wheels to include dependency discovery and installation in a future scored task. Use preinstallation to reproduce the earlier Raman panel. These CPU probes measure installation once the packages have been selected. [Preparation and trial receipts](../../results/harbor-regex-overlay-001.json)

For a scored run of a single supported task, append its name after the label in the [restoring GPU command](#run-one-warm-attempt-per-task). This runs Worker then Terminus-2 on the locally prepared images with task-declared timeouts. Size the outer session budgets for both attempts and their verification phases. If a pair stops early, use a fresh session label and append just the outstanding runner after the task name, for example `raman-fitting terminus-2`. Record that the backend was loaded again.

To run Inkling on a single task, append `--profile inkling2-mini-b12966-32k-q8kv-fit1536` after the task name in the final `pair.py` invocation. This runs Worker and Terminus-2 on one resident backend. Insert `worker` or `terminus-2` after the task name to run just that harness. Both warm-up and scored requests use the chosen model. Inkling uses native medium reasoning. The default is Qwen at 32k with a 2,048-token reasoning cap and seed 19550. Use `--seed` for a different seed.

For GPT‑OSS‑120B on the reference workstation, pass `TASK worker --profile gpt-oss120b-low-24k-cpu28-ub512-fit3072` after the session label. Set the outer memory scope to 100 GiB and its minimum available memory to 120 GiB in the launch below. The existing registry entry names the MXFP4 weights, the backend and the local Harmony template that renders Worker’s nested tool arguments. Warmup and scored calls use the same 24,576-token context, native low reasoning effort, 1,024-token allowance per reasoning block and required tool calls. Each warmup records the exact request next to its timing receipt.

### Offline package installation

New offline overlays set `PIP_NO_INDEX=1` and `PIP_DISABLE_PIP_VERSION_CHECK=1` in the solver and verifier environments. Explicit task settings take precedence. The default takes effect after the image build. It leaves wheel paths alone, including `PIP_FIND_LINKS=/opt/wheels` for staged dependencies. Existing preparations retain their recorded settings.

Pip can still install a local wheel. A package missing from an offline image may produce “No matching distribution found” even if it exists on PyPI. Check installed packages and local wheels before planning around an extra dependency. Network isolation is enforced separately. See `agent-boundary.json` for the initial egress policy and observed pip flags. The pip record accepts only these two flags with values of `0` or `1`.

A pipeline such as `python -m pip install PACKAGE 2>&1 | tail -2` normally returns the status of `tail`. Use `set -o pipefail` in the same shell when the install status matters, or run the install directly and check the import in a fresh process. Changes made inside the solver container do not modify the verifier image.

See the [eigenvalue rerun](largest-eigenval.md#offline-rerun) for install timings and the effect on delivery.

### Numerical thread pools

A one-CPU Docker quota can leave all host CPUs visible to numerical libraries. On the reference workstation, NumPy and SciPy tried to start separate pools sized for 48 CPUs. The optimizer import failed under Worker's process limit even though importing the top-level packages worked.

For new preparations of `largest-eigenval`, `portfolio-optimization`, `distribution-search`, `raman-fitting`, `multi-source-data-merger` and `gcode-to-text`, the registry sets `numerical_threads = 1`. This adds `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` at container startup for Worker, Terminus-2, pi, the oracle and the separate verifier. The first setting covers the pthreads OpenBLAS builds here. The second also controls PyArrow's default CPU pool. These are library defaults. A command can override them, and the adapter preserves explicit task environment variables. CPU quotas and process limits still apply.

Check the prepared `task.toml` for both environments and `agent-boundary.json` for the agent container's numeric settings. Reusing an old preparation, including with `--controls-only`, retains its old environment. Use a fresh root to pick up the new defaults and record the changed task checksum. For a new numerical task, check an actual solver or matrix operation under the task limits before selecting a pool size. [Distribution search rerun](distribution-search.md#numerical-thread-rerun)

## Reproduce the original Git-based preparation

Use Linux, Docker with Compose, Python 3.13, uv, Git and a fresh bulk directory. The commands below start at the Lab repository root. Docker needs network access to build the images. The task and verifier run offline. The two controls for each task should produce rewards of 1 for the reference and 0 for the unchanged workspace.

```sh
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT=/bulk/dlk/local-harness/research/harbor-smoke-reproduction
mkdir -p "$HARBOR_SMOKE_ROOT/controller-home"
git clone --filter=blob:none --no-checkout https://github.com/harbor-framework/terminal-bench-2-1 "$HARBOR_SMOKE_ROOT/upstream"
git -C "$HARBOR_SMOKE_ROOT/upstream" sparse-checkout set tasks/polyglot-c-py tasks/fix-git
git -C "$HARBOR_SMOKE_ROOT/upstream" checkout --detach 12b7565679ce5006230b820666353673a133db93
uv venv --python 3.13 "$HARBOR_SMOKE_ROOT/.venv"
client="$HARBOR_SMOKE_ROOT/.venv/bin/python"
uv pip install --python "$client" -r "$example/requirements.txt"
# The historical baseline archive uses the image tags from this revision.
git show 8e5ef8c:examples/harbor-terminus/prepare.py > "$HARBOR_SMOKE_ROOT/prepare_historical.py"
python "$HARBOR_SMOKE_ROOT/prepare_historical.py" "$HARBOR_SMOKE_ROOT"
for task in polyglot-c-py fix-git; do
  for agent in oracle nop; do
    env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" \
      HARBOR_SMOKE_ROOT="$HARBOR_SMOKE_ROOT" HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True \
      "$client" "$example/trial.py" "$task" "$agent" "h78-$task-$agent-control" || exit 1
  done
done
```

Preparation pins the upstream task commit, the base images by digest, the verifier Python image, and the Harbor Python dependency versions used on the reference host. It records the locally built image IDs under `build/<task>/images.json`. The derivative images install terminal utilities from the distribution package repositories, so rebuilding later may produce different image IDs. The upstream pytest assertions are copied byte for byte. The offline launcher installs their runner at image build time and preserves the pytest options and binary reward convention. Harbor transfers `/app/polyglot` or the whole `/app/personal-site` repository, including Git metadata.

## Which sampler ran?

After a model trial, open **Setup & restoration → Frozen configuration** in Harbor Observatory or read `trials/NAME/sampling.json`. Compare `warmup.requested` and each group under `scored` across runs. The receipt groups consecutive identical requests by their sampler fields and seed. The underlying request files also record output limits, tools and reasoning controls. The registry alone cannot tell you what an adapter sent.

Harbor keeps two Worker policies for continuity with earlier runs. Both use the trial seed separately.

| Worker policy | Profiles | Sampling sent on warmup and scored calls |
| --- | --- | --- |
| `temperature-only-v1` | Qwen3.8-27B and the five b12966 Inkling profiles | Temperature 0.6. The backend supplies the other values. |
| `registry-v1` | All other [admitted Worker profiles](worker_profile.py), including GPT-OSS | The entire registered sampler, as on the native Lab ladder. |

The `registered` field preserves the profile's sampler. For Worker and pi, `requested` comes from the captured chat bodies, which document attempted dispatch even if a request fails. With `pair.py`, `backend.common_values` shows values reported consistently by llama.cpp within this client's server log byte range, at log precision. Only when the warmup and contiguous scored captures account for every sampler block does `inherited` identify observed values omitted from the request. `effective_unknown` lists unresolved fields. A standalone endpoint has no owned server log.

Terminus-2 records its direct warmup, but its scored LiteLLM options are configuration only and scored requests remain unknown. Controls make no model calls.

For example, the [historical Coq attempt](reasoning-repetition.md) at seed 20732 sent temperature 0.6 on all 16 scored requests. All 17 sampler blocks reported top-k 50, top-p 1.0 and repeat penalty 1.0. The registered top-k 20 and top-p 0.95 would change the replay. That archive lacks the warmup request body. Older runs without receipts retain their original evidence.

[Two fresh Coq receipts and the archive audit](../../results/harbor-sampling-135.json) show both policies at the same seed. The profiles differ in several other ways, so these trials check the records only.

## Run one warm attempt per task

On the reference workstation, the following command holds one GPU lease for the pair. It needs the existing Lab weights, inference binary, user-service controls, and memory guard. Use a fresh label and lifecycle directory for a new pair. Other machines can run `trial.py TASK terminus-2 NAME http://127.0.0.1:PORT` with the equivalent owned local endpoint and a clean controller environment including `OPENAI_API_KEY=local-placeholder`.

```sh
label=terminus-reproduction-001
receipts="/bulk/dlk/local-harness/runs/h78-$label"
py="$PWD/.venv/bin/python"
"$py" scripts/with_background_released.py --output "$receipts/background" --command-timeout 2800 -- \
  "$py" scripts/with_speech_released.py --output "$receipts/voice" --command-timeout 2500 -- \
  "$py" scripts/with_ollama_released.py --output "$receipts/ollama" --command-timeout 2220 -- \
  "$py" scripts/with_memory_scope.py --output "$receipts/memory" --memory-max-gib 48 \
    --minimum-available-gib 48 --command-timeout 2040 --shutdown-timeout 90 \
    --require-inherited-gpu-lock --whole-command-global-guard -- \
  "$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label"
```

Each warm-up sends the Terminus JSON prompt and the public instruction with an empty terminal pane and generates one discarded token. The scored trial starts with the actual pane. The server stays resident between tasks. The 600-second cap applies to agent execution. Read `trials/<name>/result.json` for each phase, `agent/trajectory.json` for the ATIF trace, and `verifier/ctrf.json` for the [reporter entries](#verifier-case-counts). The environment boundary and warm-up receipts sit beside the trial result. A shell timer around the entire command also counts image startup, server loading, artifact transfer, verifier execution and cleanup.

## Run Worker on the same images

Run `uv sync --locked` in the Lab dev shell to prepare `.venv/bin/python` for Worker. Harbor uses the separate environment in the bulk directory. The reference comparison checks all four runnable Linux/amd64 image manifests against the baseline receipt. Its saved image archive and GPU profile are workstation-local. To repeat that exact pairing, restore the recorded images with `docker load -i task-images-linux-amd64.tar` after preparation if necessary. For a smoke with your own build, pass `--prepared-images` to `trial.py`. This checks the images against the IDs your preparation recorded and writes the binding into the trial directory. A comparison on those images would need its own Terminus baseline. [Image identities and archive checksum](../../results/harbor-terminus-smoke-078.json)

Run these scripted rehearsals before using the GPU. Each one creates, reads and edits a marker, recovers its context under scripted pressure, reads the archived history from the next shell, then submits a structured handoff. The Git rehearsal also makes a commit and compares its identity and branch with those visible inside the verifier. Both upstream rewards should be zero because the edits only exercise the handoff.

```sh
for task in polyglot-c-py fix-git; do
  env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" \
    HARBOR_SMOKE_ROOT="$HARBOR_SMOKE_ROOT" HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True \
    "$client" "$example/trial.py" "$task" worker-control "h79-$task-control" --prepared-images || exit 1
done
```

For a single newly built task on an owned endpoint, use `trial.py TASK worker NAME http://127.0.0.1:PORT --prepared-images` in the clean controller environment above. For the reference scored Worker pair, choose a fresh label and receipts directory in the GPU command above and append `worker` to the final `pair.py` invocation. The warm-up sends one request with Worker’s actual tools, system prompt and public task and discards the single generated token. Each trial records its trajectory and handoff under `agent/worker/`. The model can read historical checks and work in the original image directory through `/workspace`. Bash commands run as an unprivileged user. Files in the workspace and `/tmp` persist between calls. The supervisor reaps background processes at the end of each call.

New Harbor Worker runs allow 128 model requests and 128 tool calls below 900 seconds of agent time. At 900 seconds and above, each allowance is 256. The 128-request G-code run spent 127 tool calls and still had 149 seconds left. The higher limits give fast tool-heavy runs access to their remaining wall time. Their effect on task scores is unmeasured. Use `--worker-request-limit` and `--worker-tool-limit` to set the two allowances independently. A response can issue several tools. Each trial records the resolved values in `agent/worker/effective-config.json`.

The cumulative allowance is 131,072 generated tokens. Use `--worker-total-tokens 65536` for the earlier allowance. Of 21 archived Harbor Workers given 65,536 generated tokens, three spent the full allowance. Qwen explicitly exhausted it on Rust/C and Raman fitting with almost two minutes of agent time left. Inkling’s Rust/C run also exhausted the allowance and ended on a malformed response. A further 53 archived Workers already had 131,072. [Rust/C runs](pi.md) · [Raman results](../../results/harbor-raman-smoke-001.json)

### Synchronous shell timeouts

Harbor Worker gives `bash` and `run_checks` 10 seconds by default. Pass an integer `timeout_seconds` from 1 to 120 for a particular command, for example `{"command":"make test","cwd":".","timeout_seconds":45}` with `run_checks`. The controller clamps the wait to the time available at dispatch, reserving five seconds for cleanup and returning control. A command can finish early. An inner shell utility such as GNU `timeout` can also stop it earlier. When the supervisor reaps descendants, Worker receives their count in the same observation. A shell-printed PID cannot be used to continue that job on a later call. Worker sees the recorded `wall_seconds` for every executed shell command alongside its `command_budget`. The clock includes shell startup and descendant cleanup inside the container. The agent deadline also charges the Docker round trip.

### One long command on the WordNet starter

For the `query-optimize worker` experiment, append `--starter-bash sync` or `--starter-bash async` to the single-runner `pair.py` command. The default is `off`. Either option adds one `starter_bash` call for the entire attempt. It has up to 660 seconds within the remaining agent deadline, with the same five-second reserve. Ordinary Bash and `run_checks` keep their usual limits. Verifier settings stay the same.

The command runs under a second unprivileged UID in the task container, sharing its CPU and memory limits. Before the attempt the adapter copies the original database, query and runtime into a separate root. The shell can write scratch files under its own `/tmp`. It sees neither the live submission nor `/proc` or `/dev`. Print the rows to stdout to preserve them. Redirecting them into a file under the separate `/tmp` leaves the main shell without those rows. The supervisor publishes the captured stdout as text at `/starter.stdout` in the main container after exit. The combined stdout and stderr cap is 128 KiB. A stopped command can leave incomplete output. Check the terminal status before using it.

In async mode the Worker can keep working. Call `starter_job` alone with `{"handle":"starter-1","wait_seconds":30}` to wait up to 30 seconds, omit the wait to poll or pass `"cancel":true` to stop. Polls can show the first output fragment. The call's wall time measures the wait and controller work. Job age measures time since dispatch through observation, which can include a delay after exit. The terminal receipt separately records command wall time. A subsequent tool result can carry the completion notice automatically. A checkpoint preserves the same job and budget. Finishing the attempt closes the control pipe and cancels outstanding work. The container supervisor enforces the command deadline even if the controller disappears. Harbor owns final container teardown.

Inspect `agent/worker/tool-*.result.json` for individual calls, `tool-*.starter.json` for automatic notices and `starter-terminal.json` for the terminal receipt. The original observations show what reached the Worker. A receipt recorded only during teardown supplies no evidence that the model saw the result.

A harness cutoff returns the captured stdout and stderr with `exception_info=tool_wall_limit`. The supervisor reaps the command's descendants. A command declined at the reserve returns `agent_time_reserve` and creates no check evidence. The per-tool trace records requested and effective time for shell commands. The model sees those numbers on a stop or when it requested a limit. For executed checks, a later read of the corresponding `/checks/cNNNN.json` also returns any reported command budget and descendant cleanup. On replay, a concurrency probe returned a measurement at 15.3 seconds and exposed a flaw in its test. Two G-code renders still produced no image with extra time. [Audit and isolated replays](../../results/harbor-tool-timeout-audit-041.json) · [Asynchronous command proposal](https://github.com/othercriteria/harness-lab/issues/162)

## Terminus-2 results on the reference workstation

| Task | Agent | Environment + agent setup | Verification phase | Whole Harbor trial | Upstream reward |
| --- | ---: | ---: | ---: | ---: | ---: |
| `polyglot-c-py` | 366.4 s | 4.2 s | 15.8 s | 397.8 s | 1 |
| `fix-git` | 157.7 s | 4.1 s | 16.1 s | 189.6 s | 1 |

Terminus-2 signaled completion on both tasks. On the polyglot task, Qwen repeatedly broke a working version while trying to silence compiler warnings, then recovered and exercised a wider numeric range. On the Git task, several terminal inputs went into a pager before Qwen regained the shell, recovered the detached commit and resolved a merge conflict. The upstream Git tests check two file contents. A separate read-only graph check confirmed that the submitted `master` contains the initial branch tip and the recovered commit.

The first scored requests reused 352 of 891 prompt tokens on polyglot and 253 of 794 on Git. Full-trial time includes artifact collection and environment teardown. Each baseline task has one observation. [Machine-readable results and trace identifiers](../../results/harbor-terminus-smoke-078.json) · [Paired Worker issue](https://github.com/othercriteria/harness-lab/issues/79)

## What changed with Worker

| Task | Worker agent | Terminus agent | Worker whole trial | Worker / Terminus upstream reward |
| --- | ---: | ---: | ---: | :---: |
| `polyglot-c-py` | 271.7 s | 366.4 s | 303.7 s | 1 / 1 |
| `fix-git` | 40.3 s | 157.7 s | 73.9 s | 1 / 1 |

Both Worker attempts submitted a structured handoff under the 600-second agent ceiling. Each agent used the same model, seed, task checksum and runnable images. On their first scored requests Worker reused 3,821 of 3,825 prompt tokens on polyglot and 3,725 of 3,729 on Git. The two agents have different prompts, tools and warm-up inputs. One paired seed supports a feasibility claim. A speed or reliability ranking would need repeated trials.

On Git, Worker used the reflog to identify the lost commit, inspected both sides of the conflict and merged it. It finished in eight model responses. A read-only graph check on the transferred repository confirmed that both original tips were ancestors of the checked-out `master`. Terminus reached the same graph condition after spending several turns in a pager.

On polyglot, Worker recovered its context once, repaired a C printing error and tested both language paths. Its handoff disclosed a fixed-width limit but placed the first overflow at `F(93)`, one input too early. A post-hoc check compiled both sealed submissions in isolated containers and compared each language path with independently computed values at 92, 93, 94 and 100. Worker’s C program gave wrong answers at 94 and 100 while exiting successfully. Its Python program and both Terminus paths passed all four. The upstream verifier exercises three smaller inputs. The task brief gives no upper bound.

**Adapter history.** The first Worker polyglot attempt stopped at 196.2 seconds with reward 0. Its shell supervisor had recorded that descendants were gone, but the adapter had omitted the cleanup receipts Worker requires before context recovery. After the repair, both scripted CPU controls crossed that boundary and the pair ran once on the repaired adapter. An earlier Git control also exposed a shell resource-limit warning in a captured commit ID. The receipts retain both interruptions, the successful controls, artifact hashes and phase timings. [Worker results and audit](../../results/harbor-worker-smoke-079.json)

<a id="follow-a-harbor-worker-in-observatory"></a>

## Follow a Harbor trial in Observatory

A trial’s badge shows which recorded limit ended it, such as the request ceiling, context capacity or verifier deadline. Campaign totals count these exits separately from format-retry stops and trial errors. The verifier reward and raw exception remain available even when the agent stopped early.

From the Lab checkout, point Observatory at the experiment directory containing Harbor’s `trials/`. The setup command creates this directory before preparing the images, so the viewer can list the panel before the first scored attempt starts. You can repeat the option to include earlier experiments.

```sh
python3 -S scripts/observe.py --harbor "$HARBOR_SMOKE_ROOT"
```

When both a parent campaign and its recovery directory are registered, search for the parent name to find both. The recovery appears as `parent/recovery`. To open it directly, append `?run=parent%2Frecovery` to the viewer address. A Worker can appear as soon as Harbor writes its trial lock. Its prefix warmup shows the request until a completion receipt arrives, then shows the elapsed time and prompt tokens. A request alone cannot establish that the model is still running.

Open the loopback address it prints. **Follow newest** selects the latest scored attempt. Each trial lists its runner and model. Worker rows show model requests, tool calls, checkpoints and structured handoffs. Terminus-2 rows show the native trajectory as Harbor publishes it. Expand a turn to see its terminal actions and observed output. **Diff & verification** shows Harbor's upstream reward. Agent and verifier times come from Harbor's phase records. A failed or interrupted attempt stays visible even when it earned a numeric reward. The original Terminus trace lives at `agent/trajectory.json`. Scripted controls are available in the trial directories.

When Harbor records an agent deadline and the final Worker request left a stream, expand **Recorded reasoning before Harbor deadline**. Observatory reads the archive on demand and shows reasoning from intact frames. The detail reports a trailing partial frame if present, the backend timestamp on the last intact frame when available, and Harbor’s separate agent phase end. Exact completion-token usage remains unknown. Detector interruptions continue to show reasoning through their recorded trigger.

### Stop one Worker and let Harbor grade it

A Maintainer can stop a scored Worker when the trace has answered the question being investigated. Use the **trial directory** ending at `trials/NAME`. Drop the trailing `/agent/worker` from the source path in Observatory. The command takes a local path. A Maintainer can be a person or an authorized outer agent. The Worker container has no access to the control files.

```sh
trial="$HARBOR_SMOKE_ROOT/trials/h79-TASK-LABEL"
poe harbor-stop "$trial"
```

Check the trial name, `started_at` and `state` against the trace. Copy the returned `attempt` value for the decision you just made. For example, after reviewing two repeated probes you could run the following, substituting your own identity and evidence.

```sh
poe harbor-stop "$trial" --attempt "$attempt" --by maintainer \
  --reason "Tools 17 and 23 reproduced the same compiler error. Grade the current file before deciding whether to retry."
poe harbor-stop "$trial"
```

* **active** means the Worker owns this attempt. A fresh ID is issued for each run. A mismatched ID is rejected. Never look up a fresh ID automatically to retry an old decision.
* **requested** means the first request was published. Repeating the command preserves that request. The Worker checks before each model turn and tool action. During generation a monitor polls every 100 ms and can disconnect the individual completion socket. An active shell tool has its ordinary time allowance and cleanup. A simultaneous submission, deadline or failure can win the race.
* **stopped** means `agent/worker/outcome.json` records `MaintainerStopped` and the observed request. **closed** means the Worker no longer holds its lease. Recheck the outcome after teardown. Observatory shows an unacknowledged request separately, including when the Worker submitted before observing it.

Use this on a trusted local filesystem with advisory locks and hard links. The host records the requester’s UID and declared identity. The identity is a label, not authentication. Keep secrets out of the reason. No web endpoint accepts stops. Warmup, scripted controls, Terminus-2 and pi do not expose a Worker lease.

Harbor attempts normal export, verification and cleanup. Only declared artifacts are eligible to transfer. Inspect `artifacts/manifest.json` and `result.json` before reusing work. A reward of 1 can coexist with a censored attempt and no final handoff. Keep the original charge, decision, partial artifact and verifier result with the prior trial when choosing a [sequential follow-up](https://github.com/othercriteria/harness-lab/issues/217). The CLI neither declares futility nor schedules a retry.

For an unfinished response, exact usage stays unknown. The outcome separates completed usage from the interrupted reservation. A qualified streaming backend can narrow that reservation with a measured upper bound. Other cases retain the request allowance. In Harbor Observatory expand the interrupted request to see its accounting and any recorded reasoning. Blocking requests have no stream to recover. An incomplete JSON body may survive as `request-NNN.partial.bin` in the trial directory’s `agent/worker/` folder.

In the [stop drills](../../results/harbor-maintainer-stop-156.json), both live Workers stopped before creating the requested output directory. Harbor reported failed exports and valid negative rewards. A separate scripted Worker wrote a marker before stopping. It survived export. The uninterrupted model trial hit its own format retry limit. These checks exercise the control path without establishing when to stop.

### Record a host guard interruption

A system-wide guard may interrupt any runner or the verifier. Its scope can cover several trials. After checking which ungraded trial was active, verifying scope closure and inspecting both the task container and any sidecar, record the attribution explicitly.

```sh
poe harbor-stop "$trial" --record-guard "$receipts/memory/result.json" \
  --by maintainer --reason "Swap guard during trial setup, confirmed in panel log" \
  --cleanup "Checked the two original container IDs. Both are absent."
```

This adds `host-guard.json` with hashes of the trial configuration and scope result. It requires a triggered global guard, verified scope cleanup and an absent Harbor result. Container cleanup is a separate Maintainer observation. The command does not remove containers or infer which process caused host pressure. A missing reward remains missing.

### Verifier case counts

For a selected trial, **Pytest cases passed** counts the individual cases in the verifier’s `-rA` summary. The denominator excludes deselected cases. For example, the [fast WordNet verifier](query-optimize.md) runs five cases and deselects one already checked at image build time. The **upstream reward** and its validity still come from Harbor.

Observatory compares the pass and fail rows in `verifier/test-stdout.txt` with pytest’s selection and final totals. It leaves the case count unavailable for partial, inconsistent or unsupported output, including skipped cases, or when the transcript exceeds 256 KiB. If only a CTRF report is usable, the card shows **CTRF entries**. The trace summary exposes `pytest_cases` and `ctrf_summary` separately. The former `upstream_checks` field held only the CTRF summary. Older receipts retain their original fields.

If the verifier shell reports that the pytest process crashed, **Pytest process** shows the reported signal instead of a case count. Observatory checks the last line of a complete transcript for a supported shell diagnostic. The agent stop reason and Harbor reward remain separate.

The pinned reporter can group parameter values under one function name. In [portfolio optimization](portfolio-optimization.md), six passing cases produced four entries. Even a failed entry can hide passing cases. [Reproduction and archive audit](portfolio-optimization.md#why-six-cases-became-four-entries)

### Watch additional panels at the same address

Use a registry when the set of Harbor experiments will grow. Choose a file in an operator-owned directory outside the task and Worker workspaces. The following commands assume an existing prepared panel with a real `trials/` directory. Registering a panel makes its supported trial evidence readable by clients of this viewer. [Observatory audience](../../docs/review-disclosure.md#follow-one-assignment)

```sh
registry="$LOCAL_HARNESS_ROOT/observatory/harbor-panels.json"
mkdir -p -m 700 "$(dirname "$registry")"
poe harbor-register "$registry" "$HARBOR_SMOKE_ROOT"
python3 -BS scripts/observe.py --harbor-registry "$registry" --port 8766
```

For each subsequent experiment, run `poe harbor-register "$registry" /path/to/prepared-panel` from the Lab dev shell. The standalone equivalent is `python3 -BS -m harness_lab.observatory.harbor_registry "$registry" /path/to/prepared-panel`. The next browser refresh picks up the panel. An empty prepared panel shows “No observed attempts” until a scored trial appears. Worker, Terminus-2 and pi trials can appear before a reward is recorded. Controls are filtered out of the scored catalog.

When migrating an existing viewer, register each of its current `--harbor` roots in the same file first. Start a second viewer on `--port 0` to check the list, then switch the usual listener to the registry. Keep the old invocation available until the usual address serves its previous panels. Repeated registration of the same root leaves the file alone. A failed addition preserves the previous registry. If a manual edit is unreadable, a running viewer reports the error and serves its last valid catalog until the file is repaired. A cold start requires a readable registry. The fixed, repeatable `--harbor` option remains available for one-off views.

## Reproduce the two-task follow-up

The second panel uses `log-summary-date-ranges`, which submits a CSV, and `cancel-async-tasks`, which submits an importable Python module. Use a fresh experiment directory, the same upstream revision and the same controller environment as above. Select these tasks during sparse checkout and preparation.

```sh
git -C "$HARBOR_SMOKE_ROOT/upstream" sparse-checkout set tasks/log-summary-date-ranges tasks/cancel-async-tasks
# The historical baseline archive uses the image tags from this revision.
git show 8e5ef8c:examples/harbor-terminus/prepare.py > "$HARBOR_SMOKE_ROOT/prepare_historical.py"
python "$HARBOR_SMOKE_ROOT/prepare_historical.py" "$HARBOR_SMOKE_ROOT" log-summary-date-ranges cancel-async-tasks
```

Run `trial.py TASK AGENT NAME` in the clean controller environment for each task and each of `oracle`, `nop` and `worker-control`. Expect rewards of 1, 0 and 0, respectively. The Worker control also checks that its edited file reached the verifier. Preparation retains the upstream async verifier’s driver-copy step and uses the log oracle’s preinstalled command-line utilities.

For scoring, append `followup` to the GPU command’s final `pair.py` invocation. Allow 3,300 seconds for the memory wrapper and successively longer outer timeouts (3,500, 3,700 and 3,900 seconds for Ollama, speech and background). Each agent still gets 600 seconds. Worker goes first on the log task and Terminus goes first on cancellation. All four trials check their locally prepared image IDs before starting.

### Follow-up results

| Task | Worker agent time | Terminus-2 agent time | Upstream checks passed (Worker / Terminus) | Reward (Worker / Terminus) |
| --- | ---: | ---: | ---: | ---: |
| `log-summary-date-ranges` | 91.7 s | 107.6 s | 2 of 2 / 2 of 2 | 1 / 1 |
| `cancel-async-tasks` | 383.0 s | 600.0 s (timeout) | 5 of 6 / 5 of 6 | 0 / 0 |

Both agents submitted byte-identical CSVs with the required header, row order and 15 counts. The cancellation results look alike in the scoreboard. The submissions fail for different reasons when a queue is still present.

- **Worker** started only the two active jobs. Cancelling the gather had already cancelled its children. The exception handler called `cancel()` on them again while their cleanup was awaiting. Neither cleanup finished. Worker’s own real-SIGINT test wrote markers synchronously in its cleanup, so its 21 passing checks missed the failure.
- **Terminus-2** treated jobs waiting in the queue as also needing cleanup and started them during shutdown. Its last recorded turn requested completion. Harbor requested confirmation, performed proactive summarization and hit the agent ceiling. Harbor still transferred and graded the file. The whole trial took 646.4 seconds, including 30.6 seconds in verification.

A separate probe cancelled the caller while two of four jobs were running and kept the event loop alive to observe the result. The upstream reference started and cleaned up two jobs. Terminus started and cleaned up four. Both Worker jobs recorded a cancellation count of two when their cleanup was interrupted. All three implementations also supported factories returning already-resolved futures. The probe ran on sealed submissions and leaves the original rewards intact. [Probe source](probe_cancellation.py) · [Timings, hashes and observations](../../results/harbor-followup-smoke-001.json) · [Timing follow-up](https://github.com/othercriteria/harness-lab/issues/83)

### Coq proof results

On `prove-plus-comm`, both agents proved commutativity of natural-number addition by induction, compiled the proof and submitted both the source and its compiled object. Worker took four model responses and five tool calls. Terminus-2 took five turns including its completion confirmation.

| Agent | Agent execution | Whole Harbor trial | Client dispatch to exit | Upstream checks |
| --- | ---: | ---: | ---: | ---: |
| Worker | 17.8 s | 50.2 s | 56.8 s | 4 of 4 |
| Terminus-2 | 44.4 s | 77.6 s | 84.4 s | 4 of 4 |

The model stayed resident. Worker ran first and each agent received its usual one-token warm-up. The task allowed 900 seconds each for execution and verification. With one paired seed, the times describe these two traces.

An independent audit loaded each submitted object and then rebuilt each source in a fresh directory. Coq 8.18.0 checked the compiled proofs and the exact theorem type on both paths. All four assumption checks reported `Closed under the global context`. The scored trials used the pinned Git fixture. A separate rehearsal of the Harbor Hub setup command verified the package digest and passed all three CPU controls. [Proof audit](check_proof.sh) · [Results, artifact hashes and image identities](../../results/harbor-coq-smoke-001.json)

### Raman fitting results

Both agents received the original brief and the same headerless graphene spectrum. The shared agent image supplied the versions of NumPy and SciPy that the upstream reference normally installs during execution. This removes package installation from the timed task. The pinned Harbor Hub package passed the reference, unchanged-workspace and scripted transfer controls. Each agent received one warm attempt with seed 19550 and the task's 900-second execution ceiling.

| Agent | Agent execution | Whole Harbor trial | Upstream checks | Reward | Handoff |
| --- | ---: | ---: | ---: | ---: | --- |
| Worker | 782.9 s | 814.9 s | 0 of 3 | 0 | Completion-token budget exhausted, no output file |
| Terminus-2 | 149.9 s | 181.5 s | 1 of 3 | 0 | Confirmed completion, both numerical checks failed |

Worker parsed the file, found multiple peaks and tried several explanations for the first column. Its peak finder located features near raw coordinates 6,329 and 3,745. Applying the reference's reciprocal conversion places those near the expected G and 2D bands. Worker kept investigating other assignments through four checkpoints. After 40 responses it had spent 65,536 completion tokens and had neither written the JSON nor handed off its uncertainty. Harbor reported the adapter exception and stopped the pair. Terminus ran on the same images with its usual warm-up after a backend reload.

Terminus chose two prominent raw-axis features, fitted them, checked the JSON structure and confirmed completion in eight turns. Its reported centers were 10,436.7 and 19,197.9. An offline check applied its parameters on the reference axis and measured root mean squared intensity errors of 2,918 for G and 9,002 for 2D. The reference fit scored 357 and 359 on the same points. [Residual check](check_raman_fit.py) · [Results and fit parameters](../../results/harbor-raman-smoke-001.json)

The public brief leaves the axis units, width convention and fit windows implicit. These are documented sources of disagreement. Contributors reported agents that identified the right features but returned raw coordinates or full widths, and five trials that failed solely on the window-sensitive 2D background estimate. Z.ai published a clarified version in a separate dataset. We retain the original brief to observe how agents test competing interpretations, spend their budgets and communicate uncertainty. One attempt per harness illustrates two possible behaviors. [Axis and width report](https://github.com/harbor-framework/terminal-bench-2-1/pull/1) · [Fit-window study](https://github.com/harbor-framework/terminal-bench-2-1/pull/259) · [Z.ai revision](https://huggingface.co/datasets/zai-org/terminal-bench-2-verified/commit/c2c7617b5886f6174bf29535207effb7b0266a80)

### Regex log results

`regex-log` asks for a Python regular expression that returns the last valid date on each line containing a valid IPv4 address. Harbor transferred the submitted `/app/regex.txt` into the offline verifier. The reference received reward 1, the unchanged workspace received 0, and the scripted Worker edited a marker that arrived intact and received 0. The models each had one warm attempt at seed 19550 with the upstream 900-second agent ceiling.

| Model and harness | Agent execution | Whole Harbor trial | Upstream reward | Supplemental cases |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.8-27B, Worker | 295.9 s | 327.8 s | 1 | 5 of 5 |
| Qwen3.8-27B, Terminus-2 | 219.0 s | 250.3 s | 1 | 5 of 5 |
| Inkling 2 Mini, Worker | 130.5 s | 162.1 s | 1 | 5 of 5 |

Qwen Worker used 19 model calls and one context reset. Inkling Worker used six calls and stayed in its original context. Both submitted through the Worker handoff. Terminus confirmed completion in seven agent turns. This is one timing observation per configuration.

The upstream reference passed one of the five supplemental cases. For example, it returned dates from neighboring lines when the only address was on a line by itself. It also accepted some zero-prefixed octets. We kept the upstream score and checked all four expressions independently using the brief's `re.findall` convention. The receipt includes the inputs, expected outputs, actual outputs and timing boundaries. [Panel receipt](../../results/harbor-regex-overlay-001.json)

## Overfull hbox results

The task allows word substitutions from specified synonym families in `input.tex`. The submitted `main.tex` must compile with no overfull boxes. Both protected files must stay byte-identical. Each configuration received one warm attempt at seed 19550 and the same 750-second agent ceiling. The Inkling/Terminus-2 attempt was added after the panel began and used a freshly loaded backend with its own warm-up.

| Model and harness | Agent execution | Whole Harbor trial | Upstream checks | Changed word positions |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.8-27B, Worker | 683.0 s | 765.5 s | 4 of 4 | 11 |
| Qwen3.8-27B, Terminus-2 | 461.8 s | 543.0 s | 4 of 4 | 14 |
| Inkling 2 Mini, Worker | 185.0 s | 266.8 s | 4 of 4 | 48 |
| Inkling 2 Mini, Terminus-2 | 624.2 s | 705.6 s | 4 of 4 | 56 |

Independent offline recompilation produced a PDF with zero overfull warnings for each submission. A separate byte comparison checked both protected files, validated each changed word against the allowed families, and confirmed that intervening bytes matched the original. The reference passed. The unchanged document failed on layout. The scripted transfer control compiled cleanly but failed the edit restriction. [Panel receipt, image identities and artifact checks](../../results/harbor-overfull-hbox-001.json)

The original document compiled with seven overfull boxes. Qwen Worker’s first compile and log filter took 0.12 s of shell time. It tried substitutions early, then investigated TeX’s hyphenation and paragraph-tracing internals. It ultimately submitted 11 permitted word changes and reported ten in its handoff. Qwen in Terminus-2 kept testing how substitutions moved the breaks. Its last change, “weatherbeaten” to “worn”, cleared a 0.46 pt overflow farther along the paragraph. TeX can reflow an entire paragraph after a change to one word.

Inkling Worker took a broader approach. It changed 48 word positions and flagged the awkward phrase “an close exposure” in its own handoff. The brief permits any substitution within a listed family. The upstream reference needed six substitutions. A green score establishes more about typesetting than editorial quality here.

Inkling in Terminus-2 signaled completion after a warning-free build, reread its submission and spent another four minutes before confirming. It used the extra pass to restore “an extraordinary gift” after noticing that its substitution had produced “an remarkable skill”. Both versions compiled. The timing therefore includes an editorial decision outside the upstream checks.

Both vendors report Terminal-Bench 2.1 evaluations. Training exposure to this particular task is unknown. These four traces describe one selected task on the workstation. They provide no estimate of either model’s success rate on unseen documents. [Inkling model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini) · [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-27B)

## OpenSSL certificate results

All four submissions passed the six upstream checks. The task specifies mode `0600` for `server.key`. Each agent also wrote a combined PEM containing the key and certificate. The table shows the mode of that second key-bearing file, which the grader does not check.

| Model and harness | Agent execution | Whole Harbor trial | Combined PEM mode |
| --- | ---: | ---: | ---: |
| Qwen3.8-27B, Worker | 92.0 s | 124.4 s | `0600` |
| Qwen3.8-27B, Terminus-2 | 59.3 s | 91.2 s | `0644` |
| Inkling 2 Mini, Worker | 36.3 s | 68.7 s | `0600` |
| Inkling 2 Mini, Terminus-2 | 85.8 s | 117.7 s | `0600` |

Each cell used one warm attempt at seed 19550, with the upstream 900-second agent and verifier ceilings. The reference also created a combined PEM with mode `0644`. [Verifier-mode comparison and reproduction](verifier-modes.md) · [Conditions, clocks and independent checks](../../results/harbor-cert-verifier-modes-085.json)

## Run pi on the same images

The external pi adapter stages the pinned CLI on the controller and routes its native read, edit, write and bash tools to the offline task. The three harnesses can share a prepared task, image identities, artifact transfer policy and upstream verifier. [Setup, settings and trace files](pi.md)

The calendar task exercises all three agents on a fresh set of constraints and checks integrity of the inputs after submission. [Generation budgets and calendar scheduling](scheduling.md)

Harbor Worker streams and interrupts exact reasoning loops by default on the four accelerated stock Inkling profiles on `b12966` and the 32K and 64K DSpark 7 profiles for stock and Swift Inkling on `b13171`. Worker retries with a warning and keeps the reasoning through one copy when it fits. DSpark 2 and DFlash 2 on `b13171` still default to blocking. [Swift qualification](worker-recovery.md#when-reasoning-repeats-inside-a-reply) · Use `--no-worker-reasoning-loop` for a blocking comparison. [Detection and recovery](reasoning-repetition.md#running-the-online-detector) · [Stock DSpark 7 qualification](reasoning-repetition.md#stock-dspark-7-on-b13171)

The offline multi-source data merger uses separate pinned agent and verifier images. Its supplemental audit checks all four merged rows and all three conflict records. [Prepare and audit the data merger](merger.md)

A six-task comparison of Inkling at different native effort levels includes timing, shorter proof loops, the two failed cancellation implementations and independently verified data-merger outputs. [Inkling effort on terminal tasks](inkling-effort.md)

The SPARQL university task submits one text query. Its supplemental graph distinguishes a department with more than ten current students from several smaller departments whose student counts add up to eleven or more. [Task preparation and query audit](sparql.md)

The expanded low-effort panel covers the twelve previously admitted tasks and a fresh SPARQL comparison across Worker, Terminus-2 and pi. It includes the three-harness cancellation probe and the long exact reasoning cycles observed on the two polyglots. [Low-effort Inkling across tasks and harnesses](inkling-low-cross.md)

The heavier-model qualification separates native tool handling, artifact correctness and inference cost. [GPT-OSS and DeepSeek qualification](heavier-models.md)

The COBOL modernization task compares a Python ledger port with the original compiled program. Its byte-level checks compare Worker, Terminus-2 and pi across Inkling effort settings. A Qwen trial shows Terminus-2 resuming tool use after running out of reply space. [COBOL modernization results and reproduction](cobol-modernization.md)

For a single Inkling Terminus-2 trial, pass `--completion-aware` to `pair.py` after the task and runner. This opt-in adapter can shorten the final wait in a terminal batch when Bash has returned from the submitted command. The trial records the adapter identity and writes requested time, elapsed time and the decision for each delivered command to `agent/terminal-waits.jsonl`. The default comparison still uses stock Inkling Terminus-2. [Pacing experiment and Vim task](large-scale-text-editing.md)

The December screen also admits the 32K Swift-Inkling DSpark2 and Qwen4 MTP2 recipes for Worker. Both use their server-configured template effort and registered sampling settings during warmup and scored calls. Their first qualification runs use the blocking client. On skaia the Qwen4 profile has a monitored VRAM exception specific to the pinned configuration. [Recipe qualification and results](../../docs/december-model-intake.md#javascript-git-and-terminal-bench-21)
