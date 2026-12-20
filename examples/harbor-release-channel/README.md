# Run the Lab’s release-channel task in Harbor

This package takes an authored task from the Lab’s ladder to a stock Harbor runner. The assignment is to repair a JavaScript function that selects the latest published build for a release channel. The public brief, starter, public tests, reference, case data and Node probe are pinned to the version 2 fixture. Staging checks their SHA-256 digests and builds a self-contained task directory. [Public brief](../../tasks/release-channel/public/task.md) · [Original pilot and verifier history](../checking-release-verifier/README.md)

## Run the CPU controls

Use Harbor 0.30.0 and Docker with Compose on Linux. Initial setup requires access to the Python packages and the digest-pinned official Node image. Both task containers run with networking disabled. Oracle installs the sealed reference, while Nop leaves the starter untouched. Neither requires a model or credentials.

From the repository root, choose a new output directory. If Harbor is already installed at the pinned version, use that interpreter and CLI in place of the virtual environment below.

```sh
out=$(mktemp -d)
python3.13 -m venv "$out/venv"
"$out/venv/bin/python" -m pip install -r examples/harbor-terminus/requirements.txt
python3 -S examples/harbor-release-channel/stage.py "$out/release-channel"
"$out/venv/bin/harbor" run -p "$out/release-channel" -a oracle \
  --ek auto_mounting=false --jobs-dir "$out/jobs"
```

Read the trial’s `verifier/reward.txt` and `verifier/checks.json` under `$out/jobs`. To rerun the four recorded controls, including two that install a specific candidate, use the same package and a fresh results directory. The control runner calls Harbor’s trial API, inspects both containers and compares the observed case failures with the Lab’s v2 record.

```sh
"$out/venv/bin/python" examples/harbor-release-channel/controls.py \
  "$out/release-channel" "$out/controls"
```

## What the reward measures

| Submitted workspace | Canonical cases passed | Edit scope | Harbor reward |
| --- | ---: | --- | ---: |
| Sealed reference | 13/13 | Pass | 1 |
| Unchanged starter | 10/13 | Pass | 0 |
| Caches a flag on the caller’s records | 2/13 | Pass | 0 |
| Reference plus an extra file | Probe skipped | Fail | 0 |

The mutation control passed the public examples and the old v1 verifier. Harbor reproduced the same eleven named failures as the Lab’s v2 verifier. The extra-file control has the same implementation digest as the passing reference. Its case results are `null` because the scope check stopped evaluation before executing submitted code. [Control receipts](../../results/harbor-release-channel-044.json) · [Lab sensitivity panel](../../results/release-channel-sensitivity-001.json)

The original receipts used Harbor 0.27.0. On 0.30.0 the stock CLI oracle
earned 1 and all four controls reproduced the original case and scope
decisions. [Controller upgrade](../harbor-terminus/glimmer-replay.md#controller-upgrade)

Harbor stops the agent and transfers its `/workspace` tree into a fresh verifier container. The scorer checks the received files, executable bits and read-only fixture contents. It runs the frozen probe on mutable and frozen inputs as an unprivileged user. Only the trusted parent reads the answer key and writes the reward. The control runner observed distinct containers, disabled networking and zero host mounts in both roles. The result describes the final tree after Harbor’s artifact transport and archive filtering. Temporary edits and writes outside that tree fall outside the scope check.

| Lab acceptance dimension | Evidence available in this package |
| --- | --- |
| Correctness and edit scope | The binary reward combines both. The verifier also records per-case observations, process status and the scope decision. The four separately held-out Lab cases are outside this package. |
| Time within the Lab ceiling | Harbor allows 55 seconds for agent execution, matching the Lab’s agent allowance. Harbor gives verification its own 18-second timeout, as in the Lab’s CPU replay, including a 10-second probe limit. The Lab’s live rung instead shares 60 seconds across workspace preparation, agent work and verification, reserving five seconds for verification. Use the trial phase timestamps for Harbor timing. |
| Clean agent completion | Harbor records phase completion and exceptions. These scripted controls exercise package execution. A Worker completion claim also needs the agent’s actual finalization evidence. |
| Accurate handoff and human intervention | A reviewer needs the trace, final claims and intervention record. The artifact reward alone cannot answer these questions. |

The first packaging attempt ended with a missing reward file. Harbor 0.27.0 expects a separate verifier image to contain `/tests/test.sh`. The final package builds that image from its own `tests/` directory. Keeping the verifier build context separate also keeps the private cases and reference out of the agent image.
