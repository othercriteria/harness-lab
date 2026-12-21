# Write a compressor

**Later success.** Glimmer 1.5 with pi and one Lab continuation produced
a 2,474-byte stream. The original decoder reproduced the input exactly.
The [continuation study](pi-recovery.md#did-the-extra-work-produce-a-solution)
keeps this run separate from the original ten attempts below.

Terminal-Bench 2.1 supplies a C decompressor, its executable and 4,868 bytes of text. The deliverable is a binary file, `/app/data.comp`, of at most 2,500 bytes. The agent can inspect and exercise the decoder in its disposable workspace. Harbor transfers the candidate to a separate verifier that recompiles the original decoder and checks existence, decoded text and compressed size. This makes a short invalid stream distinguishable from a correct stream that misses the size target. [Pinned upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/write-compressor)

The upstream oracle passed all three checks. An empty workspace failed all three. The scripted Worker transferred its six-byte marker, which passed existence and size and failed decompression. A fresh hosted reviewer received only the instruction, decoder source and original text. Its sealed generator produced 2,274 bytes and passed all three checks. An initial verifier rehearsal put the compiled decoder on a non-executable temporary mount. Replaying the same bytes on an executable verifier work directory resolved that setup failure.

The overlay uses the digest-pinned upstream image, supplies Python 3 for the Worker adapter, and installs the verifier dependencies during image construction. Both environments run offline. The verifier uses the fast init configuration. From the Lab dev shell, use a fresh bulk directory for preparation and the CPU controls.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" write-compressor
```

[Harbor setup and GPU session instructions](README.md#set-up-a-task-by-name)

## Frozen model and harness panel

None of the ten local attempts passed. Two left binary submissions and neither decoded to the original text.

Each cell received the same public task, a 900-second agent ceiling, 32K context and seed 19550. A single GPU ran the ten cells in their frozen order. Models were warmed before scoring. Worker sent the registered sampler on four of six profiles. On b12966 Inkling and Qwen3.8, both Worker and pi requested only temperature 0.6 alongside the seed. The Inkling backend supplied top-k 50 and top-p 1.0, while Qwen supplied 20 and 0.95. [How to compare sampling](README.md#which-sampler-ran) The frozen schedule described both Terminus-2 cells as stock. The saved configurations select upstream Terminus-2 for Inkling and the Lab’s bounded length-recovery adapter for Qwen3.8. Pi used its existing sampling and output limits. Two models crossed all three harnesses, while four additional recipes ran on Worker. This was one attempt per combination on a task new to the Lab. Training exposure is unknown. The table reports agent time. Verifier times, exact profile names, artifact digests and individual test results are in the [panel receipt](../../results/harbor-write-compressor.json).

| Model recipe | Harness | Agent seconds | Candidate bytes | Decoded original | Upstream reward |
| --- | --- | ---: | ---: | --- | ---: |
| Qwen4 MTP2 | Worker | 626.1 | Missing | — | 0 |
| Qwen3.8 base, RANA precision layout | Worker | 900.0 | Missing | — | 0 |
| Qwen3.8 base, RANA precision layout | Terminus-2 | 900.0 | 4,008 | No | 0 |
| Qwen3.8 base, RANA precision layout | pi | 282.7 | Missing | — | 0 |
| Stock Inkling, low | Worker | 702.0 | Missing | — | 0 |
| Stock Inkling, low | Terminus-2 | 900.0 | 2,536 | No | 0 |
| Stock Inkling, low | pi | 70.8 | Missing | — | 0 |
| Swift-Inkling, medium | Worker | 900.0 | Missing | — | 0 |
| DaisyRose, medium | Worker | 900.0 | Missing | — | 0 |
| Variable-loop Inkling, three passes, zero reasoning budget | Worker | 615.9 | Missing | — | 0 |

## How the attempts ended

At seed 19550, both Terminus-2 runs built encoders and left binary submissions. Qwen3.8's stream was 4,008 bytes and stock Inkling's was 2,536 bytes. Both failed to decode under the upstream tests. In separate bounded replays the original executable emitted zero captured bytes and exited on a signal in both cases. Size alone overstates how close the Inkling attempt came. Worker and pi left the deliverable path empty with those same two models.

Both pi sessions stopped on a length finish, at very different points. Stock Inkling spent all 8,192 tokens of its third response after two inspection calls. Qwen3.8 got through 15 assistant messages with tool calls before its 16th request was sent with only 451 output tokens. The last response consumed exactly 451. Both sessions still had several minutes of agent time. A continuation experiment has two distinct cases to cover. [Bounded pi continuation issue](https://github.com/othercriteria/harness-lab/issues/258)

Qwen4/Worker used 114,323 output tokens in nine requests. Four responses finished at their output limit. Each of its last three used the entire remaining allowance of 19,296 to 19,436 output tokens and reached 32,512 total tokens. A larger window would give those turns more runway, with unknown effects on completion. Worker recorded a repeated-format stop after 626 seconds without a deliverable. Replaying the existing exact reasoning repetition detector over all nine returned responses yielded zero triggers. Stock Inkling/Worker, on the other hand, generated five retained-prefix loop receipts. Its reported output-token total is unavailable after interruptions. The 42,467 tokens on completed requests are a partial count.

The three-pass Inkling Worker reached a different extreme. It submitted an accurate incomplete handoff on model request 256, after 252 tool calls. At one point it reread the same 318-byte slice of input 32 consecutive times. The command and its captured stdout, stderr, exit status and stop reason all matched. It eventually resumed debugging its encoder. That recovery makes the case particularly useful for testing a warning and measuring the cost of an automatic stop. [Tool-action repetition issue](https://github.com/othercriteria/harness-lab/issues/279)

## Qwen4 context headroom

The 32K MTP2 backend allocated 340 MiB for the target KV cache, 85 MiB for the target indexer, and 64 and 16 MiB for the corresponding draft caches. The smallest sampled free device memory was 216 MiB. With these data types and placements, another 32K cells would add about 505 MiB before compute-buffer changes. A 64K experiment on this 24 GiB GPU would need to make room and measure a sustained long request. The panel contains no 64K trial.
