# G-code text transcription on Harbor

The public Terminal-Bench 2.1 task asks an agent to read a Prusa MK4s G-code file and write the printed characters to `/app/out.txt`. The grader strips surrounding whitespace and compares the full string, including case. An independent reader with only the brief and fixture reconstructed the exact accepted string. An incorrect viewing angle can obscure glyphs.

The upstream task declares no artifact paths. The overlay transfers `/app/out.txt` and excludes the contents of Harbor’s conventional artifact directory. All agents received the same offline image with the OCR and rendering packages used by the upstream solution. A separate verifier ran the original tests. The unmodified upstream oracle passed, an empty submission failed, and a scripted Worker’s final edit arrived intact. One earlier scripted control could not start the outer interpreter in a source-only checkout. Its replacement used the pinned interpreter and the same images.

To prepare both images and run the CPU controls from the project development shell, use a fresh bulk experiment directory.

```sh
python examples/harbor-terminus/setup_tasks.py /bulk/dlk/local-harness/research/gcode-local gcode-to-text
```

We later [let Worker and pi inspect their own plots](vision.md#g-code-needed-a-different-kind-of-vision) with native image input.

## Five scored originals

Each run used seed 21841, temperature 0.6, a fresh model server, a harness-specific one-token warmup and a 900-second agent limit. The Inkling profile used native low reasoning effort. Qwen used its standard RANA Worker profile with a 2,048-token reasoning allowance. The 128-request Workers each had a 131,072-token cumulative output allowance. Each row is one run on this fixture.

| Model and harness | Agent (s) | Verifier (s) | Whole Harbor trial (s) | Known scored output tokens | Upstream reward | Output file |
|---|---:|---:|---:|---:|---:|---|
| Inkling Worker, 64 requests | 340.43 | 5.84 | 363.22 | 34,606 | 0 | Absent |
| Inkling Terminus-2 | 900.10 | 5.63 | 921.78 | 57,140 | 0 | Absent |
| Inkling Worker, 128 requests | 751.85 | 6.56 | 775.79 | 81,095 | 0 | Absent |
| Inkling pi | 117.16 | 5.56 | 139.16 | 13,655 | 0 | Absent |
| Qwen RANA Worker, 128 requests | 875.80 | 6.61 | 899.28 | 67,998 | 0 | Absent |

Cold image preparation took 97.82 seconds after the package download, with cached Docker base layers. The whole Harbor trial includes environment and agent setup, agent work and verification. Server startup and the one-token warmup have separate measurements in the receipt. Terminus output usage covers 51 completed scored responses. Eight other calls returned HTTP 400, and one exchange was still open when the 900-second agent limit elapsed.

The 64- and 128-request Inkling Workers both exhausted their request allowances without submitting a file. Only the effective request limit and its displayed value in the initial prompt changed. The trajectories diverged on the first tool call. Both listed `/workspace`, then the 64-request run counted lines in the input or searched for it, while the 128-request run listed `/app`. Later, request 126 of the longer run used 14,403 tokens in 99.64 seconds, repeating a short punctuation fragment 4,691 times before hitting its output limit without a tool call. Neither run triggered the repetition detector. A single trajectory at each setting cannot establish how extra capacity usually affects the outcome.

Pi stopped after 23 scored calls without a clean final assistant message. As its context filled, its nominal 8,192-token output cap fell as low as one. The final response reached that limit. The evidence collector initially mistook that scored request for a second warmup. Its phase was recovered from the original pi request files. All 23 full prompts rendered by the original server matched independent CPU replay byte for byte. Replaying the final captured request with the pinned template also yielded native effort 0.2.

Qwen stopped after 40 model requests and 45 tool calls. Its Worker reported insufficient context headroom after processing observations. It generated 67,998 tokens, reset context four times and submitted no file or final handoff. All five scored runs therefore missed the required output file.

The first Worker’s outer guard received SIGTERM after Harbor and its backend closed. Its full guard-return time is unavailable. The operator recovered the voice group and verified all eight original service states. The pi session also restored after its evidence collector stopped. The pending Qwen arm ran in a fresh session. All scored submissions and verifier results were retained. [Portable results and receipt digests](../../results/harbor-gcode-to-text-084.json)

## A 64K context

A follow-up held the 128-request Inkling Worker recipe fixed and doubled the server and Worker context windows. Both configurations kept all 49 target layers and all 4 draft layers on the GPU. The first rendered prompts and tool actions were identical. On the first request, available output capacity rose from 28,398 to 32,768 tokens.

At 64K, the Worker wrote and read back a 13-byte file on request 27 with 31,228 input tokens. Its final handoff on request 29 was the first input above 32K, at 33,224 tokens. It finished in 181.22 agent seconds, generated 18,892 tokens and had zero context resets. The 32K run peaked at 27,505 input tokens, reset seven times and exhausted its 128 requests. The 64K submission mistook an object name for the printed text. The grader returned 0, and the submitted text was 24 edits from the sealed transcription. This is one realized trajectory per context size. [Context comparison and receipt digests](../../results/harbor-gcode-context-064.json)
