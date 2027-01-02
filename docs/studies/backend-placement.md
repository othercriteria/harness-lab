# What changed when we upgraded llama.cpp?

**Check GPU placement with the projector attached.** On our RTX 4090, changing only the server build almost halved Glimmer’s vision throughput. Retuning one memory setting recovered it. For stock Inkling 2 Mini, changing both build and placement cut the time for the same 13 requests from 38.37 to 24.73 seconds.

Keep the existing Glimmer recipes. The newer build reduced working memory on text, with little change in decoding speed. For stock Inkling vision, try the [optional profile](#try-the-inkling-profile). Neither result ranks models by correctness.

## Separating a backend change from a placement change

We compared each registered build with [b13895](https://github.com/ggml-org/llama.cpp/releases/tag/b13895) on the same desktop with about 20,000 MiB free at launch. Glimmer 1.5 used INT4 and DFlash 2. Stock Inkling used IQ4_NL and DSpark. Both had 32,768 tokens of context, Q8 KV, one slot and a maximum draft of seven. Each arm started a fresh server. Filesystem caches could be warm.

The [replay](../../examples/backend-replay/README.md) holds the request bytes fixed. Each text panel has six completions of 192 tokens. The vision panels include those six plus reports with the original view, the retained view, a replacement and a return to text, each with short and long prefixes. Inkling asked to see the image again before reaching 192 tokens on the long return, so its fixed comparison excludes that request throughout. We retain every observation. The table shows pooled server decode rates, summed completion HTTP time excluding separate count requests, server startup and the lowest sampled free GPU memory. We sampled every 200 ms, so transient dips can be lower.

| Model and mode | Build | Fit target (MiB) | Tokens/s | Warm total (s) | Startup (s) | Free (MiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Glimmer high, text | b13494 | 1536 | 162.2 | 8.15 | 5.8 | 2640 |
| Glimmer high, text | b13895 | 1536 | 161.7 | 8.06 | 6.3 | 2811 |
| Glimmer low, text | b13494 | 1536 | 102.7 | 12.27 | 6.0 | 2581 |
| Glimmer low, text | b13895 | 1536 | 104.9 | 11.93 | 6.6 | 2831 |
| Glimmer high, vision | b13494 | 1536 | 138.1 | 25.86 | 7.6 | 715 |
| Glimmer high, vision | b13895 | 1536 | 73.8 | 44.53 | 9.1 | 1297 |
| Glimmer high, vision | b13895 | 1024 | 141.6 | 25.35 | 7.6 | 782 |
| Inkling, text | b13171 | 1536 | 109.2 | 11.86 | 17.3 | 606 |
| Inkling, text | b13895 | 1536 | 110.1 | 11.60 | 32.5 | 1637 |
| Inkling, vision | b13171 | 3072 | 74.8 | 38.37 | 26.0 | 1631 |
| Inkling, vision | b13895 | 3072 | 79.7 | 36.64 | 24.6 | 2730 |
| Inkling, vision | b13171 | 2560 | 84.8 | 33.91 | 26.0 | 1083 |
| Inkling, vision | b13895 | 2048 | 96.9 | 30.46 | 26.1 | 1838 |
| Inkling, vision | b13895 | 1024 | 120.0 | 24.73 | 17.0 | 919 |

**Glimmer.** On text, the initial target and draft compute reservations fell from 191 and 465 MiB to 147 and 175 MiB. The final target reservation fell from 465 to 204 MiB. With vision, the newer fitter included a separate draft estimate and missed its free-memory target by 261 MiB. It put 51 of 53 target layers on GPU. Lowering `--fit-target` by 512 MiB restored all 53. Setting `--checkpoint-min-step 2048` on top of that gave 25.41 seconds and no improvement in prefix reuse.

**Inkling.** Both builds reported 49 of 49 layers on GPU even with expert weights on CPU. Compare the [CUDA weight buffers](../../examples/backend-replay/servers.csv) instead. The two middle placements at 2,560 and 2,048 MiB put the same 14,954 MiB of target weights on GPU. The tightest new placement reached 16,331 MiB and skipped the fit search. At the original and tightest settings DSpark accepted 1,511 and 1,509 draft tokens respectively on the fixed rows. The gain survived similar acceptance counts.

The new server reported outer-product support on the Inkling target, consistent with the [depth-mix implementation](https://github.com/ggml-org/llama.cpp/pull/35361). We did not disable a single kernel to measure its contribution. At 3,072 MiB, requesting BF16 activations on the new build gave 82.2 tokens/s and 35.78 seconds. The target accepted the option, the draft fell back to F32, and the [short decode path](https://github.com/ggml-org/llama.cpp/blob/af9545a50850bd6ccde01ff25f4b419139dacd29/src/models/inkling2.cpp) still uses F32. Keep the default activation setting. Swift weights and variable loops were outside this test.

## Where vision time goes

All 284 preflight counts matched completion usage. The 32 requested file calls parsed correctly. All 67 color answers and nine arithmetic returns were correct. This checks short and long inputs, tool history and attachment replacement. A split-color control alone would miss a legend error.

* **Pixels.** The [image inputs](../../examples/backend-replay/images.json) were still PNGs. There was no video demux or OCR step. Extracting and writing the right half of a decoded 720 × 720 frame took 8 ms. A separate five-repeat probe inside the isolated reader put median open, decode and white compositing at 24 ms for that source. Resizing was negligible. On a 1,440 × 1,440 control, conversion took 43 ms and shrinking to 768 × 768 took another 32 ms. That larger source was a CPU control only. Normalized PNG encoding took 3–6 ms on the source examples.
* **Isolation.** On the status board the normal reader took a median of 294 ms across six calls. Mounting a preassembled read-only dependency tree took 111 ms and returned identical bytes. Verifying that tree separately took about 410 ms. At one view per assignment we lose time, even ignoring construction. Keep the isolated reader unchanged.
* **Request preparation.** Serializing a prepared vision request typically took about 0.1 ms. Median HTTP token-count time fell from 30 to 15 ms between the two fully placed Glimmer vision arms. For Inkling it went from 16 to 11 ms across the original and tightest arms. These are separate from image preparation and from the completion clock.
* **Cache behavior.** Glimmer reused 8,694 of 8,717 tokens on the retained long board view on both builds. No image batch ran again. Stock Inkling reused 8,209 of 8,515, then evaluated the image again. In the tight arm the retained image took about 9 ms to encode and 62 ms to feed through the model, inside 474 ms of prompt processing. The same arm took 2.04 seconds to prefill 8,220 fresh tokens for the long tool call. Reusing a PNG in the client would not remove that server work.
* **Generation.** In the tight Inkling arm, 2,496 tokens took 20.8 seconds to generate against 3.35 seconds of reported prompt evaluation. Keep the single current image and exact preflight. The larger opportunity here was placement.

## Did Worker finish useful work?

Each [live trial](../../examples/backend-replay/live.csv) used a fresh process, warmed the current public prefix, then ran the ladder Worker and its isolated checks. Times below include verification. They exclude loading, warmup, cleanup and subsequent handoff review. The inputs and protocols came from [the checkout under test](https://github.com/othercriteria/harness-lab/commit/e6eae5332fc4748398584556f676202d673417ae) with temporary profile registrations. These are one-seed development checks.

| Task | Build and fit (MiB) | Task time | Generated tokens | Review |
| --- | --- | ---: | ---: | --- |
| Git, Glimmer low | b13494 / 1536 | 10.52 s | 845 | Accepted |
| Git, Glimmer low | b13895 / 1536 | 9.06 s | 736 | Accepted |
| Switchyard, Glimmer high | b13494 / 1536 | 15.89 s | 1904 | Accepted |
| Switchyard, Glimmer high | b13895 / 1024 | 14.76 s | 1805 | Accepted |
| Board, Inkling | b13171 / 3072 | 18.39 s | 1742 | Wrong legend |
| Board, Inkling | b13171 / 2560 | 17.29 s | 1820 | Passed checks, weak evidence for duplicates |
| Board, Inkling | b13895 / 3072 | 17.49 s | 1765 | Passed checks, false handoff detail |
| Board, Inkling | b13895 / 2048 | 11.98 s | 1205 | Accepted |
| Board, Inkling | b13895 / 1024 | 9.54 s | 1099 | Accepted |
| Switchyard, Inkling | b13171 / 3072 | 29.16 s | 2977 | Accepted |
| Switchyard, Inkling | b13895 / 1024 | 15.84 s | 2469 | Accepted |

The first Git pair straddled [midnight](https://github.com/othercriteria/harness-lab/issues/599). The original build passed in 9.81 seconds. The challenger stopped before its first scored generation because the template’s date changed between warmup and scoring. The receipt includes both attempts. We reran both arms. Each same-task, same-model comparison above had matching rendered warmup prompts.

The original board submission kept the starter’s reversed circle and diamond. Its own test repeated the error. The other old-build submission claimed duplicate coverage after checking repeated states with distinct labels. The new build at the original fit target repaired the renderer but claimed an unknown state would raise `KeyError`. Its code iterates known states and skips unmatched entries. Unknown states fall outside the contract, so that error affects the report alone. The two tighter profiles both checked identical duplicates.

On Switchyard the two Inkling commands took 61.07 and 38.02 seconds including loading and cleanup. The faster submissions on both Inkling tasks also generated fewer tokens. Use the fixed-length replay for speed estimates. Nothing here establishes a change in reliability or qualifies a different draft, context size, or cancellation policy.

## Try the Inkling profile

Follow [ladder setup](../ladder.md#read-a-status-board) with the stock Inkling IQ4_NL target, Q8_0 DSpark draft and matching [projector](../../configs/projectors.json). The optional flake output pins the tested CUDA archive. Keep a close eye on headroom during a first run. The [older fit failure](switchyard.md) occurred on another build. Copying the lower target to that build could exhaust VRAM.

```sh
nix build --no-link .#lab-llama-server .#ladder-image-decoder
python scripts/lab.py pilot --warm-current-prefix \
  --tasks status-board-visual --protocol board-visual-60-v1 \
  --profile inkling-iq4nl-b13895-32k-dspark-n7-fit1024 \
  --seeds 58402 --output "$LOCAL_HARNESS_ROOT/runs/inkling-board-example" --dry-run
```

Inspect the plan, check the host and choose a fresh output path before removing `--dry-run`. The ladder defaults and previous backend pins remain unchanged.
