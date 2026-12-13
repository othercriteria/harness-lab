# Prepare a Worker package

Observatory used to say **USEFUL WORK** when a job had no recorded purpose. A diagnostic replay could therefore look like a shipped improvement. The Maintainer gave Worker the renderer, its existing regression test and a short assignment to fix that label. This example reconstructs exactly what Worker could read and edit, then follows its patch through review and application.

## Rebuild the assignment

From the root of a full Git clone, use Linux, Git and Python 3.13. The following commands run offline with the standard library. The output goes into a new directory outside the checkout.

```sh
scratch=$(mktemp -d)
python3 -S examples/preparing-worker-package/prepare.py "$scratch/assignment"
cat "$scratch/assignment/task.md"
```

The generator reads the two files in `starter/`, exported byte for byte from development revision `0deaaef`. [Browse the corresponding public commit](https://github.com/othercriteria/harness-lab/commit/6a18691d6be8e5a35219e4ea1d0b94782b2f7c3d) It verifies the reconstructed snapshot, public contract, spec and historical request against the recorded identities. Expect identifiers beginning `b1b9242a` and `ac5fc85e`.

| Open | What to look for |
| --- | --- |
| `$scratch/assignment/source/public/` | Worker received only `observatory/app.js` and `tests/test_observe_ui.js`. It could edit either file. |
| `$scratch/assignment/task.md` | The public brief and the edit scope derived from the snapshot. |
| `$scratch/assignment/spec.json` | The Maintainer selected the recipe, a 240-second task ceiling, a 15-second verification reserve, the private structural check and experimental admission. This small project assignment had no blind pre-review or sealed reference solution. |
| [Private check](changed.py) | The Verifier checked that both requested files changed and contained nonempty content. Rendering required a separate behavioral check. |
| [Historical dispatch request](request.json) | The original session, registered package, seed, idempotency key and 900-second end-to-end ceiling. The original request omitted classification. |
| [Run and review record](run.json) | The model's handoff and its limits, the review decision, the applied file hashes and the landing commit. |

## Inspect the result

```sh
cat examples/preparing-worker-package/landed.patch
```

Worker retained the labels for the three recognized kinds and used **UNCLASSIFIED** for everything else. It exercised the classifications through the delegated run view. Worker reported static inspection and a Python simulation. It explicitly left the JavaScript suite for the reviewer.

The Maintainer ran the submitted suite in a separate networkless Node evaluator, then exercised nine cases using the original suite plus reviewer-authored assertions for Use, acceptance and application. Both suites passed on the candidate. Both failed on the old renderer at the missing-classification case, which still displayed **USEFUL WORK**. The first independent fixture had a faulty DOM lookup on both implementations. The reviewer corrected the fixture and repeated both arms. Delegate applied the original two-file artifact after comparing its identity and source base with the reviewed versions. [Landed Worker patch](landed.patch)

The live records illustrate why Observatory keeps three fields separate. The original job in this example has no classification, an accepted review and a bound application receipt. Historical diagnostic replay `edeb69ceabfc482e86ab94936fc968cb` also earned acceptance and has no application receipt.

## Replay on a configured workstation

Registration is the boundary where the workstation's bulk storage, frozen recipe files and pinned runtime become necessary. Submission also requires local weights, an available GPU and an active quiet session with a restoration plan. The historical session is closed. [Session management and review](../../docs/operations.md)

Ask the operator who opened the session for its ID and a turn on the GPU. Use the host and exported `LOCAL_HARNESS_HOST_PROFILE` that opened it. The owner can give you the `session_id` from `./lab session open`. If there is no owner-confirmed session, finish with the offline example. The owner must arrange GPU access and a restoration plan before live replay. [Opening and closing a session](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation)

Set `session` to the supplied ID. From the reference workstation's Lab shell, inspect the named session and the live system units:

```sh
s="${LOCAL_HARNESS_ROOT:?}/sessions/${session:?set session to the owner-supplied ID}"
ls -ld "$s"
cat "$s/active.json" "$s/restoration-plan.json"
ls "$s"
hostname
systemctl show --property=Id,LoadState,ActiveState \
  gpu-voice.target wyoming-faster-whisper-default.service docker-kokoro.service wyoming-kokoro.service \
  ollama-background.target ollama-background-gate.service weather-emoji.timer weather-emoji.service
```

Continue when the session directory is a real directory, `active.json` says `quiet`, and the plan names this host and the `skaia` profile. A `restoration-verification.json` entry means the session already closed. Each of the eight units must report `LoadState=loaded` and `ActiveState=inactive`. If any evidence is missing or disagrees, stop after offline preparation and contact the owner. Dispatch checks the live state again.

On a dedicated GPU host, use the `dedicated` profile. Its plan has no managed services. Dispatch checks for one inspectable NVIDIA GPU and for other inference servers or compute clients. [Host profile selection](../../docs/operations.md#select-a-host-profile)

With the verified session open, run:

```sh
.venv/bin/python examples/preparing-worker-package/prepare.py "$scratch/replay" --register-for "$session"
.venv/bin/python scripts/delegate_job.py submit "$scratch/replay/request.json"
```

Registration writes the package and builds a new request using the returned package ID. The request records `diagnostic_replay` before launch. Use the job ID returned by submit to follow execution with `scripts/delegate_job.py status JOB_ID` and retrieve the artifact location with `scripts/delegate_job.py result JOB_ID`, both under `.venv/bin/python`. A terminal result still needs independent review. The starter is pinned to the pre-fix renderer, so the original landing has already changed the base on current main. [How to review Worker output](../reviewing-worker-output/README.md)

## What the handoff cost

For this job, package design and preparation took roughly 2–3 minutes including selecting the two files, writing the brief and choosing the check. Registration itself took less than one second using the existing recipe. Dispatch through artifact production took 199.5 seconds, including 174.8 seconds of Worker task time. Another 171 seconds elapsed from job completion to the recorded acceptance decision. The latter includes review, checking the original failure and correcting the review fixture. These are observations from one job. Some evaluator setup overlapped inference, and elapsed time includes operator and tool latency.

The CLI already returned a job ID while the job ran in the background. An MCP submit/status interface could make that handoff easier for a caller. Here the work that needed judgment was deciding which evidence would establish the fix and then obtaining it. A reusable isolated Node rendering check would address that cost directly.
