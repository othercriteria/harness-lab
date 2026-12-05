# Running a native Harbor package on the original images

`layout-config-recreation2` publishes the pieces the Lab usually has to infer. Its manifest names `/app/output/config.json` as the deliverable and supplies a separate verifier image. Harbor 0.27.0 scored the unchanged workspace zero and the upstream reference one with the original package bytes, both original Linux/amd64 images, and networking disabled. This task comes from the newer Terminal-Bench Hub release. In the Lab's pinned 2.1 snapshot, all 89 task manifests request internet and none declare either output artifacts or a separate verifier. [Upstream layout package](https://hub.harborframework.com/orgs/terminal-bench/tasks/layout-config-recreation2/latest/files/task.toml) · [Pinned 2.1 release](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks) · [Investigation #84](https://github.com/othercriteria/harness-lab/issues/84)

## What the package supplies

The agent sees a poster, 14 component images, a renderer and cached fonts. It must reconstruct the poster with editable text and a JSON layout. The separate verifier checks the submission against the upstream constraints, including 98% exact pixel agreement. The Hub package is tagged 3.0.0. Its embedded task version is 2.0.6. The manifest omits a schema version and Harbor 0.27.0 parses it with its 1.4 default. The content hash below identifies the exact bytes.

The Lab supplies no trial-level artifact list. Harbor collects the declared JSON and its conventional logs artifact directory. The verifier image already contains its tests, reference fixtures, renderer and dependencies. With this release, the Lab can skip writing a transfer overlay, building a verifier and translating an online test script.

## What the workstation supplies

The manifest leaves the network policy unspecified. The pinned controller resolves that omission to public networking for both environments. The pilot uses a Docker environment provider that applies `network_mode: none` and Docker init to both containers. A job-level Compose override alone reaches only the agent because Harbor clears those overrides when it creates a separate verifier. The Lab disables host mounts and checks each live container's identity and boundary. Image acquisition and dependency staging take place on the outer host. [Docker provider](native_layout.py) · [Compose settings](native-layout/offline.yaml)

The original agent image's working directory is `/app`. Worker uses its Python, Bash and `setpriv` plus the ordinary controller-uploaded Worker helpers. Terminus-2 needs `tmux` and `asciinema`, both absent from that image. The controller installs 21 hashed Debian packages (7.48 MB) in the disposable Terminus container before agent setup. An offline terminal rehearsal verified a keystroke, transcript and recording with tmux 3.5a and asciinema 2.4.0. The verifier receives none of these packages. Runtime installation counts toward whole-trial time. [Terminal package pins](native-layout/terminal-packages.json)

## Reproduce the smoke

From a Lab development shell with Docker, choose a fresh bulk root and fetch the immutable Hub package. The setup command creates the pinned Harbor controller environment. Pulling the digest-addressed images requires network access on the outer host.

```sh
export HARBOR_SMOKE_ROOT=/path/to/bulk/native-layout
task=layout-config-recreation2
hash=b894daadcf180377a644232c646f4baf9b9045c957672bc76ed5607094e9fa56
poe harbor-setup "$HARBOR_SMOKE_ROOT" "terminal-bench/$task@sha256:$hash" --fetch-only
mkdir -p "$HARBOR_SMOKE_ROOT/prepared"
ln -s "$HARBOR_SMOKE_ROOT/packages/terminal-bench/$task/$hash" "$HARBOR_SMOKE_ROOT/prepared/$task"
docker pull --platform linux/amd64 harborframework/terminal-bench@sha256:94bae8fb705be000efe1ed75ac910dbbcc664f398bd7f0474e3cbe3a07b41f21
docker pull --platform linux/amd64 harborframework/terminal-bench@sha256:af5a68e3c6b2e55aee08761211a3b6519618050a670d140a8282e3e36dd95350
python examples/harbor-terminus/native-layout/stage_terminal.py "$HARBOR_SMOKE_ROOT"
```

Staging uses an outer preparation container and checks the downloaded files against the recorded hashes. If a distribution mirror retires a pinned version, supply the matching archives from a Debian snapshot under `terminal-kit/stage/` in the experiment root. Run the CPU controls with the same trial entry point used for scoring.

```sh
for agent in nop oracle; do
  env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" \
    HARBOR_SMOKE_ROOT="$HARBOR_SMOKE_ROOT" HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True \
    "$HARBOR_SMOKE_ROOT/.venv/bin/python" -B examples/harbor-terminus/trial.py \
    "$task" "$agent" "layout-$agent-01" --prepared-images --task-timeout || exit 1
done
```

Use the [restoring GPU launch](README.md#run-one-warm-attempt-per-task) for scored trials. Set the label and runner arguments below for each invocation, then end the launch command with `"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label" "$@"`. Use a fresh lifecycle directory for each label. Both arms used seed 22084 and a freshly warmed accelerated Inkling backend at low effort.

```sh
profile=inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512-effort-low

# Worker
label=layout-worker-01
set -- "$task" worker --profile "$profile" --seed 22084 --worker-request-limit 64 --worker-total-tokens 131072
# Run the restoring launch, then select the second arm.

# Terminus-2
label=layout-terminus-01
set -- "$task" terminus-2 --profile "$profile" --seed 22084
```

For a longer native trial, add `--native-agent-seconds 900` to the runner arguments. This sets both Harbor’s agent timeout and Worker’s internal clock. The brief and upstream verifier keep their original settings.

Each arm had 240 seconds of agent time. The upstream task allows 28,800 seconds and its verifier allows 180 seconds. The original trials used the shell interface from before [#163](https://github.com/othercriteria/harness-lab/pull/163). To use that interface with these commands, use the Lab at `d88fac9`. See the receipt for the exact experiment inputs and controller hashes.

## What happened in four minutes

| Run | Upstream reward | Checks passed | Submitted artifact |
| --- | ---: | ---: | --- |
| Upstream oracle, CPU | 1 | 9/9 | Reference JSON, pixel-exact render |
| Unchanged workspace, CPU | 0 | 1/9 | Absent |
| Inkling / Worker | 0 | 7/9 | Canvas with an empty component list. Worker submitted after 228.8 seconds. |
| Inkling / Terminus-2 | 0 | 1/9 | Absent at the 240-second agent deadline. |

Worker's canvas matched 56.51% of the target pixels on an independent replay. A separate public-only reader's sealed reconstruction matched 84.96% and passed 8 of 9 checks. The upstream verifier requires all checks to pass. These results establish that the artifact and grading path works under both harnesses, including when the required file is missing. They give little evidence about how either agent would perform at the upstream eight-hour ceiling. [Trial and replay receipts](../../results/harbor-native-layout-084.json)

## What the larger budget bought

A fresh Inkling Worker started with the same task, seed, model and 32K context. The agent ceiling rose from 240 to 900 seconds and the request limit from 64 to 128. Worker used all 128 requests in 669.4 seconds and reset context eight times. The agent stopped without finalizing. Harbor collected its intermediate JSON, which contained six image layers and no editable text.

An independent render reproduced 500,639 exact matches out of 861,696 pixels (58.10%). Against the empty canvas from the shorter run, the six layers recovered 57,902 foreground pixels and displaced 44,187 correct background pixels, a net gain of 13,715. Eight of nine checks passed. The 98% pixel requirement kept the upstream reward at zero. Each budget has one attempt, and both time and request allowance changed. [Larger-budget trial and independent render](../../results/harbor-native-layout-budget-084.json)
