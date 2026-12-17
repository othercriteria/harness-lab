# What Harbor's verifier can see

The Terminal-Bench 2.1 certificate task asks for a self-signed development certificate, a private key with mode `0600`, a combined PEM, a verification report, and a runnable checker. This makes the file list and permissions part of the answer. We used the task to measure what happens when grading moves to a fresh container. [Investigation #85](https://github.com/othercriteria/harness-lab/issues/85)

## Results

| CPU control | Shared checks | Separate checks | Shared verifier | Separate verifier | Shared whole trial | Separate whole trial |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference, both paths collected | 6 of 6 | 6 of 6 | 1.0 s | 16.2 s | 18.1 s | 32.2 s |
| Unchanged workspace | 0 of 6 | 0 of 6 | 0.8 s | 15.6 s | 16.3 s | 31.1 s |
| Reference, checker omitted from collection | 6 of 6 | 5 of 6 | 1.0 s | 15.9 s | 16.9 s | 32.0 s |

All six checks must pass for reward 1. The last pair ran the complete reference solution in both environments. Shared grading found the checker in the original workspace. The fresh verifier correctly reported the checker missing from the delivered files. The key arrived with mode `0600` in every reference run. Only shared grading could see the undeclared marker. The control deliberately changes the collection list to isolate its effect on the reward.

Starting and cleaning up a separate verifier added about 15 s to the measured verifier phase on this workstation. Each cell ran once. Both modes already had their dependencies, so these timings exclude the upstream network installer. Use shared controls when diagnosing whether a transfer list describes the intended deliverable. Keep independent verification for model submissions. [Per-trial clocks, states, upstream scores and image IDs](../../results/harbor-cert-verifier-modes-085.json) · [Four scored model attempts](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#openssl-certificate-results)

## Conditions

The published package declares an agent image, internet access, no artifacts, and no verifier environment. With Harbor 0.27.0 those settings select shared verification. After the agent finishes and Harbor collects artifacts, it uploads the tests and runs them in the same environment. The upstream shell wrapper uses apt and downloads uv and a pytest environment. Agent execution, verification and the whole trial have distinct clocks. [Harbor verifier modes](https://docs.harborframework.com/tasks/separate-verifier) · [Timing boundaries](timing.md)

The Lab's scored runs use a separate, offline verifier image with the tests and pytest already installed. Harbor collects `/app/ssl` and `/app/check_cert.py`, stops the agent environment, starts the verifier and restores the artifacts at their original paths. The grader runs the submitted checker there. This measures whether the collected deliverables work in the prepared verifier environment. Tasks that require a running service or an installation elsewhere on the filesystem need a different transfer contract.

For the CPU comparison, both modes used one image containing OpenSSL, Python and pytest. The agent phase started without `/tests`. Harbor uploaded the same test assertions into each verifier after the agent phase. A diagnostic immediately before pytest recorded the presence of an undeclared marker in `/tmp`, the presence of the checker, and the key mode. All six controls collected artifacts on the host with networking disabled for both phases. Only Harbor's reference agent and unchanged-workspace agent ran in shared mode. The reference generated a fresh key each time.

## Reproduce the controls

Prepare the certificate task from the Lab dev shell, then run the comparison with the Harbor interpreter in the experiment directory. Both commands use Docker. The comparison creates a fresh output directory and refuses to overwrite earlier results. Use private bulk storage because the task produces working test keys.

```sh
root=/path/to/private/bulk/cert-panel
mkdir -m 700 -p "$root"
poe harbor-setup "$root" openssl-selfsigned-cert
env -i PATH="$PATH" HOME="$root/controller-home" HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True \
  "$root/.venv/bin/python" -B examples/harbor-terminus/compare_cert_verifiers.py "$root" "$root/cpu-comparison"
```

Each CPU trial saves its Harbor `result.json`, [CTRF entries](README.md#verifier-case-counts) in `verifier/ctrf.json` and observations in `verifier/state.txt`. The comparison records the common image ID and both input image IDs. The scored GPU panel uses the [single-task pair command](README.md#set-up-a-task-by-name) with each of the two model profiles.
