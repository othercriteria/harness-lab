# Which Harbor clock ran out?

Use the task-declared agent and verifier limits when comparing with another Terminal-Bench run. For a workstation latency question, report the whole Harbor trial beside the agent phase and state whether weights and prompt were warm. For a dispatch-to-verified-result promise, also time the caller from dispatch through the availability of the verified result. Each clock answers a different operational question.

New paired runs also write a client-side receipt around the controller subprocess. It includes interpreter startup, image checks, prompt warm-up, the trial and client exit. Backend load stays separate. A CPU no-op run measured 32.124 seconds from dispatch to client exit and 30.909 seconds around Harbor. The four scored replays predate the client timer and report the independent Harbor timer only. Across the four scored trials and four clock-boundary controls, the independent measurement around Harbor agreed with its whole-trial timestamps to within 0.007 seconds. A final scripted Worker run exercised context recovery, artifact transfer and the 900-second configuration on the updated controller.

The original smoke gave both agents 600 seconds. On `cancel-async-tasks`, Terminus requested completion, received a confirmation prompt and entered summarization. Harbor recorded an agent timeout at 600.004 seconds, then graded the transferred file in a 30.615-second verifier phase. The whole trial took 646.412 seconds. The reward of zero was valid and five of six upstream checks passed. Worker submitted under the same cap and also earned zero. [Original results](../../results/harbor-followup-smoke-001.json)

## Short-task replay

| Task | Agent | Earlier agent time, 600 s cap | Replay agent time, 900 s cap | Replay verifier phase | Replay whole trial |
| --- | --- | ---: | ---: | ---: | ---: |
| `fix-git` | Worker | 40.3 s | 172.5 s | 16.1 s | 206.3 s |
| `fix-git` | Terminus-2 | 157.7 s | 101.6 s | 17.5 s | 134.9 s |
| `log-summary-date-ranges` | Worker | 91.7 s | 59.7 s | 16.8 s | 95.7 s |
| `log-summary-date-ranges` | Terminus-2 | 107.6 s | 100.2 s | 17.0 s | 133.1 s |

All eight artifacts across the two timing conditions earned an upstream reward of one. Both replayed Git submissions retained both original tips on `master`. Both CSVs matched the earlier verified bytes. On Git, Worker took 16 model calls and 24 tool calls in the replay, up from eight and ten. The two initial model requests differed only in the stated allowance. The first commands already differed, and the replay inspected the commit graph and its ancestry more extensively. With one observation per agent, task and condition, the reversal in Git finishing order gives little basis for choosing an agent or inferring a ceiling effect. [Trial receipts and controls](../../results/harbor-timing-083.json)

## Where the pinned runner charges time

| Clock | Start and finish | Conditions in this panel |
| --- | --- | --- |
| Backend readiness and prompt warm-up | The controller starts the backend once, then sends one discarded generation before each trial | Outside Harbor trial time. The first scored request can reuse a different number of prefix tokens for each agent. |
| Whole Harbor trial | Harbor initializes the result on entry to `Trial.run()` and timestamps the finish after environment stop | Includes setup, log synchronization, artifact collection, grading and cleanup. The independent monotonic timer around `await trial.run()` also includes final result serialization and scrubbing. Image preparation, trial construction and human review are outside it. |
| Environment and agent setup | Harbor records separate phase timestamps for environment setup and agent setup | Task environment start/build allowance 600 s and agent setup allowance 360 s. Health checks and pre-agent hooks can add elapsed time between named phases. |
| Agent execution | Harbor timestamps the phase after the agent-start hook and applies `asyncio.wait_for` to the agent's run method | 900 s from each task declaration in this panel. The historical smoke explicitly selected 600 s. Phase setup and cancellation unwinding can make recorded elapsed time exceed the allowance. |
| Verifier phase | Begins before entering the separate verifier environment and ends after leaving it | 900 s applies to `verify()`. Starting that environment, uploading artifacts and tearing it down also appear in the recorded phase. An agent timeout can earn a valid reward if the verifier finishes. A verifier timeout leaves the reward unavailable. |
| Native Lab task | Starts at the caller's supplied monotonic dispatch timestamp (or native trial entry when invoked directly). The agent gets the smaller of its cap and the remaining task time after the verification reserve | Setup consumes some of the task clock. In-budget canonical and configured behavioral checks use the remaining time. Delegate dispatch, backend readiness and later maintainer review have separate receipts. |

In Harbor 0.27.0 a single-step agent with no task or override timeout can be unbounded. The schema default for verification is 600 seconds. For agent execution and verification, Harbor takes the trial override when set, otherwise the task value, applies any maximum, then multiplies by the phase multiplier or the global multiplier (default 1). The setup clocks resolve separately. The comparison examples support finite positive Worker ceilings. [Timeout resolution and phase boundaries](https://github.com/harbor-framework/harbor/blob/96c86af3bc6d7e92f21fc771d21273be4714c8e9/src/harbor/trial/trial.py) · [Single-step transfer and grading order](https://github.com/harbor-framework/harbor/blob/96c86af3bc6d7e92f21fc771d21273be4714c8e9/src/harbor/trial/single_step.py) · [Error policy](https://github.com/harbor-framework/harbor/blob/96c86af3bc6d7e92f21fc771d21273be4714c8e9/src/harbor/models/trial/error_policy.py) · [Native Lab deadline](../../harness_lab/runtime/trial.py)

Worker receives the same allowance in its local prompt configuration, request timeout and inner loop. Its inner timer begins after the controller launches the child and configures the loop. Harbor remains the outer deadline. The recorded Worker trials allowed 64 model requests, 128 tool calls and 10 seconds per command. They used a deadline-sensitive reasoning allowance. Current defaults are 128 requests and tools below 900 seconds, and 256 of each at longer ceilings. Terminus sends keystrokes to a persistent terminal. Its JSON command duration is capped at 60 seconds and represents time before observing the pane. A command can continue in the terminal. Completion confirmation, further inference, provider retries and proactive summarization all spend the same agent allowance. The comparison sets no separate Terminus model-request timeout. [Worker loop](worker_loop.py) · [Terminus command and completion loop](https://github.com/harbor-framework/harbor/blob/96c86af3bc6d7e92f21fc771d21273be4714c8e9/src/harbor/agents/terminus_2/terminus_2.py)

## Reproduce the clock boundaries on CPU

Use the pinned Harbor environment and the prepared `log-summary-date-ranges` images from the [follow-up smoke](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#reproduce-the-two-task-follow-up). Run from the Lab root with Docker available. Choose a fresh output path.

```sh
env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True \
  "$HARBOR_SMOKE_ROOT/.venv/bin/python" examples/harbor-terminus/timing_control.py \
  "$HARBOR_SMOKE_ROOT/prepared/log-summary-date-ranges" "$HARBOR_SMOKE_ROOT/timing-controls-001"
```

| CPU case | Agent phase | Verifier phase | Whole trial | Harbor result |
| --- | ---: | ---: | ---: | --- |
| Both finish | 1.103 s | 17.231 s | 33.551 s | Valid reward 1 |
| Agent exceeds 4 s | 4.001 s | 17.185 s | 36.387 s | Agent timeout, valid reward 1 |
| Verifier exceeds 4 s | 1.100 s | 19.185 s | 35.374 s | Verifier timeout, no reward |
| Both exceed 4 s | 4.002 s | 19.048 s | 38.216 s | First exception is the agent timeout, no reward |

The marker reached the separate verifier in all four cases. When both clocks expired, Harbor retained the first exception in `result.json` and recorded the subsequent verifier timeout in `trial.log`. Reading only the exception type would make the second and fourth rows look equivalent. Check `reward_valid` and the presence of a reward before aggregating.

In the ordinary control, a one-second agent delay produced a 1.10-second agent phase. After that hook, another 11.19 seconds elapsed before verification started. This interval contains log synchronization, artifact collection and agent-environment stop. A two-second verifier delay occupied a 17.23-second verifier phase including its environment and transfer. The caller measured 33.552 seconds around the whole trial. These receipts resolve the phase boundaries but do not allocate the inter-phase interval among its individual operations.

The scripted agent writes a marker to the declared artifact path and waits. A separate verifier reads it, waits and awards one point. This synthetic reward tests transfer and timing only. Each case saves the marker, the Harbor result and a monotonic clock receipt. Observatory lists scored Worker runs. CPU controls can be inspected directly in their output directories. In a scored Worker trace, an agent deadline, an unanswered request, a verifier exception and a numeric reward have separate evidence.

## Match conditions before comparing runs

- **Outcome and inputs.** Identify the benchmark revision, task selection, prepared task checksum, image identities, verifier assertions, reward validity, attempt count and retry policy. These examples grade transferred artifacts in a fresh offline container. Upstream tasks can use the original workspace and a different network or dependency setup. Reproduce the environment or declare the differences.
- **Compute and tools.** Keep hardware, inference binary, model bytes, context length, reasoning cap, sampling, effective tool limits and agent versions in the receipt. Here the task declares one CPU, 2 GiB of memory and zero task GPUs. Inference runs on the host RTX 4090. On the log-task Worker container, Docker reported a one-CPU limit, 2 GiB of RAM and a 4 GiB combined memory-and-swap limit. Its storage options were unset, so the task’s 10 GiB storage declaration alone cannot establish an enforced disk quota. The boundary receipt also records the observed image, mounts, privilege and network.
- **Latency.** Record task limits and overrides, setup, agent execution, verifier phase and whole-trial seconds. Record model load, prompt warming and first scored cache reuse separately. Preserve dispatch order, other host workloads and any guard stop. Use a caller-side clock when making an end-to-end latency claim. Matching a ceiling alone cannot establish equivalent environments or throughput.

## Replay the short model panel

The two fastest tasks in the earlier paired smokes were `fix-git` and `log-summary-date-ranges` by combined agent time. For an exact replay of the 600-second runs, reuse their prepared task directories and image identities. Prepare a fresh experiment root with both tasks under `prepared/`, the local log-task `build/log-summary-date-ranges/images.json`, the pinned Harbor `.venv` and a clean `controller-home/`. The reference run checked the original Linux/amd64 platform manifests for Git and the recorded local image IDs for the log task.

Use the [restoring GPU command](README.md#run-one-warm-attempt-per-task) with `pair.py "$HARBOR_SMOKE_ROOT" "$label" timing --exact-preparation` as its final invocation. Allow 4,300 seconds for the memory wrapper and successively longer outer timeouts (4,600, 4,900 and 5,200 seconds for Ollama, speech and background). Worker goes first on Git and Terminus goes first on logs. On newly built images, the individual `trial.py TASK AGENT NAME ORIGIN --task-timeout --prepared-images` entry point binds to the local preparation manifest for each task. Keep those repetitions under their own experiment identity.

## Agent shutdown on the reference workstation

On the chess task, Docker sent TERM to the agent keepalive after artifact collection, waited ten seconds and sent KILL. This time fell between the agent and verifier clocks. With Docker init as PID 1, TERM reached the keepalive and the container exited in 65–85 ms. We kept the same images, command, resource limits and stop grace period.

| Control | Between phases before → after | Whole trial before → after | Reward both times |
| --- | --- | --- | --- |
| Oracle | 11.36 → 1.25 s | 23.36 → 13.23 s | 1 |
| Empty | 11.44 → 1.32 s | 21.64 → 11.41 s | 0 |
| Scripted transfer | 11.41 → 1.60 s | 24.52 → 15.93 s | 0 |

The scripted Worker still reaped its own background child and transferred the marker. A separate WordNet rehearsal exercised an overlapping starter job, cancellation, a nonzero exit and cleanup on close. These are CPU controls. The change saves trial overhead without extending the agent allowance. [Events and phase times](../../results/harbor-agent-init-339.json)

## Agent processes and threads

Worker and pi both saw `ff_frame_thread_encoder_init failed` while extracting PNGs from a video. We reproduced the failure with a five-frame command. FFmpeg could see 48 logical CPUs. Linux applied the shell’s `RLIMIT_NPROC` to all threads charged to the same real user ID, including threads outside the container.

We ran FFmpeg in an offline container with one CPU of quota and a 128-task cgroup limit. A second container held 56 sleeping tasks. We checked that both test user IDs were unused before starting.

| Five PNGs at one frame per second | Peak tasks in FFmpeg container | Exit |
| --- | ---: | ---: |
| Per-user limit 128, no competing tasks, before and after | 100 | 0 |
| Same user as sleeping tasks, per-user limit 128 | 72 | 245 |
| Different user, per-user limit 128 | 100 | 0 |
| Same user and limit, one PNG encoder thread | 22 | 0 |
| Same user and limit, affinity restricted to one CPU | 6 | 0 |
| Same user, container limit alone | 100 | 0 |

The failed run had **zero cgroup denials**. The 72 tasks plus the 56 sleepers exhausted the per-user allowance first. This reproduces the mechanism. We do not know the exact occupancy during the original failures. A separate UID worked in the test, but assigning one globally unused UID per trial would require coordination across the host. Encoder flags address only FFmpeg, and affinity changes scheduling for every command. [Control and trial evidence](../../results/harbor-agent-pids-350.json)

New standard preparations give the agent’s main container **128 slots in total**. The count includes init, the keepalive, supervisors, shell commands, library threads and any overlapping starter job. The quota on CPU time and the memory limit still come from the task. The separate network helper has its own cgroup. Check its limits separately.

The controller checks Docker’s `PidsLimit` and the kernel’s `pids.max` before enabling the new policy for Worker and pi. The trusted setup records that check outside the writable workspace. Historical and native-layout runs without that marker keep the per-user limit. The image decoder still cannot create children. The Lab never raises a lower limit inherited from the host.

If thread creation fails, inspect the main service in `agent-resources.json`. A positive `pids.events.max` means the kernel refused at least one creation. A zero count cannot rule out a separate per-user or library limit. The agent can recover and submit a valid result after a refusal. A denial in the separate verifier has [different consequences](#verifier-resources).

Under deliberate saturation, a foreground timeout and cancellation of a starter job each returned the container from 128 tasks to the two idle processes. Each supervisor confirmed cleanup and a fresh shell worked. The starter runs as UID 10002 and the foreground job as UID 10001. The cancellation pipe is already open, which matters because a full container may be unable to launch another command.

## Verifier shutdown on the reference workstation

On one Git recovery trial, the upstream tests took 0.02 seconds and Harbor recorded 16.19 seconds for verification. Docker events placed a 10.01-second wait between sending TERM and sending KILL to the main verifier container, after result collection. The egress sidecar exited promptly. On the async cancellation task, pytest itself took about 12.8 seconds, so fixing container shutdown addresses only part of that task's verifier time.

Two paired CPU controls kept the images, network policy, reward checks, timeouts and separate verifier. Enabling Docker's init process in the verifier reduced the Git oracle's verifier phase from 16.23 to 6.38 seconds. The scripted transfer control went from 17.40 to 6.27 seconds and its submitted marker arrived intact. Both controls kept their expected rewards. With init, the main verifier exited within 0.08 seconds of TERM in both runs. Each agent and verifier still starts in a fresh environment. [Timing and shutdown events](../../results/harbor-verifier-shutdown.json) · [Docker stop semantics](https://docs.docker.com/reference/cli/docker/container/stop/)

New preparations use this setting for the separate verifier when the task has no verifier Compose definition of its own. Published trials keep the timings of their original preparations.

### Verifier resources

The verifier runs in its own Compose project. On the reference workstation Docker created system service cgroups outside the controller's memory scope. The agent's one-CPU quota did not carry over to grading. Lab overlays now set **2 CPUs, 4 GiB of memory, no additional swap and 256 process or thread slots** on the verifier main service. This allows headroom for pytest, compilers and numerical libraries while bounding, for example, allocation when decoding a malformed array. These are Lab defaults for the admitted tasks. They do not bound host-side artifact copies, disk use, the egress helper or the native-layout pilot. Review a task with its own limits or Compose services separately.

The controller requires local Linux Docker and readable cgroup v2 files. Before artifact upload it checks the verifier's kernel limits. Each trial records `agent-resources.json` and `verifier-resources.json` with Docker settings, cgroup and ancestor limits, peaks where available, denial counters and a check for leftover containers. These local records include service identities and cgroup paths. They omit environment variables. The helper is measured separately. Its kernel PID ceiling here was 309,080 and it had no CPU or memory cap.

If the verifier project reports an out-of-memory event or refused process creation, the adapter preserves raw logs and withholds a reward. Inspect the resource receipt even if Harbor reports an earlier agent exception first. CPU throttling and memory reclaim alone leave the score intact. Investigate resource errors separately before deciding whether to change budgets or reject an artifact.

The six reference, empty and transfer controls on distribution search and log summaries matched their historical rewards. Three additional probes put a grader under a 96 MiB, 16 PID limit. Each wrote zero. Only the healthy zero remained valid. The allocation and child-process probes each raised `VerifierResourceExhausted`. All nine projects cleaned up. [Control receipts and preparation digests](../../results/harbor-verifier-resources.json)

### Upgrade an existing preparation

Choose a new root and point the setup command at the trusted Lab preparation whose Docker image tags and IDs are still installed. This runs the reference, empty-workspace and scripted transfer controls on the derivative.

```sh
poe harbor-setup "$NEW_ROOT" fix-git --upgrade-verifier-from "$OLD_ROOT"
```

The existing `--upgrade-verifier-from` command now updates both services. It adds `environment/docker-compose.yaml` for agent init and the PID ceiling, upgrading an init-only file on the copy. It adds or upgrades `tests/docker-compose.yaml` for the bounded verifier when needed. The derivative records original file digests, changed Compose digests and image and artifact binding digests in `build/fix-git/derivation.json`. Use its new Harbor task digest when reporting results. The original trials retain their measured clocks. Custom agent or verifier Compose files require individual inspection. The native-layout pilot uses its own preparation path. For a fresh model comparison, point every harness at the same preparation.

We backported twelve existing Terminal-Bench preparations on the reference workstation. All 36 CPU controls kept their expected rewards and each scripted marker reached the verifier. Thirty controls had matching archived task digests and image IDs. Their median verifier-phase reduction was 9.87 seconds, with observed reductions from 7.70 to 10.41 seconds. The archived and upgraded controls ran at different times. The upgraded TeX verifier still took 56.8–57.9 seconds because its tests reinstall the compiler package and rebuild the document. The receipt lists original and derived Harbor lock digests for each task. [Preparation inventory and control timings](../../results/harbor-verifier-init-backports.json)

These twelve init-only backports are historical inputs to the upgrade command above. Use the published inventory to match the retained images and digest. The upgrade keeps that task's existing library settings. Prepare from scratch to pick up newer numerical defaults as well.

The paired launcher and single-trial entry check both Lab Compose files before model startup. For an explicit historical reproduction pass `--exact-preparation` to `pair.py` or `trial.py` and record the original digest. The CPU-only `--controls-only` mode also uses the existing files unchanged. Neither option silently changes the preparation.

## Did a long command spend its time computing?

Compare `wall_seconds` with `reaped_cpu_seconds`. The latter counts user and system CPU time for processes collected by the command supervisor, including waited-for descendants and forced cleanup. Parallel work can exceed elapsed time. Automatically reaped children can go uncounted. A separate starter has its own supervisor and reports its CPU alongside `command_wall_seconds` on completion. A wait for legitimate I/O, contention and a stalled protocol can all look idle.

Worker receives the number for calls lasting at least 5 seconds. Observatory shows it beside the elapsed time on long calls. The raw command receipt retains shorter measurements. In an isolated control, a blocked pipe reader used 0.012 CPU seconds over 6.011 seconds while a separate starter used 5.959 CPU seconds. A nested busy command used 5.908 CPU seconds over 6.041 seconds. Both foreground calls hit `tool_wall_limit`. A shell that waited for computation, slept and exited 124 had no harness stop reason.

We replayed Swift Inkling’s [first chess driver timeout](chess-best-move.md) with synthetic CPU values. With production field ordering, one of six low-CPU responses bypassed the driver. All six without CPU feedback, all six with high CPU and all six with low CPU plus a generic suggestion to check waits repeated the same reader with different search settings. An earlier field order produced one rewritten reader on the same low-CPU seed. No proposed commands ran. This supports showing measurements for diagnosis. It gives little evidence that an extra hint would save time. [Controls and 42 next-action probes](../../results/worker-command-cpu-338.json)

## Worker startup on short tasks

On Harbor 0.30.0, constructing a Worker imported LiteLLM just to parse the model name. Worker already connects to the backend owned by the Lab. Since `1f2d9b3`, the Lab passes Harbor’s `skip_model_parsing` for Worker and its scripted control. The model ID remains intact. The provider field now reads `harbor-skip-parsing`, a Harbor bookkeeping value. Other agents retain their existing provider handling.

A CPU replay ran the same prepared QuixBugs bitcount transfer control four times in fresh clients, first skipping lookup, then using it twice, then skipping again. All four transferred the marker and received the expected zero reward.

| Model name lookup | Client time outside the trial | Trial time |
| --- | --- | --- |
| Enabled | 4.69 s, 4.62 s | 15.78 s, 15.90 s |
| Skipped | 1.34 s, 1.36 s | 15.76 s, 15.77 s |

One live replay kept the same task digest, model profile, seed and warm-up. Both earned full reward. Client time outside the trial fell from 6.37 s to 3.23 s, including roughly 1.56 s of warm-up in each. Agent execution grew from 24.02 s to 27.09 s. End-to-end client times were 44.07 s and 43.76 s. This isolates a startup saving without establishing a stable improvement in total task time. The [40-task run](quixbugs.md#all-40-python-tasks) predates the change.

Docker startup remains substantial. In one sampled task, the longest common subsequence repair, both environments took about 2.9 s from creating the network sidecar to starting the main container. The second health probe reported ready about 2.38 s after creation. This interval includes policy initialization. The measurements do not establish how much of it can be saved safely.

## Offline sidecar startup

A fresh offline Docker trial starts two separate projects, one for the agent and one for the verifier. In Harbor 0.30.0 each sidecar truncates its allowlist **before** starting GOST, then runs a deny-all command that waits two seconds for a file reload. That wait matters when revoking live permissions. At first boot there is no previous list. [Upstream policy code](https://github.com/harbor-framework/harbor/blob/47efc985451cfd9f2a8708ad6162c3f999cecc41/src/harbor/environments/docker/harbor-docker-egress-control-sidecar/bin/network-policy) also has a fixed wait.

The [Lab derivative](offline_sidecar.py) checks the pinned source bytes, requires offline mode and an empty list, applies the original nftables rules, checks the table and waits for the live proxy listener. Only then can the original ready marker release the Compose health gate. Docker checks every 250 ms during the first second and every second thereafter. Use [Engine 25 or later](https://docs.docker.com/reference/dockerfile/#healthcheck) with Compose supporting `start_interval`. The live policy command, including its reload waits, stays intact. Harbor’s resolver and protocol exceptions still apply.

Look for `harbor_worker:FreshOfflineDocker` under `environment.import_path` in `config.json` and the actual sidecar image IDs in both resource receipts. The task checksum and main images alone cannot identify this change. Use a fresh suite root and repeat controls before timing a new panel. For old trials use the original revision or `--exact-preparation` with the historical preparation and stock `LabDocker`. The native-layout pilot retains its own adapter.

### Six paired CPU controls

On the reference workstation with Engine 29.10.2 and Compose 5.8.1, run GCD with nop, to-base with oracle and wrap with scripted Worker twice each. The order was stock, Lab, Lab, stock across three-task blocks with warm images. Mean milliseconds per task sum both projects where applicable. Rows overlap.

| Measurement | Stock | Lab |
| --- | ---: | ---: |
| Sidecar create to start | 531 | 531 |
| Start to policy ready log | 4,101 | 236 |
| Ready log to Docker healthy | 88 | 358 |
| Healthy to main start, including Compose scheduling | 1,064 | 654 |
| Total create to main start | 5,784 | 1,779 |
| Main kill to sidecar destroy | 805 | 818 |
| Verifier test script only | 365 | 355 |
| Harbor trial | 13,700 | 9,628 |
| Controller process wall time | 15,011 | 10,971 |
| Sidecar CPU | 532 | 464 |
| Main container CPU | 1,271 | 1,254 |

The trial savings ranged from 3,924 to 4,214 ms. Docker events and timestamped logs give the startup split. The readiness log follows marker creation. CPU estimates use the last readable cgroup v2 `usage_usec` sampled every 25 ms, excluding daemon and controller work and possibly missing the final interval. All 12 trials returned the expected rewards and clean resource receipts. This measures fixed cost with cached images. It excludes the first image build and model inference.

To recheck the gate after a pin change, use a disposable Compose project with the same sidecar and a sleeping main dependent on `service_healthy`. Compare `network-policy rules` and `show` against stock. In the disposable sidecar, delay the initial installer by two seconds, then in a separate project replace it with `exit 23`. The delayed main remained in `created` until healthy. The failed project returned a Compose error with the main never started. Rules matched and all projects were removed.
