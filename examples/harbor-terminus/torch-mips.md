# What gets lost at a checkpoint?

On two fresh Terminal-Bench 2.1 tasks, Glimmer finished a PyTorch repair with little context to spare and ran out of context building a MIPS interpreter. The longest successful write would itself have triggered an earlier reset under one of the proposals in [#499](https://github.com/othercriteria/harness-lab/issues/499).

| Task | Seed | Worker | Verifier | Resets | Handoff | Reward |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| `pytorch-model-recovery` | 50201 | 114.0 s | 9.1 s | 0 | Submitted | 1 |
| `make-mips-interpreter` | 50202 | 468.3 s | 36.4 s | 8 | Context exhausted | 0 |

These are development observations. Assume training exposure. Each task got one warm Worker attempt on its own backend with text Glimmer 1.5 INT4, DFlash 7, high effort and a 32K context. The limits were 256 requests, 256 tools, 131,072 generated tokens and eight resets. Both sets of offline controls and both independent first submissions passed their expected checks. [Frozen identities, trial measurements and diagnostic results](../../results/harbor-torch-mips.json)

## One threshold, three different decisions

Worker normally tries to save a summary when the next request has at most 8,192 tokens of room. Consider three points in the observed histories.

| Next request | Room | What actually happened |
| --- | ---: | --- |
| PyTorch 14 | 8,893 | Worker finished in 468 tokens. |
| MIPS 27 | 9,584 | A reply used all 9,584 tokens in 89.1 s and stopped inside a file write. No tool ran. |
| MIPS 50 | 12,277 | A 10,687-token reply took 69.0 s and created a 27,588-byte file. Only 1,469 tokens remained after the tool result. |

At 10,240, Worker would already have interrupted the PyTorch run before request 13. The same threshold catches the lost MIPS write locally. At 12,288 it also catches the completed write, just 11 tokens inside the threshold. These comparisons hold each prefix fixed. In a live trial the first timing change could alter everything that followed. The MIPS fallback came mainly from generating code, so clipping large observations alone would miss it.

### A useful pointer to stale information

At reset seven, Worker could not request a summary below the 2,560-token floor. It followed the [new pointer](checkpoint-replay.md) on its very first tool call. The first 4,000 bytes of `/history/m0104.json` included the entire previous summary, which said no files existed yet. The same command listed the workspace and counted 452 lines in the new file. The starter alone exceeded the 16 MiB tree comparison limit, so the notice had no file delta. [Follow-up on recent writes](https://github.com/othercriteria/harness-lab/issues/504)

Worker read the code and ran it. A floating-point register helper and Node's filesystem import both used the name `fs`, causing a syntax error. Reset eight preserved this diagnosis. Worker spent its last window surveying the guest again. Even with just 216 reply tokens available it asked for an instruction census. The output no longer fit. The verifier received the exact file from tool 58. An independent launch also exited 1 without a boot marker or frame. The agent ceiling was 1,800 seconds.

None of the 62 Bash calls repeated an exchange exactly. Using the [three-line test](repeated-actions.md#how-many-calls-repeated), no command bytes matched earlier spans, yet 211,511 of 420,121 output bytes did. We matched archived tool messages to outgoing requests by digest and excluded the final 1,142-byte result that never reached the model.

### What the summary preserved

The seven saved summaries cost 55.3 seconds of generation. The first used 356 words with no citations and produced a 4,308-byte notice. The second used only 231 words, yet its four citations helped bring the notice to 7,992 bytes. The first recorded how the guest clock advanced. The second asked to rediscover it after a shorter source read. The third treated an inactive filesystem definition as active. Rereading corrected that by the fourth.

All 24 rendered excerpts were clipped. Their first 128 characters contained only tool metadata, as did all 229 clipped excerpts among 293 excerpts from 90 older Harbor attempts. The missing beginning of the output mattered for locating the filesystem definition. Its enclosing conditional still required reading more source. [Excerpt rendering](https://github.com/othercriteria/harness-lab/issues/503) and [how much to save](https://github.com/othercriteria/harness-lab/issues/500) are separate questions.

### What counts as the first frame?

The upstream interpreter uses a companion file. A preparation transferring only `vm.js` failed the reference control. We retained that failure and disclosed the corrected transfer of `vm.js` and optional `memory.js` in the public brief before scoring. The independent solution needed just `vm.js`.

Upstream checks a boot message and compares an image after a wait. In separate offline runs we watched for the first completed save and sampled again one second later. Both controls produced the same 1,024,054-byte BMP at both observations. This covers those samples only. It cannot establish continuous rendering or general MIPS correctness.

## A model can pass without tuning

The PyTorch task asks for a reconstructed Transformer and a lower mean squared error after changing only its output layer. The state dictionary leaves choices such as attention head count and decoder inputs open. We loaded two copies of each submitted graph, restored the original state strictly in one and compared losses in evaluation mode on the same original dataset.

| Graph | Decoder supplied the target, before → after | Source alone, before → after |
| --- | ---: | ---: |
| Worker | 1.551031 → 0.017639 | 1.543385 → 1.280673 |
| Blind submission | 1.551031 → 0.472022 | 1.543385 → 0.733501 |
| Upstream solution | 1.555176 → 1.259894 | Requires a second input |

Worker left the input weights file intact and changed only the output projection and bias. Its handoff accurately reported the first comparison but omitted the input convention. Neither number estimates performance on unseen data.

**Both the Worker and blind graphs also passed all five checks with all 59 original tensors restored.** The verifier compares against a different graph with loss 1.555176. Both eight-head, batch-first graphs already beat that four-head, sequence-first baseline before fitting. The equal batch and sequence dimensions allow either layout. [Paired verification follow-up](https://github.com/othercriteria/harness-lab/issues/502)

## Follow-up with twelve resets and output excerpts

We [replayed the old evidence and retried MIPS once](../../results/harbor-mips-checkpoints-503.json). The renderer now takes its excerpt from the original bounded output when the observation ID and output hash match. It leaves the full message in the archive. Across 293 older excerpts, clipping fell from 229 to 168, and 145 empty blocks disappeared. The six nonempty blocks in the first MIPS attempt saved only 119 bytes in total. All 24 excerpts still needed clipping, but now they opened with actual output.

Harbor Worker also moved to twelve resets and 196,608 generated tokens for new trials. That extends the previous allowance by 16,384 tokens per additional reset. The token cap has bound on [other tasks](scheme.md). Neither MIPS run came close. The 8,192-token trigger, summary allowance, task clock, backend, seed and task preparation stayed fixed. The first model requests were identical, but tool arguments diverged at tool three, before either intervention. This is a combined operational check.

Glimmer used all twelve resets and 57,196 generated tokens. It wrote the interpreter in the last window, fixed an ELF offset error and ran a 110-second boot test that timed out. A final diagnostic filled the context. Worker stopped after 769.1 seconds without a handoff. The verifier took 36.3 seconds and awarded 0. A separate 30-second probe saw neither the boot marker nor a completed frame.

- All 33 resumed excerpts started without the metadata header. At reset eleven the 574-word summary and its accompanying information occupied 10,178 bytes. The next three calls inspected files, headers and source.
- At resets seven and nine a 12,000-byte result left 2,447 and 2,457 tokens free respectively. Neither result appeared as a tool message in any outgoing model request. Both remained archived. Worker immediately read the previous checkpoint in each case.
- On eight other resumptions the first command read the same 2,000 bytes of the oldest entries in the history manifest. Of 595,936 Bash output bytes matched to outgoing tool messages, 367,504 repeated earlier spans. Excluded from this count were the two results above and the final diagnostic.

The extra windows saw real implementation work. We cannot tell whether the shorter limit would have prompted an earlier write or how much investigation was necessary. Revisit this task after changes to recovery or implementation strategy.
