# Let Worker inspect a PNG

The opt-in `view_image` tool gives a Harbor Worker a visual observation of a workspace file. The same local model chooses what to look at, receives pixels and acts on what it sees. An image can come from the task or from a plot the Worker makes. No second model or external image service participates.

## Run it

Prepare `chess-best-move` or `gcode-to-text` using the [Harbor guide](README.md#set-up-a-task-by-name). These are the two offline agent images where we exercised the decoder. In the [guarded launch](README.md#run-one-warm-attempt-per-task), select a fresh label and use these trailing arguments to `pair.py` after the root and label.

```sh
chess-best-move worker --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24027
```

For a text control, drop `-vision` and change the label. The vision profile adds a projector, tool definition and short prompt instruction. Both profiles use the same model, draft, sampling, 32K context and medium effort. For Swift, prefix either profile with `swift-`.

Use the [projector manifest](projectors.json) to find the exact repository, revision, filename, size and SHA-256. Place the projector next to its matching target in the operator's model store. The Harbor launcher verifies it separately before passing `--mmproj` to the pinned backend. As for the target and draft, the first metadata check without a matching full-scan receipt hashes the file. The vision names are Harbor-specific variants of the base [server profiles](../../configs/servers.json).

Use an explicit Worker runner. These profiles leave other tasks, other harnesses and ordinary delegation unchanged. A separately managed endpoint must provide the matching vision backend and image-aware `/v1/chat/completions/input_tokens` endpoint. A text endpoint can answer warmup successfully and reject the first image.

## What reaches the model

* Worker calls `view_image` alone with a relative path or `/workspace/path`. Each accepted call spends one tool call and one of eight attempts, even on a missing or invalid file. The allowance persists across context resets.
* The [container helper](container_tool.py) reads at most 16 MiB through the same directory descriptors as `read_file`. It rejects traversal, symlinks and non-regular files. Pillow runs as the unprivileged task user in a child process with a 512 MiB address-space cap, a four-second CPU limit, a five-second alarm and bounded output. The task container's resource and network restrictions still apply.
* A single PNG frame may contain at most eight million pixels. The decoder composites onto white and scales down proportionally to fit 768 × 768. The host [adapter](vision.py) checks fixed-length RGB and creates a fresh PNG without copying the input container or its metadata. It sends the local backend a PNG data URL in the tool result. A path, URL or marker printed in shell output cannot request an attachment.
* At most one image travels with a request. A successful new view replaces the previous pixels. A failed view leaves the last successful one alone. Masking that observation or resetting the context removes its pixels. The model can request a fresh view if needed. A displayed image is a historical snapshot even if the file has changed.
* The backend measures the complete multimodal prompt before dispatch. Image tokens count against context. The ordinary text byte cap applies to the request with references. One verified PNG of at most 2 MiB can expand on the wire. Encoding, measurement and inference consume agent time.

## Audit a run

In [Harbor Observatory](README.md#follow-a-harbor-trial-in-observatory), expand an **IMAGE** card for the source digest, original and delivered dimensions, transformation and remaining attempts. The following model cards identify attached snapshots by observation ID and PNG digest. Check the context report and observed usage to see whether the token count matched.

The local `agent/worker/images/` directory holds normalized snapshots by SHA-256. Keep it private with the rest of the trial. Tool receipts and the Worker trajectory retain metadata. The archived request stores an `image_ref` in place of the attachment. Replaying the original wire request requires the matching local snapshot. A shared text trace alone cannot recreate the pixels. Observatory does not serve the snapshot directory. The tool cannot prevent a Worker from printing file contents in ordinary shell output.

The tool changes the available observations. These runs are local development comparisons on previously explored problems. We make no leaderboard eligibility claim.
