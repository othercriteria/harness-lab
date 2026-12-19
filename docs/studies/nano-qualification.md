# Mistral 5 Nano Preview as a Worker

On one RTX 4090, **try Nano for test design when you can spare several minutes**. Keep Swift-Inkling for quick turns. Both produced working patches on [#414](https://github.com/othercriteria/harness-lab/issues/414). The slower proposal tested an important connection the faster one missed.

These are individual development attempts. The [receipts](../../results/nano-qualification-384.json) separate model setup, inference, isolated checks and receiver decisions. No ladder selection changed.

## What did the extra time buy?

The assignment was to extend the prose spacing check to maintained example guides. Both Workers received the same requirements in a reduced checkout, including the instruction to exclude prompt fixtures and archives. Each had 360 seconds including 15 seconds reserved for verification. Both passed independent CLI probes in a synthetic tree and both accurately described the limited checkout.

Swift finished in 43 seconds from dispatch. It tested a helper that found example paths, then called the spacing matcher on those paths in its tests. Nano took 293 seconds. Its tests entered through the same function as the command, including top-level and documentation discovery. Nano also ran a separate synthetic CLI probe and reported that a neighboring link test needed the missing repository README.

After submission the receiver introduced two faults in separate disposable copies. Both suites caught a change that stopped discovery from descending into subdirectories. **Only Nano's suite failed when the example scan was disconnected from the main check.** Swift's helper still worked in isolation. This was a difference in regression protection. Neither submitted implementation had the fault. The receiver chose Nano, removed an unnecessary default argument and strengthened the top-level example in the test.

An experiment script reused the Swift recipe for the first job labeled `nano`. The pinned registration and actual server both identify Swift. We retained that observation, corrected the script to check the requested recipe against registration and dispatched Nano with the same snapshot, brief, checks and seed. This was an open comparison. The receiver designed the fault probes after reading both patches.

## Repeating the screen

Build the separate CUDA backend with `nix build .#nano-llama-server`. The [profile](../../configs/servers.json) pins the binary and the [53.38 GB GGUF](https://huggingface.co/ggml-org/NemoChonk-Nano-95B-A7B-Preview-GGUF/tree/48991d10ec5bf9742ac5f36964b3109b393728db). Review the [Mistral license](https://huggingface.co/ggml-org/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/48991d10ec5bf9742ac5f36964b3109b393728db/LICENSE.md) before provisioning. This revision retains MXFP4 routed experts and uses a separate optional draft. The experiment used no draft. See [host setup and weight locations](../operations.md).

Use `apprentice-nemochonk-nano-32k-low-v1` for [delegated work](../receiving-repository.md#dispatch-on-a-configured-workstation). It uses the shared 32K tool policy with duplicate read suppression. Swift v3 additionally has qualified streaming loop recovery. The server confirmed low effort in the rendered template and listed low, high and max. We only tried low.

For a codec run on a configured host, use a fresh output directory and an active session. The original run used the following command. Change the output suffix if repeating it.

```sh
python scripts/launch_pilot.py --profile nemochonk-nano-mxfp4-b13494-32k-low \
  --tasks contract-codec-b --protocol reliability-progress-contract-codec-b-v1 \
  --split development --seeds 38401 --weight-verification metadata \
  --output "$LOCAL_HARNESS_ROOT/runs/nano384-codec-nano-001"
```

On the codec, Nano processed 4,205 prompt tokens in 14.0 seconds before generating its first edit. Across the three tasks, it decoded at 42 to 43 tokens/s. On #414, Nano generated 9,494 tokens against Swift’s 3,236. Nano spent 223 seconds decoding and 39 seconds processing prompts across the assignment. Improving prompt processing alone would leave most of that wait intact.

The first launch spent 62.6 seconds on full weight verification and 135.5 seconds on startup. The next launch reused the verified file metadata and started in 13.7 seconds. The filesystem cache was uncontrolled. The server reported about 17,404 MiB of model buffers on GPU and 33,487 MiB on the host. The 32K context used two Q8 KV buffers totaling about 170 MiB plus separate recurrent state. The profile targets 1,536 MiB of free GPU memory and requires 100 GiB available host RAM. The lowest one-second sample on the Nano ladder runs was 1,443 MiB free. The host reported no swap-out growth during these runs.

## Ladder observations

Both recipes started fresh servers with no prompt warmup. These measurements include workspace preparation and verification from a ready server. The standard ladder uses a different ceiling and warmup for the codec. The codec received 120 seconds here. Both implementations passed the independent two-interpreter replay of all 256 inputs.

| Task | Worker | First tool | Ready-model time | Total dispatch | Result |
| --- | --- | ---: | ---: | ---: | --- |
| Codec B | Swift | 3.4 s | 7.6 s | 23.0 s | Pass |
| Codec B | Nano | 19.3 s | 29.1 s | 238.1 s | Pass |
| SQLite v8 | Swift | 2.4 s | 51.5 s | 68.1 s | Failed ledger case check |
| SQLite v8 | Nano | 16.8 s | 269.8 s | 294.1 s | Failed ledger case check |

First tool measures from the initial inference request. Dispatch includes setup and cleanup. Independent codec replay added 2.0 seconds for Swift and 1.9 seconds for Nano outside both clocks. The SQLite budget was 600 seconds. Both Workers passed the supplied tests but compared the ledger name case-sensitively. Both planned to rerun an applied migration when the table name was uppercase. Nano checked additional transaction, trigger and CLI behavior but missed the same bug.

## Can the backend see images?

With the same revision's Q8 projector on the CPU, the server correctly identified the left half of a red and blue image and its mirror through both user messages and simulated tool results. The token-count endpoint agreed with generation on all four inputs. This tests the transport and a simple visual distinction. The registered Worker recipe remains text-only.

## Would a smaller quant fit entirely on the GPU?

The [LookAtMyQuant 24 GB report](https://huggingface.co/shinmegamiboson/Mistral-5-Nano-LookAtMyQuant-24GB) quotes a 22.67 GiB peak with all experts resident for a short prompt. This workstation had about 20.3 GiB free before loading the model. Its smaller expert cache looks plausible, but would still stream weights from host memory. Testing it would require qualifying the separate `lamq` runtime. We measured only the GGUF here.

## What would change the decision?

Try Nano again on a small number of review or test assignments with independent ways to check whether its extra work matters. Prefer Swift if the added checks repeatedly fail to change the receiver’s decision. A faster CPU offload path would address prompt latency. Reducing unnecessary generation could save more time on assignments like #414. Track both costs separately.
