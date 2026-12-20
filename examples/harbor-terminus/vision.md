# Let Worker inspect a PNG

The opt-in `view_image` tool gives a Harbor Worker a visual observation of a workspace file. The same local model chooses what to look at, receives pixels and acts on what it sees. An image can come from the task or from a plot the Worker makes. No second model or external image service participates.

[Compare four models on pseudocode and watch two harnesses tackle video transcription](visual-tasks.md)

## Run it

Prepare a task using the [Harbor guide](README.md#set-up-a-task-by-name). The [offline overlays](overlays.toml) provide Pillow for the decoder in these task images.

| Task | What the agent can inspect |
| --- | --- |
| `code-from-image` | A supplied PNG of pseudocode. The original file bytes still matter to the calculation. |
| `extract-moves-from-video` | PNG frames or crops the agent generates using FFmpeg or OpenCV. The backend receives no MP4 or audio. |
| `video-processing` | Frames from a public example of an athlete jumping a hurdle. The submitted program must also handle another video it never sees during development. |
| `chess-best-move` | A supplied board image and any crops the agent makes. |
| `gcode-to-text` | Plots the agent renders from machine instructions. |
| `path-tracing` | PNG conversions or crops of the supplied PPM and the agent’s reconstructed scene. |

The pseudocode and transcription overlays include Tesseract in every arm, including text controls. The hurdle task permits OpenCV, NumPy and TOML in the submitted program. Tools and verifiers run offline.

In the [guarded launch](README.md#run-one-warm-attempt-per-task), select a fresh label and use these trailing arguments to `pair.py` after the root and label.

```sh
chess-best-move worker --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24027
```

Choose a profile from this table. The 32K vision profiles add a projector and PNG support to the runner. The text controls use the same sampling settings and need a fresh label.

| Model | Vision profile | Text profile |
| --- | --- | --- |
| Muse Glimmer 1.5 | `muse-glimmer-15-int4-b13494-32k-high-dflash7-vision` | `muse-glimmer-15-int4-b13494-32k-high-dflash7` |
| Inkling 2 Mini | `inkling-iq4nl-b13171-32k-dspark-n7-vision` | `inkling-iq4nl-b13171-32k-dspark-n7` |
| Swift Inkling | `swift-inkling-iq4nl-b13171-32k-dspark-n7-vision` | `swift-inkling-iq4nl-b13171-32k-dspark-n7` |
| DaisyRose | `daisyrose-27b-q4kxl-32k-medium-b13171-mtp2-vision` | `daisyrose-27b-q4kxl-32k-medium-b13171-mtp2` |
| Qwen4 | `qwen4-35b-iq4xs-32k-low-mtp2-cpu6-vision` | `qwen4-35b-iq4xs-32k-low-mtp2` |

Qwen4 also changes placement. The text recipe left too little VRAM to load the 861 MiB projector on our 24 GiB card. Its explicit tensor placement prevented automatic fitting. The vision recipe puts the first six layers’ expert weights on CPU. Account for this when comparing speeds. Worker’s reasoning loop recovery stays specific to the qualified Inkling recipes.

Use the [projector manifest](../../configs/projectors.json) to find the exact repository, revision, filename, size and SHA-256. Place the projector next to its matching target in the operator's model store. The Harbor launcher verifies it separately before passing `--mmproj` to the pinned backend. As for the target and draft, the first metadata check without a matching full-scan receipt hashes the file. The vision names are Harbor-specific variants of the base [server profiles](../../configs/servers.json). On the [public ladder](../../docs/ladder.md#trace-the-switchyard), select a base profile and an image-enabled protocol instead. Both launchers resolve the same pinned projector for that base.

Select an explicit `worker` or [`pi`](pi.md#let-pi-see-a-workspace-png) runner. Pi uses its existing `read` tool. These profiles leave Terminus-2, other tasks and ordinary delegation unchanged. For Worker, a separately managed endpoint must provide the matching vision backend and image-aware `/v1/chat/completions/input_tokens` endpoint. A text endpoint can answer warmup successfully and reject the first image.

## What reaches the model

* Worker calls `view_image` alone with a relative path, `/workspace/path` or the corresponding path under the task working directory (for example `/app/path`). Each accepted call spends one ordinary tool call, even on a missing or invalid file. There is no separate image count limit. The agent clock, call limits, context window and per-image bounds still apply.
* The [container helper](container_tool.py) reads at most 16 MiB through the same directory descriptors as `read_file`. It rejects traversal, symlinks and non-regular files. Pillow runs as the unprivileged task user in a child process with a 512 MiB address-space cap, a four-second CPU limit, a five-second alarm and bounded output. The task container's resource and network restrictions still apply.
* A single PNG frame may contain at most eight million pixels. The decoder composites onto white and scales down proportionally to fit 768 × 768. The host [adapter](../../harness_lab/tools/vision.py) checks fixed-length RGB and creates a fresh PNG without copying the input container or its metadata. It sends the local backend a PNG data URL in the tool result. A path, URL or marker printed in shell output cannot request an attachment.
* At most one image travels with a request. A successful new view replaces the previous pixels. A failed view leaves the last successful one alone. Masking that observation or resetting the context removes its pixels. The model can request a fresh view if needed. A displayed image is a historical snapshot even if the file has changed.
* Worker asks the backend to measure the complete multimodal prompt before dispatch. Image tokens count against context. The ordinary text byte cap applies to the request with references. One verified PNG of at most 2 MiB can expand on the wire. Encoding, measurement and inference consume agent time.

## Audit a run

In [Harbor Observatory](README.md#follow-a-harbor-trial-in-observatory), expand an **IMAGE** card to see the normalized PNG, source digest, dimensions and transformation. A pi read shows a preview when its native tool call ID matches a unique image receipt. The preview records the tool result. It does not by itself prove that the next model request included the image. The following model cards identify attached snapshots by observation ID and PNG digest. Check the context report and observed usage to see whether the token count matched.

The local `agent/worker/images/` directory holds normalized snapshots by SHA-256. Keep it private with the rest of the trial. Tool receipts and the Worker trajectory retain metadata. The archived request stores an `image_ref` in place of the attachment. Replaying the original wire request requires the matching local snapshot. A shared text trace alone cannot recreate the pixels. The loopback viewer loads individual snapshots when you expand their cards. It checks the read receipt, PNG format, dimensions and digest. It never accepts a workspace path or a model-supplied URL. The tool cannot prevent a Worker from printing file contents in ordinary shell output.

The tool changes the available observations. These runs are local development comparisons on previously explored problems. We make no leaderboard eligibility claim.

## What changed on chess?

Stock Inkling 2 Mini solved the [same chess position](chess-best-move.md) both ways. The biggest difference was in getting the board into a chess library. The first command containing the correct piece placement came about 19 seconds after the first request with vision and 304 seconds without it, by receipt timestamps. Both runs returned exactly the two immediate mates. The independent generator check confirms the board. A legal position and convincing engine output alone cannot do that.

| Worker observation | Model calls | Generated tokens | Context resets | Agent time | Verifier time | Minimum sampled free VRAM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Text | 55 | 47,676 | 3 | 412.4 s | 6.0 s | 1,311 MiB |
| Text and PNG | 16 | 4,467 | 0 | 38.0 s | 6.1 s | 953 MiB |

The vision Worker corrected a malformed rank and a malformed engine command. It took two views. Fifteen requests carried an image, with exact agreement between the preflight and the backend prompt counts. The server logged two image batches of 256 and 400 tokens, taking 97 and 120 ms to decode. Server startup took 17.0 s for text and 17.2 s for vision, followed by about 1.6 s of warmup each, outside the agent clock.

The stock and Swift projectors both passed a separate synthetic check. Reversing the red and blue halves of a PNG reversed the answer with the image supplied through either a user message or a tool result. Without a projector both backends rejected image counting and completion. Only stock Inkling took the original scored chess and G-code trials.

## When did the view budget matter?

The first Worker trials allowed eight views. On G-code the vision Worker generated and listed 23 candidate plots. It used five views before a reset failed at 233.5 s. We found no explicit rationing in the returned reasoning. The harness had required a shell cleanup receipt for a read-only tool. It also lacked the tool name in its history archive. We kept the failed trial, fixed both checks and raised the per-attempt limit to 32 for the next runs.

On chess, pi used 31 of 32 views in 122.0 s. It examined the entire board, ranks and individual squares. It explicitly reconsidered inspecting two more squares with only one view left. Its final piece list matched the generator exactly. Instead of invoking a chess library or engine, it spent a full 8,192-token reply on manual analysis. It wrote no answer and earned zero.

That run also exposed a difference between successful reads and delivered views. Pi requested two ranks together. Both reads succeeded, but only the second reached the next model request. Pi noticed and reread the first rank. We verified 30 distinct read receipts on the wire across 39 requests with images. The updated bridge rejects the second read with guidance to request it on the next turn.

## G-code needed a different kind of vision

In [G-code transcription](gcode-to-text.md), the agent must decide what to render. Every attempt below earned zero, without a submitted answer. All had a 900 s agent ceiling.

| Attempt | Agent time | What happened |
| --- | ---: | --- |
| Worker, text | 900.0 s | Tried rendering and OCR. Harbor timed out during request 96. |
| Worker, eight views available | 233.5 s | Harness failure after five views. |
| pi, 32 views available | 164.5 s | Inspected G-code through the shell. No image reads. The reply allowance shrank to 691 tokens and the last response contained only reasoning. |
| Worker, repaired reset and 32 views available | 895.6 s | Found the diagonal lettering, rotated the plot and cropped individual characters. Ran out of context after six resets. |

On the repaired Worker run, 30 views succeeded and two decodes failed. Two later requests hit the image count limit. After a reset the Worker tried to read a crop, learned that its allowance was gone and switched to numerical and ASCII analysis. The preflight token counts matched all 70 returned replies with images. We also replayed the original 57 tool receipts through the repaired reset check.

We removed the separate count limit after these trials. The ordinary budgets already bound the work, and a successful view only needs one active attachment. A regression test exercises 66 consecutive reads. A scripted run of the isolated pi CLI checks simultaneous reads, a missing file and replacement of the active image. The [subsequent visual tasks](visual-tasks.md) use the uncapped policy and updated pi bridge.

## How to interpret the comparison

Each row is one warmed attempt on a previously explored task. We used the same prepared task and verifier, stock IQ4_NL weights, dSpark n7, medium effort, 32K context and seed within each task (24027 for chess and 21841 for G-code). Worker ran the vision arm first on chess and the text arm first on G-code. Pi ran only with vision enabled in this series. It kept its own prompt, context management and reply limits. The repaired Worker run also changed the view allowance and request serialization. These timings describe individual attempts, with no estimate of reliability or of the speedup on a new problem.

[Trial results, review notes, image use and evidence digests](../../results/harbor-native-vision-344.json) · [Pi length-stop follow-up](https://github.com/othercriteria/harness-lab/issues/258)
