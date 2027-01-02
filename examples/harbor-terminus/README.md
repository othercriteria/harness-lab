# Run Terminal-Bench 2.1, QuixBugs, DABstep and AIME with Harbor

Start with Terminal-Bench 2.1 below, [repair Python programs in QuixBugs](quixbugs.md), [analyze payments in DABstep](dabstep.md) or [check short math answers in AIME](aime.md). Inspect the chosen task’s [transfer rules](overlays.toml). The Lab prepares offline containers, hands selected artifacts to a separate verifier and records the upstream reward. A score can miss a defect in the artifact or the handoff. For example, [six calendar attempts](scheduling.md#what-the-scheduling-verifier-sees) earned full reward despite format problems.

For a completed Worker trial, [inspect the handoff and selected outputs](../../docs/studies/worker-evidence.md#inspect-an-archived-worker-result) with `poe worker-evidence`. A [partial file comparison](../../docs/studies/worker-evidence.md#when-the-workspace-is-too-large) at context reset leaves whole-tree freshness unknown.

| Runner | How it works | What to inspect |
| --- | --- | --- |
| Worker | Native tools, fresh shell per command and persistent files | `agent/worker/`, including tools and handoff |
| Terminus-2 | Keystrokes in a persistent terminal | `agent/trajectory.json` and the recorded pane |
| mini-SWE-agent (Lab) | Upstream 3.1.0 loop with one Bash tool | [Rehearse mini and compare with Worker](mini.md) |
| DSPy RLM, OpenCode 1 and 2 (Lab) | Networkless clients with remote workspace tools | [Rehearse the clients and compare the runs](clients.md) |
| pi | Controller-side CLI with tools routed into the task container | [Install the adapter and read the trace](pi.md) |

**Start with the CPU controls.** They need Docker, disk space for the images and network access during preparation. A scored run also needs a local model endpoint. The restoring GPU command below is specific to the reference workstation. On a new host, the [native ladder](../../docs/ladder.md) has a shorter setup path.

[Run a prepared task](#run-one-warm-attempt-per-task) · [Watch a trial](#follow-a-harbor-trial-in-observatory) · [Stop one Worker](#stop-one-worker-and-let-harbor-grade-it) · [Browse the findings](#experiments-by-question)

## Which harness ran?

The comparison uses a common local endpoint, task preparation and grading
path. Each harness still decides what to send the model and how to act on
its replies. Even the control runs use the Lab’s limits and offline task
environment. Check `agent` in the trial’s `config.json` before pooling results.

| Recorded name or import path | Who runs the loop | What the Lab changes |
| --- | --- | --- |
| `harbor_worker:Worker` | The Lab’s Worker, built on mini-SWE-agent | The Harbor adapter routes Worker tools to the task container and exports the selected files. |
| `harbor_mini:ExternalMini` | mini-SWE-agent 3.1.0 with its own prompt, observation template and submission rule | The Lab supplies local inference, resource limits, remote Bash and trace conversion. |
| `harbor_clients:Client` | DSPy RLM or either OpenCode CLI, identified by `kwargs.client` | The Lab isolates the client separately from the task. RLM gets six remote tools and a Python REPL. Each OpenCode gets one MCP Bash tool. |
| `harbor_pi:ExternalPi` | The pinned upstream pi CLI | A Lab extension exposes four remote tools. The adapter handles timeouts and optional images. [Bash previews, retention and recovery](pi.md#what-counts-as-a-pi-control) can vary by run. |
| `terminus-2` | Harbor’s built-in Terminus-2 | We configure the model, sampling and budgets. Commands run in a persistent terminal. |
| `terminus_recovery:BoundedTerminus2` | A Lab subclass of Terminus-2 | The original Qwen profile uses [bounded recovery after length errors](terminus_recovery.py). |
| `terminus_pacing:PacedTerminus2` | A Lab subclass of Terminus-2 | [Completion-aware pacing](terminus_pacing.py) can return early when a command finishes. |

A setting can affect a trial even if the feature never fires. For example,
advertising a shorter Bash preview changes pi’s first model request.
A change to the amount of history kept after compaction can leave that
request identical. Check the [sampling receipts](#which-sampler-ran)
and compare actual tool calls as well as scores.

## Set up a task by name

From the Lab dev shell on Linux with Docker Compose, prepare the locked Worker environment once, then give the setup command a bulk directory and one or more task names.

```sh
uv sync --locked
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-coq-smoke"
poe harbor-setup "$HARBOR_SMOKE_ROOT" prove-plus-comm
```

The command installs [Harbor 0.30.0](requirements.txt) in the experiment directory, resolves names through the pinned Terminal-Bench 2.1 manifest or the QuixBugs, DABstep and AIME package pins, downloads the packages from Harbor Hub, verifies their content hashes, builds the offline images and runs three CPU controls. Expect reward 1 for the upstream reference, 0 for the unchanged workspace, and 0 plus a verified edit transfer for the scripted Worker. Results live under `trials/`. The reference and tests stay outside the scored agent workspace.

Use a fresh experiment directory when changing controller versions. The
[controller rehearsal](glimmer-replay.md#controller-upgrade) covers both
versions on one retained overlay and links to the previous lock. A
`--controls-only` invocation uses the interpreter already staged in the
selected directory.

New Lab overlays use [Docker init](timing.md#agent-shutdown-on-the-reference-workstation), a [128-slot agent process limit](timing.md#agent-processes-and-threads) and a [bounded separate verifier](timing.md#verifier-resources) on local Linux Docker with a readable cgroup v2 hierarchy. Before freezing a new panel, [upgrade a retained preparation](timing.md#upgrade-an-existing-preparation) if it lacks any of these settings. The upgrade reuses the original images and changes the task digest. Use the same derived preparation for every arm. Historical reproduction and the native-layout pilot are separate paths.

Keep the prepared task, image identities, harness, time limits and warmup consistent when comparing models. Save each arm’s original receipts. [Which clock ran out?](timing.md) · [Shared versus separate verification](verifier-modes.md)

For multiple pinned QuixBugs Python, DABstep or AIME packages, [prepare a resumable queue](quixbugs.md#prepare-the-python-suite) with `poe harbor-prepare-suite`. This keeps per-task logs and rechecks completed controls on restart. The regular setup command still handles all supported individual overlays.

New offline runs use [faster startup for both Docker sidecars](timing.md#offline-sidecar-startup). Use Docker Engine 25 or newer and Compose with `healthcheck.start_interval` support. Rehearse the controls again before a comparison. For a historical reproduction, `--exact-preparation` keeps the stock Harbor sidecar.

### Check the account that will do the work

A passing oracle proves that the reference works with its own permissions.
Before scoring a new overlay, read the public brief for effects beyond writing
ordinary workspace files. Check the image user, tool account and export paths.
For each required effect, extend [the scripted control](control_probe.py) to
perform it, check it in a fresh call, and verify any required persistent state
in the separate grader after transfer. Keep probes out of scored attempts.
A failed control blocks admission and counts as a setup problem. Check
`agent/worker/tool-001.result.json`, `agent/worker/checks/c0005.json` and
`control-transfer.json` even when the expected negative reward is present.

Worker, mini and pi use the same task setup and UID 10001 tool transport. This
control exercises that account through Worker. Rehearse [mini](mini.md) and [pi](pi.md) separately.
The oracle and stock Terminus-2 use the container account, root by default
in the six inspected images. Check that separately if an image changes
user. A root success cannot establish access for Worker, mini or pi.

The [original review](../../results/harbor-account-controls-535.json) covered
48 Terminal-Bench overlays and five QuixBugs overlays. The table includes
the subsequent pMARS rehearsal.

| Task | What the extra control establishes |
| --- | --- |
| `fix-git` | Switch branches, commit with the fixture identity and recover the same commit and marker in the verifier. |
| `merge-diff-arc-agi-task` | Fetch both bundles and preserve a new commit and a second ref across transfer. |
| `sqlite-with-gcov` | Install a dummy executable on the dedicated PATH, resolve it in another shell and recover the same executable bytes in the export. |
| `build-pmars` | Extract Debian source offline and transfer both a marker inside the tree and a dummy executable installed under `/usr/local/bin`. |
| `pytorch-model-cli` | Run a dummy workspace CLI and preserve executable access and its digest. |
| `openssl-selfsigned-cert` | Preserve mode 0600 and the contents of a private marker. |
| `headless-terminal` | Find Vim and open a pseudo-terminal. Only the file needs to survive transfer. |

The remaining overlays retain ordinary marker coverage. Check preinstalled
dependencies separately, such as R for `adaptive-rejection-sampler`. System
package installation stays unavailable to the tool account. A Python
standard-library solution can use a PTY without installing packages.
These checks leave task correctness, performance and the full set of outputs
to the verifier.

For future candidates, check importability from a fresh interpreter for
`build-cython-ext`, preservation of each required ref for `git-multibranch`,
and service lifetime and connectivity for `kv-store-grpc`. A child started
in one Worker shell is reaped before the next call. Establish where a service
must run before admitting that task. Keep system paths and networking protected.

### Alternative files in a transfer

For `modernize-scientific-stack`, Harbor attempts to collect the script and both dependency files. Either dependency file satisfies that part of the transfer. Observatory shows the choice separately from the script and from upstream reward. A failed copy counts as an absent alternative only with a matching final Docker missing-file diagnostic and another collected choice. Other copy errors remain visible, even when the choice was satisfied.

The overlay's `one_of` list travels in `build/<task>/overlay.json`. The outer runner records the paths and task checksum in `export-contract.json` alongside the trial result. The original climate preparation has an explicit checksum binding in the reader. To review, compare that binding with `result.json`, then inspect `artifacts/manifest.json` and `trial.log`. A collected file can still have incorrect contents. The reader leaves Harbor’s manifest and grading untouched.

## Run one warm attempt per task

On **Skaia only**, use the Lab dev shell with its configured storage roots, model weights, inference backend, GPU service controls and memory guard. Check active clients and record service state before launch. This example runs Worker on the Coq task prepared above. `pair.py` uses metadata verification for previously hashed weights. Verify the selected profile in full before first use with `python scripts/lab.py registry verify --profile qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio`. Use a fresh label and receipts directory. Size the outer timeouts for setup, all trials, verification and cleanup.

```sh
label=coq-worker-001
receipts="$LOCAL_HARNESS_ROOT/runs/h78-$label"
py="$PWD/.venv/bin/python"
"$example/supervise" "$label" -- \
"$py" scripts/with_background_released.py --output "$receipts/background" --command-timeout 2800 -- \
  "$py" scripts/with_speech_released.py --output "$receipts/voice" --command-timeout 2500 -- \
  "$py" scripts/with_ollama_released.py --output "$receipts/ollama" --command-timeout 2220 -- \
  "$py" scripts/with_memory_scope.py --output "$receipts/memory" --memory-max-gib 48 \
    --minimum-available-gib 48 --command-timeout 2040 --shutdown-timeout 90 \
    --require-inherited-gpu-lock --whole-command-global-guard -- \
  "$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label" prove-plus-comm worker
```

[`supervise`](supervise) starts a transient systemd user service. The command
returns once the outer wrapper starts. **Launch success says nothing about
trial success or restoration.** Keep the checkout and inputs fixed until the
service finishes. To run in the foreground instead, omit the `supervise` line.

The final arguments to `pair.py` choose what runs.

- `prove-plus-comm worker` runs one Worker. Substitute `terminus-2` or, after [pi setup](pi.md), `pi`. Omit only the runner to run Worker then Terminus-2 on one resident backend. Omitting the task selects a different historical schedule.
- Use `--profile` and `--seed` to select a model and seed. The defaults are the Qwen3.8-27B RANA-layout profile and seed 19550. Check [runner compatibility](worker_profile.py) first. Some profiles require an explicit `worker`.
- For text Glimmer, choose `--profile muse-glimmer-15-int4-b13494-32k-high-dflash7` and specify `worker`, [`mini`](mini.md), `pi` or `terminus-2` explicitly. The [client pilot](clients.md) also accepts `rlm`, `oc1` and `oc2` on its two prepared tasks. All request the registry sampling settings. Terminus-2 routes them through LiteLLM. Inspect `sampling.json` for backend observations. Scored Terminus requests have no direct wire capture.
- Worker can run distinct prepared tasks on one resident backend. Append `--also-worker-task NAME` once per additional task. Each gets the same profile, seed and overrides, a fresh warm-up, isolated workspace, trial directory and verifier. This excludes native layouts and starter commands. Keep the task order with the results because backend cache state can carry over. See the [Python panel](quixbugs.md#prepare-the-python-suite).
- To change tasks, prepare the new name first and pass that name in place of `prove-plus-comm`. Keep the same preparation across arms. If a pair stops early, rerun only the outstanding runner with a fresh label. Record the reload.

### Follow a detached panel

Start outside any existing GPU lease. Put the **entire** restoring command
under the service, including service gating and memory supervision. For a
panel, replace the last command with one trusted driver that runs the trials
serially. Use a fresh label and output tree. Register that tree with
Observatory before launch. A lost terminal need not interrupt the service,
but this requires a running user manager. It does not protect against a
reboot or loss of the manager. The service inherits the manager’s environment
and selected dev shell paths. Keep credentials out of the command line.

```sh
unit="harness-lab-panel-$label.service"
systemctl --user status "$unit"
journalctl --user -u "$unit" -f
```

Leaving the journal stops only the viewer. To cancel the whole transaction,
use `systemctl --user stop "$unit"` and allow the outer wrapper to unwind.
For a single Worker trial, prefer the [Maintainer stop request](#stop-one-worker-and-let-harbor-grade-it).
The same unit name cannot start twice while active. Once a successful unit
disappears, check its journal and receipts before considering another launch.

Inspect the trial’s `result.json` separately from the following records
under `$receipts`. Check memory cleanup (`memory/result.json`,
`cleanup.verified`), Ollama residency if changed (`ollama/result.json`,
`restoration_verified`), speech (`voice/result.json`, `states_verified`)
and background clients (`background/summary.json`, `restored`). If any expected
receipt is missing or inconclusive, first establish live ownership, verify
cleanup and check for active clients. Follow the recorded `recovery-plan.json`
for each affected wrapper. Never launch a second panel or restore over a
surviving job.

### Use an existing endpoint

On another host with an **operator-owned compatible endpoint**, the controller can run a single trial directly. Set `endpoint` to its loopback URL, match the server to the chosen profile and use a new trial name. The operator owns device reservation, backend lifecycle, resource limits and restoration on this path.

```sh
env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" \
  HARBOR_SMOKE_ROOT="$HARBOR_SMOKE_ROOT" HARBOR_TELEMETRY=0 \
  LITELLM_LOCAL_MODEL_COST_MAP=True OPENAI_API_KEY=local-placeholder \
  "$HARBOR_SMOKE_ROOT/.venv/bin/python" "$example/trial.py" \
  prove-plus-comm worker coq-local-001 "${endpoint:?set a local endpoint}" \
  --prepared-images --task-timeout
```

A named task in `pair.py` uses its declared agent timeout. Direct `trial.py` uses a 600 s smoke limit unless you pass `--task-timeout`. The [native layout pilot](native-layout.md) has its own budget. Compare the agent and verifier phases in `trials/NAME/result.json` separately from model load, warmup and whole-trial time.

## Run Worker on the same images

Worker’s warmup sends its tools, system prompt and public task and discards a one-token generation. The agent uses an unprivileged account. Files in the workspace and `/tmp` persist between calls in this container. The supervisor reaps descendants after each shell command. Check `agent/worker/effective-config.json` for the resolved limits.

Worker’s defaults depend on the agent phase ceiling. A response can request several tools. Checkpoints count toward the cumulative generation allowance and preserve the original deadline.

| Agent ceiling | Requests | Tool calls | Generated tokens | Context resets |
| --- | ---: | ---: | ---: | ---: |
| Below 900 s | 128 | 128 | 196,608 | 12 |
| 900 s or more | 256 | 256 | 196,608 | 12 |

These are ceilings across the attempt. The model’s per-request context capacity and the checkpoint trigger stay the same. See [a late repair on regex chess](regex-chess.md#which-budget-got-tight) and [a write followed by a skipped summary](torch-mips.md). Record any overrides to `--worker-request-limit`, `--worker-tool-limit` or `--worker-total-tokens`. A token override changes only the cumulative allowance. Use [the earlier adapter](https://github.com/othercriteria/harness-lab/tree/9214c22/examples/harbor-terminus) to reproduce eight resets below one hour or ten for longer tasks.

On [qualified Inkling profiles](worker_profile.py), Worker streams replies and interrupts repeated reasoning. It retries with a warning and keeps the prefix through one copy when it fits. Use `--no-worker-reasoning-loop` for a blocking control. [Detection and recovery](reasoning-repetition.md#running-the-online-detector)

Worker and [pi](pi.md#let-pi-see-a-workspace-png) can [inspect PNGs on selected tasks](vision.md#run-it). Select a vision profile explicitly. Both runners default to text.

### Synchronous shell timeouts

Harbor Worker gives `bash` and `run_checks` 10 seconds by default. Pass an integer `timeout_seconds` from 1 to 120 for a particular command, for example `{"command":"make test","cwd":".","timeout_seconds":45}` with `run_checks`. Use `cwd="."` for the workspace root. Harbor also accepts its configured container path (often `/app`) and subdirectories. Check receipts use the corresponding workspace-relative directory. At dispatch the controller sets aside five seconds for cleanup and returning control, plus up to eight seconds for a handoff. A one-second shell command can still start with six seconds left. Below six seconds the controller declines the command. Each command in a batch gets a fresh calculation. A command can finish early. An inner shell utility such as GNU `timeout` can also stop it earlier. When the supervisor reaps descendants, Worker receives their count in the same observation. A shell-printed PID cannot be used to continue that job on a later call. Worker sees the recorded `wall_seconds` for every executed shell command alongside its `command_budget`. The clock includes shell startup and descendant cleanup inside the container. The agent deadline also charges the Docker round trip.

A tool wall limit returns partial output with `exception_info=tool_wall_limit`. A command declined at the reserve returns `agent_time_reserve` and creates no check evidence. [Tool timeout audit](../../results/harbor-tool-timeout-audit-041.json)

When another tool call is available, `command_recovery` in the observation suggests checking partial effects and trying a smaller foreground probe. After a wall stop it gives a `timeout_seconds` example only if a longer command could fit at that moment. After verified descendant cleanup without a supervisor stop it warns against waiting for the ended job. This guidance leaves the recorded check intact. Worker still decides what to run and the controller recalculates the allowance at dispatch. [Decision replay and limitations](../../results/command-recovery-429.json)

### The last context window

After the last allowed reset, Worker gets a one-time warning when the measured context has at most 8,192 tokens of room left. The warning distinguishes this shared space for replies and tool results from the remaining generation allowance. The adapter skips the warning if it would leave fewer than 1,024 reply tokens or exceed the request byte limit. The original deadline, call counts and cumulative token budget still apply.

[Why leave time for a quick save and keep the reset limit?](final-turn.md)

### One long command on the WordNet starter

For the `query-optimize worker` experiment, append `--starter-bash sync` or `--starter-bash async` to the single-runner `pair.py` command. The default is `off`. Either option adds one `starter_bash` call for the entire attempt. It has up to 660 seconds within the remaining agent deadline, with the same five-second reserve. Ordinary Bash and `run_checks` keep their usual limits. Verifier settings stay the same.

The command runs under a second unprivileged UID in the task container, sharing its CPU and memory limits. Before the attempt the adapter copies the original database, query and runtime into a separate root. The shell can write scratch files under its own `/tmp`. It sees neither the live submission nor `/proc` or `/dev`. Print the rows to stdout to preserve them. Redirecting them into a file under the separate `/tmp` leaves the main shell without those rows. The supervisor publishes the captured stdout as text at `/starter.stdout` in the main container after exit. The combined stdout and stderr cap is 128 KiB. A stopped command can leave incomplete output. Check the terminal status before using it.

In async mode the Worker can keep working. Call `starter_job` alone with `{"handle":"starter-1","wait_seconds":30}` to wait up to 30 seconds, omit the wait to poll or pass `"cancel":true` to stop. Polls can show the first output fragment. The call's wall time measures the wait and controller work. Job age measures time since dispatch through observation, which can include a delay after exit. The terminal receipt separately records command wall time. A subsequent tool result can carry the completion notice automatically. A checkpoint preserves the same job and budget. Finishing the attempt closes the control pipe and cancels outstanding work. The container supervisor enforces the command deadline even if the controller disappears. Harbor owns final container teardown.

Inspect `agent/worker/tool-*.result.json` for individual calls, `tool-*.starter.json` for automatic notices and `starter-terminal.json` for the terminal receipt. The original observations show what reached the Worker. A receipt recorded only during teardown supplies no evidence that the model saw the result.

## Follow a Harbor trial in Observatory

A trial’s badge shows which recorded limit ended it, such as the request ceiling, context capacity or verifier deadline. Campaign totals count these exits separately from format-retry stops and trial errors. The verifier reward and raw exception remain available even when the agent stopped early.

Worker can report `RepeatedFormatError` after consecutive length stops. Observatory checks the configured retry window. A **Context cap** event means the backend reported a length stop at the measured context allowance, strictly below the reply budget already constrained by the per-request, total and any checkpoint limits. When every retry matches, the trial counts as a limit stop. Ties and missing cap evidence leave the cause open. When every reply instead has a recorded reasoning loop interruption, the badge reports those interruptions. Mixed or incomplete evidence retains the generic format-retry label.

From the Lab checkout, point Observatory at the experiment directory containing Harbor’s `trials/`. The setup command creates this directory before preparing the images, so the viewer can list the panel before the first scored attempt starts. You can repeat the option to include earlier experiments.

```sh
python3 -S scripts/observe.py --harbor "$HARBOR_SMOKE_ROOT"
```

When both a parent campaign and its recovery directory are registered, search for the parent name to find both. The recovery appears as `parent/recovery`. To open it directly, append `?run=parent%2Frecovery` to the viewer address. A Worker can appear as soon as Harbor writes its trial lock. Its prefix warmup shows the request until a completion receipt arrives, then shows the elapsed time and prompt tokens. A request alone cannot establish that the model is still running.

Open the printed loopback address. [Sign in](../../docs/operations.md#watch-the-outer-harness) as `lab` using this viewer’s password file. **Follow newest** selects the latest scored attempt. Each trial lists its runner and model. Worker rows show model requests, tool calls, checkpoints and structured handoffs. Terminus-2 rows show the native trajectory as Harbor publishes it. Expand a turn to see its terminal actions and observed output. **Diff & verification** shows Harbor's upstream reward. Agent and verifier times come from Harbor's phase records. A failed or interrupted attempt stays visible even when it earned a numeric reward. The original Terminus trace lives at `agent/trajectory.json`. Scripted controls are available in the trial directories.

When Harbor records an agent deadline and the final Worker request left a stream, expand **Recorded reasoning before Harbor deadline**. Observatory reads the archive on demand and shows reasoning from intact frames. The detail reports a trailing partial frame if present, the backend timestamp on the last intact frame when available, and Harbor’s separate agent phase end. Exact completion-token usage remains unknown. Detector interruptions continue to show reasoning through their recorded trigger.

### Compare Terminus-2 output counts

On a completed trial, **Harbor output tokens** preserves the controller’s count.
**Server output tokens** covers the scored generations in the byte range recorded
in `sampling.json`, excluding the verified one-token warmup. The two counts
overlap. Never add them. If one generation filled the context window and
Terminus retried, **Output tokens missing from Harbor** shows the difference
and that generation’s decode time. Agent time already includes this work.
[See the Glimmer replay](glimmer-replay.md#a-successful-retry-can-hide-substantial-cost)

The comparison is an inference from an owned single-slot server. There are no
shared request IDs. Observatory checks the ordered prompt and output lengths
against every native agent step. It also checks usage totals and counts the
episodes and request timings.
Attribution also requires a server truncation marker, a controller length
warning and a subsequent matched turn. **Unknown** means the evidence was
insufficient. Examples include interrupted trials, summaries, ambiguous extra
calls, older log formats and missing receipts. Only the selected trial reads
server diagnostics, capped at 4 MiB and 512 calls including warmup. The trial
log and individual JSON receipts each have a 256 KiB limit. The native
trajectory has a separate 16 MiB limit.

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

Use this on a trusted local filesystem with advisory locks and hard links. The host records the requester’s UID and declared identity. The identity is a label, not authentication. Keep secrets out of the reason. No web endpoint accepts stops. Warmup, scripted controls, mini, Terminus-2 and pi do not expose a Worker lease.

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

### Track a benchmark run

For a fresh QuixBugs or DABstep package queue, [freeze and run one pass](quixbugs.md#freeze-and-run-one-pass) to create the declaration automatically.

A Harbor panel can contain unrelated experiments. To track a planned Worker queue in one panel, bind its existing `freeze.json` once. Choose a short scope label that explains the selection. You can do this before dispatch or retrospectively on an intact freeze. The label alone cannot establish when the plan was written.

```sh
poe harbor-benchmark "$HARBOR_SMOKE_ROOT" --declare "QuixBugs · Python"
poe harbor-benchmark "$HARBOR_SMOKE_ROOT"
```

The first command creates `benchmark.json` beside the freeze. Both commands print the same ledger that Harbor Observatory shows above the trial metrics. Expand the summary to see coverage, phase totals and the ordered queue. Select an attempt to open its trace. The campaign selector counts **valid binary upstream rewards** out of scheduled attempts. A zero counts toward coverage. Stops overlap with rewards. An agent can time out and still earn a one. Clean submission, independent checks and Maintainer acceptance require separate review.

The private freeze needs these fields. The following single-task example uses placeholder digests.

```json
{
  "dataset": {
    "name": "example/suite",
    "version": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "task_count": 80
  },
  "tasks": {
    "first": {
      "pin": "example/first@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "task_checksum": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
    }
  },
  "cells": [
    {"task": "first", "label": "batch1", "runner": "worker", "profile": "low", "seed": 42}
  ]
}
```

Use the package pin and the prepared task checksum from the controls. Multiple seeds can share a task. Each cell needs a unique trial name `h79-TASK-LABEL`. The viewer checks the recorded Worker configuration and result identity against the queue. Undeclared retries appear as extras and cannot replace a failure. Controls are excluded. Missing, unreadable, mismatched and invalid receipts remain visible. A changed freeze disables the aggregate. The declaration binds a file by SHA-256 and grants no dispatch authority. It does not authenticate the producer, validate image placement or audit sampling.

Phase totals include recorded times for the scheduled slots, including failures, with separate counts for incomplete clocks. Whole trial uses the monotonic timing receipt. Client includes warm-up and whole trial. Neither includes model launch or CPU preparation. Avoid adding nested durations together. See [QuixBugs](quixbugs.md#where-the-time-went) for the outer wall clock.

### Watch additional panels at the same address

Use a registry when the set of Harbor experiments will grow. Choose a file in an operator-owned directory outside the task and Worker workspaces. The following commands assume an existing prepared panel with a real `trials/` directory. Registering a panel makes its supported trial evidence readable by every signed-in client of this viewer. [Observatory audience](../../docs/review-disclosure.md#who-can-open-observatory)

```sh
registry="$LOCAL_HARNESS_ROOT/observatory/harbor-panels.json"
mkdir -p -m 700 "$(dirname "$registry")"
poe harbor-register "$registry" "$HARBOR_SMOKE_ROOT"
python3 -BS scripts/observe.py --harbor-registry "$registry" --port 8766
```

For each subsequent experiment, run `poe harbor-register "$registry" /path/to/prepared-panel` from the Lab dev shell. The standalone equivalent is `python3 -BS -m harness_lab.observatory.harbor_registry "$registry" /path/to/prepared-panel`. The next browser refresh picks up the panel. An empty prepared panel shows “No observed attempts” until a scored trial appears. Scored trials can appear before a reward is recorded. Controls are filtered out of the scored catalog.

When migrating an existing viewer, register each of its current `--harbor` roots in the same file first. Start a second viewer on `--port 0` to check the list, then switch the usual listener to the registry. Keep the old invocation available until the usual address serves its previous panels. Repeated registration of the same root leaves the file alone. A failed addition preserves the previous registry. If a manual edit is unreadable, a running viewer reports the error and serves its last valid catalog until the file is repaired. A cold start requires a readable registry. The fixed, repeatable `--harbor` option remains available for one-off views.

## Which sampler ran?

After a model trial, open **Setup & restoration → Frozen configuration** in Harbor Observatory or read `trials/NAME/sampling.json`. Compare `warmup.requested` and each group under `scored` across runs. The receipt groups consecutive identical requests by their sampler fields and seed. The underlying request files also record output limits, tools and reasoning controls. The registry alone cannot tell you what an adapter sent.

Harbor keeps two Worker policies for continuity with earlier runs. Both use the trial seed separately.

| Worker policy | Profiles | Sampling sent on warmup and scored calls |
| --- | --- | --- |
| `temperature-only-v1` | Qwen3.8-27B and the five b12966 Inkling profiles | Temperature 0.6. The backend supplies the other values. |
| `registry-v1` | All other [admitted Worker profiles](worker_profile.py), including GPT-OSS | The entire registered sampler, as on the native Lab ladder. |

The `registered` field preserves the profile's sampler. For Worker, mini and pi, `requested` comes from the captured chat bodies, which document attempted dispatch even if a request fails. With `pair.py`, `backend.common_values` shows values reported consistently by llama.cpp within this client's server log byte range, at log precision. Only when the warmup and contiguous scored captures account for every sampler block does `inherited` identify observed values omitted from the request. `effective_unknown` lists unresolved fields. A standalone endpoint has no owned server log.

Terminus-2 records the direct warmup and configured LiteLLM options. Treat its actual scored requests as unknown. Controls make no model calls. [Two Coq receipts and the sampler audit](../../results/harbor-sampling-135.json)

## Prepare another task

Select the deliverable paths from the [overlay registry](overlays.toml). For example, `prove-plus-comm` transfers source and a compiled proof. For pip dependencies, the default preinstalls packages. Use `--stage-wheels` to make the agent perform the installation offline. Keep the chosen mode fixed across arms.

To investigate another Terminal-Bench 2.1 task, run `poe harbor-setup "$HARBOR_SMOKE_ROOT" TASK --inspect-image`. It verifies the package, pulls the tag named in its manifest and reports the image digest, working directory and upstream artifact declaration. Use `--fetch-only` to inspect the package without pulling its image. Fetch-only also accepts public packages as `org/name@sha256:<digest>`.

For a task using the standard pytest verifier, pin the discovered digest in the registry, select the outputs the verifier needs, and list any extra agent-side packages. Preparation checks the pinned image's work directory against the expected path (default `/app`). Harbor receives the selected paths as trial artifacts. Use a fresh bulk root for each preparation. New preparations get distinct Docker tags, so a rebuild can coexist with earlier images. Use `--controls-only` to repeat the three checks with fresh trial IDs. Tasks with a different verifier command, special setup or a repository-aware transfer probe still need explicit code. Read the upstream verifier wrapper before admitting a new entry.

### Offline package installation

New offline overlays set `PIP_NO_INDEX=1` and `PIP_DISABLE_PIP_VERSION_CHECK=1` in the solver and verifier environments. Explicit task settings take precedence. The default takes effect after the image build. It leaves wheel paths alone, including `PIP_FIND_LINKS=/opt/wheels` for staged dependencies. Existing preparations retain their recorded settings.

Worker’s prompt describes the package and transfer limits before the first tool call. Only the overlay’s declared artifacts reach the fresh verifier. A package installed in a user directory during the attempt can help with local checks, but the verifier will need its own copy.

Pip can still install a local wheel. A package missing from an offline image may produce “No matching distribution found” even if it exists on PyPI. Check installed packages and local wheels before planning around an extra dependency. Network isolation is enforced separately. See `agent-boundary.json` for the initial egress policy and observed pip flags. The pip record accepts only these two flags with values of `0` or `1`.

A pipeline such as `python -m pip install PACKAGE 2>&1 | tail -2` normally returns the status of `tail`. Use `set -o pipefail` in the same shell when the install status matters, or run the install directly and check the import in a fresh process. Changes made inside the solver container do not modify the verifier image.

See the [eigenvalue rerun](largest-eigenval.md#offline-rerun) for install timings and the effect on delivery.

### Numerical thread pools

A one-CPU Docker quota can leave all host CPUs visible to numerical libraries. On the reference workstation, NumPy and SciPy tried to start separate pools sized for 48 CPUs. The optimizer import failed under Worker's process limit even though importing the top-level packages worked.

For tasks marked `numerical_threads = 1` in [the overlay registry](overlays.toml), new preparations add `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` at container startup for Worker, Terminus-2, pi, the oracle and the separate verifier. The first setting covers the pthreads OpenBLAS builds here. The second also controls PyArrow's default CPU pool. These are library defaults. A command can override them, and the adapter preserves explicit task environment variables. CPU quotas and process limits still apply.

New one-CPU overlays that install Tesseract also set `OMP_THREAD_LIMIT=1` unless the task already specifies a value. This affects `code-from-image`, `extract-moves-from-video` and `gcode-to-text`. Tesseract can start several threads even with `OMP_NUM_THREADS=1`. See the [video timing check](visual-tasks.md#video-transcription).

Check the prepared `task.toml` for both environments and `agent-boundary.json` for the agent container's numeric settings. Reusing an old preparation, including with `--controls-only`, retains its old environment. Use a fresh root to pick up the new defaults and record the changed task checksum. For a new numerical task, check an actual solver or matrix operation under the task limits before selecting a pool size. [Distribution search rerun](distribution-search.md#numerical-thread-rerun)

## Experiments by question

For the Terminus pacing experiment, append `--completion-aware` to a single Inkling Terminus-2 launch. This opt-in adapter can shorten the wait after a command returns. Compare requested and observed waits in `agent/terminal-waits.jsonl`. [Pacing experiment](large-scale-text-editing.md)

| Question | Examples and measurements |
| --- | --- |
| How do seven harnesses approach the same source build? | [Headless pMARS and debugger replay](build-pmars.md) |
| Does the installed binary actually generate coverage? | [SQLite, unprivileged installs and stale counters](sqlite-with-gcov.md) |
| What changes when nine runs all pass? | [Four models modernize a climate analysis script](climate.md) |
| Does the benchmark's own solution predict the right tokens? | [GPT-2 in under 5,000 bytes](gpt2-codegolf.md) |
| Does a submitted program read the supplied model weights? | [MNIST CLI and changed weights](pytorch-model-cli.md) |
| Can Worker test multi-process training on a single GPU workstation? | [CPU ranks and gradient checks](torch-parallelism.md) |
| When would an earlier reset interrupt useful work? | [Two long writes and a short finish](torch-mips.md) |
| Should a reset preserve recent edits and failed probes? | [Checkpoint evidence and exact fit](checkpoint-evidence.md) |
| What survives a skipped summary or several resets? | [Replaying four Worker checkpoints](checkpoint-replay.md) · [Budgets, evidence and skipped results](checkpoint-budgets.md) |
| What can repeated output tell us that repeated commands miss? | [Reconstructing a renderer and testing Core War programs](renderer-corewars.md) |
| What does a Bash-only agent give up? | [Glimmer with mini-SWE-agent and Worker](mini.md) |
| Does more reasoning help? | [Glimmer low and high against Agnes on three harder tasks](harder-worker.md) |
| How much work does a successful run hide? | [Glimmer with Worker, pi and Terminus-2 on three earlier tasks](glimmer-replay.md) |
| What survives artifact transfer? | [Native layout](native-layout.md), [certificates](verifier-modes.md), [Git merge](arc-merge.md), [branch and handoff audit](arc-sweep.md) |
| What can a numerical score miss? | [Simulation speed, a Bayesian intervention and image reconstruction](scientific-tasks.md) · [Replay two undetected errors](scientific-tasks.md#replay-the-bayesian-controls) |
| Can a local model use images? | [Reading a chessboard and rendering G-code with Worker and pi](vision.md#what-changed-on-chess) |
| Can the model turn a visual judgment into code? | [Detecting takeoff and landing in two hurdle videos](hurdles.md) |
| Can pi recover from a cutoff? | [Shell feedback, one restart and a second cutoff](pi-recovery.md) |
| How did recent local models handle new tasks? | [Interactive terminals, rejection sampling and invoice extraction](winter-intake.md) |
| What did the verifier miss? | [One-line repairs](quixbugs.md#when-a-correct-edit-leaves-a-known-defect), [Chessboard reconstruction](chess-best-move.md), [calendar formats](scheduling.md), [SPARQL](sparql.md), [SQLite recovery](sqlite-recovery.md), [data merger](merger.md), [COBOL port](cobol-modernization.md), [ELF address maps](extract-elf.md) |
| How repeatable is a speed win? | [Replay fixed files and inspect the timing margin](timing-replay.md) |
| What changes a numerical verdict? | [Eigenvalue speed](largest-eigenval.md), [portfolio safety](portfolio-optimization.md), [distribution reproducibility](distribution-search.md), [batch padding](batching-scheduler.md) |
| What happens on difficult implementations? | [C4 resharding](reshard-c4-data.md), [self-hosting Scheme](scheme.md), [compression](write-compressor.md), [Fibonacci circuit](circuit-fibsqrt.md), [regex chess](regex-chess.md), [G-code](gcode-to-text.md), [WordNet query](query-optimize.md) |
| Does a different agent or model help? | [pi](pi.md), [heavier models](heavier-models.md), [Inkling effort](inkling-effort.md), [low effort across harnesses](inkling-low-cross.md), [Terminus waiting and Vim](large-scale-text-editing.md) |
| When does more work pay off? | [Repeated commands](repeated-actions.md), [reasoning loops](reasoning-repetition.md), [Worker recovery](worker-recovery.md), [productive recovery](productive-recovery.md), [decision probes](worker-decision-probes.md) |

The [original study log](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#terminus-2-results-on-the-reference-workstation) preserves the Git-based preparation and early results, including Coq, Raman, regex, TeX and certificates. Use that revision to interpret those experiments.
