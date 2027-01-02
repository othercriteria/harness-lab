# Operating the Lab

Use this guide for live native runs. For the [offline replay](../examples/replaying-worker-trace/README.md), [CPU package preparation](receiving-repository.md) or [portable developer checks](development.md), you can skip GPU setup. [Harbor](../examples/harbor-terminus/README.md) has a separate controller and preparation process.

## Environment

For developer tooling on x86-64 Linux, enter the pinned shell with `nix develop`. The flake supplies Git, Python, Node and the pinned quality tools. Live inference also needs local model weights and a compatible inference backend. Live recipes use a Linux user service manager with delegated cgroup v2 memory control and Bubblewrap. The host profile selects which other GPU workloads the operator manages. Verify the backend, service bindings and isolation on a new host before dispatch. [Host checks](../harness_lab/operator/doctor.py) · [Sandbox boundary](isolation.md)

For a host that manages its own flake, [consume a pinned GitHub revision](../examples/consuming-flake/README.md). The example shows how to retain the runtime packages across garbage collection and where setup needs writable space.

The dev shell supplies `bwrap` on `PATH`. When embedding the runtime, provide it on `PATH` or pass an explicit executable path to `Runtime`. If Bubblewrap is unavailable, the sandbox refuses to run.

### Choose the operator directories

Set both variables before entering the dev shell. Use dedicated absolute paths on storage provisioned for the experiment. Start with the CPU profile. For a GPU host, select the [appropriate profile](#select-a-host-profile) before live checks.

```sh
export LOCAL_HARNESS_ROOT=/srv/harness-lab
export BIG_MODELS_ROOT=/srv/model-store
export LOCAL_HARNESS_HOST_PROFILE=cpu
nix develop
python scripts/lab.py setup
python scripts/lab.py doctor --probe-write
```

- `LOCAL_HARNESS_ROOT` holds runs, session restoration records, delegated packages and jobs, verification receipts and the uv cache. Observatory reads `runs/` here. Setup checks the backing mount and creates `runs/`, `sessions/` and `cache/uv/`.
- `BIG_MODELS_ROOT` must exist and allow the operator to open or create `gpu-experiment.lock`. Put each pinned file at `$BIG_MODELS_ROOT/models/<artifact.id>/<revision>/<file.path>`, including the draft when the recipe declares one. The launcher verifies each file against its recorded size and digest. All launchers sharing a GPU must use the same physical lock file and experiment store so they also see outstanding jobs and restoration records.

The launcher locks the file under the configured model root and verifies inherited descriptors against that file. Check `gpu_lease` in the backend or memory scope’s `launch.json` for its path, device and inode at launch. A CPU-only memory scope records `null`. The descriptor number alone is process-local. Older protocols record the original workstation’s `gpu_lock` path. The pilot reports this separately as `historical_protocol_gpu_lock`. It has no effect on exclusion. Omit `gpu_lock` in new protocols and leave frozen files intact.
- The original defaults are `/bulk/dlk/local-harness` and `/bulk/dlk/big-local-models`, respectively. The original experiment directory retains its `slowdisk/bulk` mount check. With the original model-store default, profiles that historically placed weights in `/bulk/dlk/local-harness/models` still find them there. An alternate model store consolidates both layouts.

Use a private experiment directory. Run `setup` from a trusted checkout. It can install dependencies and update local files. [Command access](command-access.md) · [Handling private source](review-disclosure.md)

### Inspect local readiness

On a provisioned host, run this from the Lab root to check the selected profile without contacting PyPI. The direct Python entry point avoids entering direnv or fetching a Nix shell.

```sh
python3 -BS scripts/lab.py doctor --require-access
```

Doctor checks that the experiment directory exists, verifies its backing mount and asks Nix about the local store, overriding any remote store selection. If `storage_mount` fails, check the printed path before running setup. Only setup can use the parent mount to provision a missing directory. To stage an existing job, select the store where it ran.

GPU profiles add device and user service manager checks. Skaia also checks managed services and reads Ollama status directly on loopback. Ollama status is informational. Add `--probe-write` to test a temporary write in the existing experiment store or `--report PATH` to save a new JSON report.

To diagnose package access, add `--probe-package-network`. This queries PyPI for the pinned mini-SWE-agent release. It does not install anything or check for upgrades. By default the CLI prints `SKIP package_network`, the report records `observations.package_network.status` as `not_requested`, and `checks` omits that probe. When requested, its status is `passed` or `failed` and it counts toward the overall result. With `--require-access`, any failed check makes the command exit nonzero.

### Check evidence permissions

Doctor checks the experiment directory and known indexes without enumerating records. A new store can have missing indexes. `--require-access` tests host access independently of privacy. An operator can have access to an overly broad store.

For an inventory, run the following from a trusted shell. Add `--evidence-dir /absolute/path` for each scratch or staging directory to check its boundary. Keep the console and optional JSON report private because they include paths.

```sh
python3 -BS scripts/lab.py doctor --evidence-inventory
```

The inventory uses directory metadata and the modes of representative files (`package.json`, `request.json`, idempotency records and `inputs.json`). It reads no evidence contents. It examines up to 10,000 entries per index and prints up to three examples per index. It skips directory aliases and separate mounts below the configured root. `unknown`, `unrecognized` and `truncated` need investigation. Older layouts can lack a marker.

- `private` means the boundary grants no mode bits to group or other users. `protected_by_parent` relies on an owner-only ancestor. Recheck before moving a copy.
- `possibly_readable` flags a readable marker under permissive directories. `inspect` calls for a closer look even when that marker is private. Neither is proof of access by a particular account. Check ownership, traversal rights, group membership and ACLs separately.
- For historical data, first stop sharing the affected catalog, wait for jobs to close and check which users and services need the paths. Inspect the path components and ACLs. On a dedicated installation, restrict the narrowest confirmed operator-owned enclosing directory, for example `chmod 700 -- "$confirmed_job_directory"` on a verified real directory. Repeat for related package, run and scratch copies, then rerun the inventory and check operator access. A reviewed parent boundary can protect many records at once.
- Never recursively change a bulk root. It may contain shared leases, weights, executables or unrelated projects. Leave active jobs and shared locks untouched. Where access must be shared, agree on a migration or ACL plan first. [Viewer access and other disclosure limits](review-disclosure.md)

### Select a host profile

A fresh checkout can prepare packages, replay traces and run the CPU doctor with the host profile unset. Before probing or launching live GPU work, export the profile alongside the two storage roots, for example `export LOCAL_HARNESS_HOST_PROFILE=dedicated`. On the reference workstation, set `LOCAL_HARNESS_HOST_PROFILE=skaia` in the operator launcher or export it in the calling shell. Worker sees its usual isolated workspace.

| Profile | Intended host | What the operator can exercise |
| --- | --- | --- |
| `cpu` | Linux checkout without a GPU | Prepare a package, replay a trace, or run the CPU doctor. GPU session and campaign entry points refuse dispatch. |
| `dedicated` | One NVIDIA GPU available for exclusive compute | Check device and compute clients, take the shared lease, and run the memory supervisor, Worker and independent evaluator. The Lab manages zero background services. |
| `skaia` | The reference workstation | Gate the configured voice and background workloads for the session. The campaign verifies Ollama residency and restores it when needed. |

For a CPU demonstration, follow [the package preparation walkthrough](receiving-repository.md#try-the-path-on-cpu) or run `python3 -S examples/replaying-worker-trace/replay.py`. On a dedicated GPU host, provision a writable model root, run setup, then `python scripts/lab.py session probe`. An existing compute client or inference server blocks admission. Other schedulers can start work after a probe; reserve the device with its operator. The Lab also checks for conflicts during inference. A failed inspection or a missing Skaia helper never selects the dedicated profile automatically.

The dedicated native backend launcher requires Linux seccomp filters and enabled Landlock TCP support (ABI 4 or later) on native x86-64 or arm64. Run `python3 -BS -m unittest -v tests.test_backend_tcp` to check this on your operator host. A skip means the live restriction still needs verification there. Policy installation failures appear in the experiment’s `server.log`. [Dedicated job and host controls](dedicated-worker-authority.md)

Use `python3 -S scripts/lab.py pilot --list-profiles` to list model profiles. Substitute `--list-tasks` or `--list-protocols` to inspect the other catalogs. Listing requires no host selection. Add `--dry-run` to a complete pilot command to validate the selection and print the launch plan. Even a preview needs an explicit GPU host profile to select the guards.

The `gemma4-12b-b12966-16k` profile requires 36 GiB of available host RAM at admission. It uses the flake backend built by `nix build .#inkling-llama-server`. Stage the pinned Gemma Q4_K_M file in the model-store layout above. Invoke `python scripts/lab.py registry verify --profile gemma4-12b-b12966-16k` to hash it. Run a single standalone trial with the following command.

```sh
python scripts/lab.py pilot --profile gemma4-12b-b12966-16k --protocol mvp \
  --tasks config-overlay --output "$LOCAL_HARNESS_ROOT/runs/first-gemma-smoke"
```

This recipe is available for lifecycle checks. Qualify model performance separately on the tasks you plan to delegate.

For a delegated job select `apprentice-gemma4-12b-16k-v1` and follow the [session open, submit and close procedure](receiving-repository.md#dispatch-on-a-configured-workstation). Keep the storage roots and physical GPU lease consistent across launchers. A dedicated session records an empty service plan. Its job still requires independent evidence of supervisor, server, client and sandbox cleanup. Closing a session uses its saved profile; historical plans use the Skaia rules.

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

## Delegated work

Use the [receiving guide](receiving-repository.md#dispatch-on-a-configured-workstation) to register the package, open a session, submit, wait and close. Save the session and job IDs before leaving the terminal. For multiple assignments, keep one session and wait for verified cleanup between jobs. On Skaia, record the entry state of `gpu-voice` and `ollama-background` and verify restoration at session close.

A [delegated recipe](../configs/delegate-recipes-v1.json) binds specific model, protocol and runtime inputs. Registration and dispatch check dependency digests against the selected virtual environment. Changing model or configuration bytes on a new host requires a new verified freeze and recipe identity. [Prepare a package](../examples/preparing-worker-package/README.md) · [Choose inputs and checks](delegate-preparation.md)

## Stage a Worker submission for review

On the Worker host, give the staging command a closed job ID and a new directory under an existing parent. It verifies the frozen package and the original submission, reconstructs the public files with their execute bits, and prints the package, snapshot and artifact identities and changed paths. This works before an outer review has been written.

```sh
python3 -S scripts/delegate_stage.py "$job_id" ./candidate
```

To replay the version selected by a recorded acceptance decision, pass `--reviewed` and a different destination. For an acceptance with repairs the two trees can differ. Inspect the files as data and run candidate checks in the isolated evaluator. Staging leaves the checkout, review decision and application journal alone.

After applying the reviewed patch, run `python3 -S scripts/delegate_landing.py "$job_id"` to start a landing receipt. The JSON joins the frozen recipe and target files, request seed, recorded times, completion and checks, original artifact digest, accepted review and application journal. Inspect the output before publishing it. Add the receiving checkout's base commit, contribution scopes, verification performed outside the job and any repairs when preparing the credit trailers.

For a narrow post-application receipt, add `--disclosure-preview` to the landing command. Preview it locally before approving a destination. [Fields, recipients and limits](review-disclosure.md#preview-a-disclosure-locally)

### Ask Worker to review a proposed change

The Maintainer can give Worker a frozen diff, the relevant callers and the public contract as a normal delegated assignment. Include the consuming code when the change affects a value another component reads. Record the source revision and the exact files in the packet so the Maintainer can reproduce a finding against the same revision.

Tell the reviewer where the diff lives and whether the snapshot includes Git history. If public tests are in scope, carry over the focused command that worked in the implementation workspace. Check its imports against the files in the review packet. For example, `python -BS -m unittest tests.test_resumption_digest` can import the supplied packages from the workspace root. Adding `-I` removes that import path and ignores `PYTHONPATH`.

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

## Watch the outer harness

For a demonstration, run `python3 -S scripts/observe.py --example` from a trusted checkout. This is the only password-free mode. It reads the bundled excerpt even when a live store is configured. Keep private files out of the example tree. [Inspect the recorded job](../examples/replaying-worker-trace/README.md#open-the-job-in-observatory)

For live Worker evidence, start `./lab observe`. For Harbor, use the experiment or registry commands below. Each listener prints its loopback address and the **path** to its own password file. Open the address, enter username `lab` and paste the password from that file. In a private terminal, use the following commands from the Lab development shell.

```sh
poe observe-status
poe observe-password
poe harbor-password
poe observe-password --port 9001
```

Status checks the Worker default (8765) and the conventional Harbor port (8766). Use `--port PORT` with any of these commands for the address printed by a particular listener. Harbor chooses an available port unless you specify one. The two password commands differ only in their default port. Both require terminal output and print the password once. Keep it out of shared terminals, recordings, logs and command arguments.

Status checks for a locked, owner-only file in a private `XDG_RUNTIME_DIR`. It never sends a password or probes HTTP. A lock indicates a publisher, without guaranteeing server responsiveness. An unlocked file may be left over after a crash or belong to a viewer started before lock support. Restart that viewer to refresh it. A new listener rotates the credential and Ctrl-C removes the file. Reload the page and sign in again after a restart.

When the runtime directory is unavailable or lacks private permissions, the listener prints a unique file path under `/tmp`. Read only the exact path from that trusted startup message in a private terminal. The commands never search temporary directories. The public `--example` viewer publishes no credential. Browsers may reuse credentials across tabs. Stop the listener to revoke access.

The sign-in covers the **whole catalog**, including future Harbor registrations, raw artifacts, reasoning and image previews. Use only on trusted loopback. Never put credentials in links, command arguments or issues. Deep links can leave run identifiers in browser history. [Audience, forwarding and what a trace can disclose](review-disclosure.md#who-can-open-observatory)

Search **Campaigns** by assignment label or job ID. If several jobs share an admitted public contract, expand **jobs with this public contract** above Delivery. Follow a job link to inspect its own trace. The match uses the snapshot, brief and any public conditions. Labels, model profiles, time limits and private checks can differ. Use the session and review records to distinguish a rehearsal from a receiving run. A match alone cannot establish retry intent or which patch landed. Older jobs without a usable contract remain accessible by ID.

On a Bash card, `exit 0 · stderr` means the shell returned zero and the harness captured text on stderr. Expand the card to read the two streams separately. For example, `strings file | grep key | head` can return zero with no matches or with `strings` missing. Bash normally reports the status of `head` in both cases. A handled fallback can also leave a diagnostic on stderr.

When reviewing a claim, check the output of the step that matters. Worker sees stdout followed by stderr within a shared output limit, and a citation may show only an excerpt. To inspect each stage yourself, run the pipeline in a trusted fixture and immediately run `printf '%s\n' "${PIPESTATUS[@]}"` in the same Bash call. A producer may exit on a broken pipe when `head` has enough input.

When a local application becomes a receiving PR, [record the checked revision and receiving observation](delegation-artifacts.md#follow-a-delivery-into-the-receiving-repository). Refresh that observation when the recipient acts. Observatory displays the latest PR observation on the job page. If a receiver inspects a deployed generation, [record that observation separately](delegation-artifacts.md#record-a-deployment-observation-optional).

To end only the active Harbor Worker and still grade the workspace, [inspect and stop the selected attempt](../examples/harbor-terminus/README.md#stop-one-worker-and-let-harbor-grade-it) with `poe harbor-stop`. Use a fresh trial for any retry.

For live or completed Harbor trials, run `./lab observe --harbor /path/to/experiment` and open the printed address. Each experiment root must contain a Harbor `trials/` directory. [Inspect Harbor traces](../examples/harbor-terminus/README.md#follow-a-harbor-trial-in-observatory) To grow a long-running viewer, start it with an operator-owned registry and use `poe harbor-register REGISTRY PANEL` for each addition. [Register panels at the usual address](../examples/harbor-terminus/README.md#watch-additional-panels-at-the-same-address)

**Worker exit** shows the recorded outcome or error for a delegated trial. A completed job can still have missed its deadline or exhausted retries. For `RepeatedFormatError`, both Observatories inspect the configured final retry window, up to eight requests. Only a full window of interruption receipts supports the reasoning-loop explanation. Incomplete or conflicting evidence leaves the generic reason in place. The exit says nothing about whether the receiving Maintainer accepted the work.

Long Worker replies show the first and last 12,000 characters of each shortened field. The gap marks what the viewer omitted. The generation finish reason and the original response file remain separate evidence.

## Publishing a workload campaign

Publish a workload receipt alongside the outer campaign’s `command.json` to follow a queue across independent runs. Observatory shows per-task quotas, remaining deficits, review times and links to the original attempts. The worked example includes both a retrospective replay and live dispatch-to-verdict clocks. [Receipt format and examples](../examples/whole-workload/README.md#observe-a-workload-campaign)

## Publishing an unscored inference replay

For a campaign that measures inference without executing returned tools, set `classification` to `diagnostic_replay` in `command.json` and include a short `command` description. Observatory recognizes that record before a result exists. An optional `experiment/profile.json` can identify the common `artifact.name` and `context_capacity_tokens`. Keep settings that vary across arms in each arm’s receipt.

Publish measurement updates atomically to `experiment/summary.json` as arms finish if readers need live timings. The placement replays use `blocks`, each with a `label`, `calls`, and an explicit `complete` or `prospective_skip` outcome. The UI shows the recorded timings and any skip reason. With a final-only writer, measurements first appear at closure. The campaign wrapper exit and restoration receipt remain separate from the measurements.
