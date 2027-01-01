# Where does Glimmer benefit from less reasoning?

On the reference RTX 4090, reducing reasoning effort shortened two familiar tasks. It also changed what the Worker delivered. On Tabreport the model wrote fewer tests and caught fewer injected defects at low effort. The task requires focused regression tests but leaves their breadth open.

## Cross effort with draft length

We ran the same four settings on [Tabreport](../../tasks/tabreport-diff/public/task.md) and [Event v12](../../tasks/event-import-guided-v12/public/task.md). Each saw three new seeds per task, with the recipe order reversed on Event. Each group of three shared a server. Worker used the [official Muse Glimmer 1.5 INT4 target and DFlash 2 draft](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF), llama.cpp `b13494`, a 32,768-token window, Q8 KV, temperature 1, top-p 0.95 and top-k 64. The template renders low and medium as strengths 8 and 32. Draft length is the maximum tokens proposed at once.

| Effort | Draft | Tabreport | Event | Total | Generated tokens | Accepted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Medium | 7 | 99.04 s | 91.51 s | 190.55 s | 21,070 | 5/6 |
| Low | 7 | 57.85 s | 62.91 s | 120.76 s | 13,474 | 5/6 |
| Medium | 15 | 100.66 s | 93.79 s | 194.45 s | 21,677 | 6/6 |
| Low | 15 | 60.18 s | 58.24 s | 118.42 s | 13,942 | 6/6 |

Dropping effort saved 37–39% at either draft length. Extending the draft moved the total by about 2% in opposite directions. It also changed which solutions we saw. Treat the two extra acceptances as a lead. Both came from the same seed on the same task.

All 24 attempts finished cleanly and passed the standard checks. On Event seed `50113`, both seven-token runs caught a storage error as a duplicate. Their summaries claimed rollback on failure. In the isolated replay they instead committed the earlier pending row. The same pattern appeared in the [previous ladder screen](glimmer-ladder.md).

Seconds run from a ready model through isolated verification. A separate review checked the final claims and replayed two past objections. Can an embedded carriage return survive the CSV round trip? Does an unexpected SQLite insert rejection roll back prior work in that import and leave the store reusable? We kept warnings separate. Ten of the twelve Tabreport submissions printed a Python module-import warning on success. The brief leaves successful stderr unspecified. Both submissions that claimed warning-free module execution passed that check.

For a job with an independent check, try `muse-glimmer-15-int4-b13494-32k-low-dflash7` in the [ladder example](../ladder.md). It changes effort alone. Keep medium when the assignment includes choosing what to test.

## What did the extra time buy?

After seeing the test counts, we made seven deliberately faulty variants of the public APIs. They silently deduplicate the second input, sort by raw spelling, zero the delta of an addition, accept an unknown format, strip CSV quotes, drop the empty CSV header or return failure after successfully reading stdin. Each variant changes one behavior. A control installs the same wrappers without a fault.

| Effort | Draft | Tests added across three Tabreport runs | Defects detected out of 21 |
| --- | ---: | ---: | ---: |
| Medium | 7 | 20 | 17 |
| Low | 7 | 11 | 12 |
| Medium | 15 | 17 | 16 |
| Low | 15 | 11 | 15 |

Each submission had seven chances to catch a defect. We ran the complete suite in fresh Python processes in isolated copies. The controls passed and the starter tests caught none of the seven. A test failure or error counted as detection. Tests that launched a separate CLI process saw the original implementation. The probes favor in-process API coverage, and we chose them after reading the tests. Use this as a reason to examine the value of the delivered tests on new work. It does not measure general test quality.

## What changed in llama.cpp?

A separate one-seed screen compared the same medium recipe with a seven-token draft on [`b13494` and `b13895`](https://github.com/ggml-org/llama.cpp/compare/b13494...b13895). The ready times for Git smoke, Tabreport and Event totaled 80.6 and 74.7 seconds. Tabreport went from 33.7 to 37.9 seconds and Event went from 34.2 to 25.9. Those sampled trajectories differ enough to obscure small speed effects. The newer build also [changes how tool calls are parsed](https://github.com/ggml-org/llama.cpp/pull/35283) and [reduces draft buffer reservations](https://github.com/ggml-org/llama.cpp/pull/33537). The final CUDA target compute allocation in the Git smoke logs fell from 465 to 203 MiB. A separate Nix build kept the installed backend unchanged.

An [upstream report](https://github.com/ggml-org/llama.cpp/issues/35808) describes a quadratic search for the tool name in long conversations. Worker sends tool call IDs without names, so the lookup applies here. We sampled 620 recorded pre-request template calls from 16 earlier Glimmer Harbor runs. The longest input had 38 messages and the median call took 15 ms. That measures the separate context check, excluding server-side generation. Checkpoints kept the visible histories short even on jobs with over 100 requests.

## Where could we spend the spare VRAM?

Glimmer's 32K text runs left roughly 2.7 GiB free at server shutdown. A Git smoke with 64K and Q8 KV passed. At 64K the target context allocation rose from 276 to 497 MiB. Swapping Q8 for F16 KV at 32K also passed. Neither short run tested retrieval near capacity. The largest request in the Glimmer screen used 19,060 tokens including its reply. If a longer assignment needs the space, try 64K text before adding more frequent checkpoints.

Images change the arithmetic. The earlier `switchyard-visual-glimmer-vision-001` run with a projector at 32K reported 606 MiB free at shutdown. Shutdown readings are snapshots and can miss transient allocations.

## Does Agent Venus change the choice?

[Agent Venus 35B](https://huggingface.co/inclusionAI/Agent-Venus-35BA3B) is an agent-focused derivative of [Qwen4 35B A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B). We compared [Bartowski's Venus IQ4_XS](https://huggingface.co/bartowski/Agent-Venus-35BA3B-GGUF) with [Unsloth's Qwen4 UD-IQ4_XS](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF). Different quantizers, so this compares two available deployments. It cannot isolate the effect of post-training.

Both used `b13895`, low reasoning effort, temperature 1, top-p 0.95, top-k 20, Q8 KV, 32K text and no speculative decoding. Both kept the per-layer embedding table and the first five layers' expert weights on CPU. The warmed Git prompts matched within each model across placement probes. Venus used full weight verification on the first three tasks and Qwen4 used registry metadata. Keep this asymmetry in mind when reading the batch durations.

| One seed per task | Qwen4 | Venus |
| --- | --- | --- |
| Git backport | Accepted in 17.3 s | Accepted in 16.3 s |
| Tabreport | Returned in 92.6 s | Timed out in 106.5 s |
| Event v12 | Accepted in 95.0 s | Accepted in 108.5 s |

Both Tabreport products passed the independent checks and extra CSV case. Qwen4's suite passed, but it twice claimed 15 new tests. The diff added 13 to the 21 supplied. Venus spent much of the session repairing its new tests. The final snapshot had a syntax error in the test module. Independent discovery reproduced it. The timeout already disqualified the submission. [Check required test deliverables separately](https://github.com/othercriteria/harness-lab/issues/585).

We repeated Git after loading both weight sets, then moved two more layers of experts onto the GPU. For each model the rendered warmup prompt matched byte for byte. The figures below come from a single warmup and one sampled trajectory per setting.

| Model | CPU expert layers | Warmup prefill | Decode tokens/s | Free at shutdown |
| --- | ---: | ---: | ---: | ---: |
| Qwen4 | 5 | 3.60 s | 114.0 | 2,227 MiB |
| Qwen4 | 3 | 1.75 s | 126.9 | 1,391 MiB |
| Venus | 5 | 2.81 s | 109.6 | 2,181 MiB |
| Venus | 3 | 1.82 s | 120.6 | 1,361 MiB |

With live headroom similar to this session’s, three CPU expert layers are worth trying first on another text run. Load time and filesystem cache state varied, and the five-layer probes ran first. These measurements do not isolate placement from run order. Neither recipe displaced Glimmer on these tasks.

## Other leads from the release survey

* [Agnes 3.1 Flash](https://huggingface.co/Agnes-AI/Agnes-3.1-Flash) is the next fit question. The [GGUF report](https://huggingface.co/Preyazz/Agnes-3.1-Flash-GGUF) describes CPU placement for its large embedding table and a patch to the converter. Its timings come from unified memory on Vulkan. [Check CUDA and the tool template first](https://github.com/othercriteria/harness-lab/issues/582).
* Before paying for new Glimmer weights, compare the built-in effort settings. [Thinkingless](https://huggingface.co/Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless) reports its best results at higher effort and regressions on hard coding cases at lower effort. [Hermes Agent LoRA](https://huggingface.co/AtomicChat/Muse-Glimmer-1.5-30B-Hermes-Agent-LoRA) changes the cancellation policy in its headline comparison, making it hard to isolate the adapter's contribution.
* [Neutrino 2](https://huggingface.co/FermionResearch/Neutrino-2) targets a smaller memory budget with a different runtime. [Hy4.1 Flash](https://huggingface.co/tencent/Hy4.1-flash), [Xing4.1 Flash](https://huggingface.co/XingChen-AGI/Xing4.1-Flash) and [Ling 3.3 Flash](https://huggingface.co/inclusionAI/Ling-3.3-flash) have 220B, 285B and 560B total parameters respectively. Running them here would make CPU offload a major part of the comparison.

The [L4 experiment](https://github.com/ggml-org/llama.cpp/discussions/35333) suggests a useful next question. Can a cheap first attempt followed by independent checks and a selective retry save time once we charge for review? [Test that on maintenance assignments](https://github.com/othercriteria/harness-lab/issues/583). Keep [backend qualification](https://github.com/othercriteria/harness-lab/issues/584) separate.

## Evidence limits

These are development tasks with prior model and operator exposure. Assume possible training contamination. Repeated seeds align inputs but do not force identical actions. The Agent Venus download and some isolated CPU checks overlapped the Glimmer runs. Trial times exclude model startup, warmup, post hoc probes and Maintainer review. The [campaign record](../../results/january-worker-screen.json) includes model pins, ordered runs, per-trial observations, batch clocks and the sensitivity probe. The [earlier ladder comparison](glimmer-ladder.md) used different clocks and seeds.
