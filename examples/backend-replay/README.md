# Replay a backend comparison without executing tools

The [study](../../docs/studies/backend-placement.md) used the same chat inputs across llama.cpp builds and fit settings. From the checkout, summarize the measured requests with standard Python.

```sh
python3 -S examples/backend-replay/summarize.py
```

To regenerate the inputs, run the following commands in the Lab dev shell. Text needs no GPU, weights or Nix build. Vision uses the same isolated PNG reader as the ladder and requires Bubblewrap and the pinned reader closure.

```sh
python3 -S -m examples.backend-replay.panel glimmer
python3 -S -m examples.backend-replay.panel inkling
nix build --no-link .#ladder-image-decoder
python3 -S -m examples.backend-replay.panel glimmer --vision
python3 -S -m examples.backend-replay.panel inkling --vision
```

Each command checks its serialized requests against [inputs.csv](inputs.csv). Add `--write NEW_DIRECTORY` to save them. The image payloads contain public and synthetic pixels. The blue half of the split frame is uniform, so generating that rectangle directly reproduces the normalized crop. The prompts use the registered sampling settings and model alias. Glimmer effort is a server template setting, so both efforts use the same wire bytes.

## Read the measurements

* [servers.csv](servers.csv) lists fresh processes in launch order. For each arm start with the named base profile and substitute the build, fit target and any extra flags. A `v` in the arm means load the matching projector. Memory columns use MiB. Layer counts and weight buffers list target then draft. KV reservations appear in log order. The first two compute reservations come from target and draft initialization. The last reservation can change as the backend sees larger prompts. These snapshots overlap. Adding them would double count.
* [images.json](images.json) records the source and normalized digests. Frame extraction, isolated reader and re-encoding times under `frames` use seconds. The nested timing pairs are conversion and resize in milliseconds. The packed-reader experiment alternated launch order and compared the complete replies for equality.
* [requests.csv](requests.csv) lists each arm’s requests in order. Match on model and key. Empty fields mean the measurement or check does not apply. The separate crop controls for `gva`, `iva` and `ivb` ran on fresh servers named `xvbaseline`, `xvstock` and `xvref`. Compare those controls for correctness only. Their prefix history differs from the appended crop probes.
* For each request, the controller serialized compact JSON once, checked its digest, posted it to `/v1/chat/completions/input_tokens`, then reused those bytes at `/v1/chat/completions`. The count and completion HTTP clocks exclude serialization. The completion clock includes prompt evaluation and decoding. Server timings and logged image spans overlap with that clock. The encoder span runs from the first image encoding message to the first image batch decode. The image decode column sums logged batch milliseconds.
* The short and long probes ask for a specific file read, supply three synthetic tool results, then exercise vision on projector arms. The retained view repeats the same pixels with a follow-up turn. The replacement changes pixels. The return removes the attachment. A separate four-turn control retains red, substitutes the blue crop and ends with a text arithmetic question. Earlier tool messages remain while only one image is attached. Every assistant turn in the input is scripted. Returned calls are inspected and never dispatched.

The fixed-length summary uses only the report requests that produced exactly 192 tokens. It includes calls at that length. Check the finish column before interpreting this as useful output. The call check requires one parsed `read_file` with a nonempty call ID, exactly the requested path and a tool-call finish. The color and arithmetic checks compare the answer text. These controls do not grade generated reports.

[Live trials](live.csv) are separate from the synthetic panel. Each row includes the run ID, seed, public fixture digest, initial request digest, warmup render digest and observed first-request reuse. `total_s` times the whole pilot command, including loading and cleanup. `task_s` includes `verification_s`. The tool column uses recorded action names, so `execute` can include a check. Image batches count log messages, not distinct snapshots. The test and result columns report mechanical checks and overall harness outcome. The separate review column records Maintainer judgment. The midnight mismatch produced no Worker response.
