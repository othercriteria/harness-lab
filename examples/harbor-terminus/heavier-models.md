# Heavier models on the local Harbor Worker

GPT‑OSS‑120B MXFP4 had previously passed a small coding task on this workstation. The heavier-model investigation asks two further questions. Can a complete Worker session use the model’s native tools on Harbor? Can it solve a hard task where a faster model has sometimes succeeded?

## GPT‑OSS integration checks

Worker used seven tools, a 24,576-token context, low Harmony reasoning effort and temperature 1.0. The recipe allows one required tool call per response and a native allowance of 1,024 tokens each time reasoning opens. The Harbor agent allowance was 900 seconds, with independent request, tool and cumulative output limits. Each task had its own backend startup and a one-token warmup with its actual task prefix.

| Public task | Agent time | Generated tokens | Upstream reward | Independent artifact check |
| --- | ---: | ---: | ---: | --- |
| Log summary by date range | 27.3 s | 648 | 0 | Five of 15 counts matched. |
| Self-signed development certificate | 28.4 s | 710 | 1 | The report omitted the start of validity. |

Both Workers wrote their artifacts and finalized in two requests. On the log task the script matched severity words anywhere on each line. For example, it reported 414 errors for the reference day, whose actual count was 370. Its handoff cited the successful execution of the script. On the certificate task, independent checks confirmed the key, signature, validity duration and both required subject attributes. The public brief also required both validity dates in the report, which contained only the expiration date.

The first server took 151.2 seconds to become ready. Its log-task warmup took 16.4 seconds. The first scored request reused 2,722 of 2,723 prompt tokens, then generated at 31.0 tokens per second. The certificate server started in 8.5 seconds with the same weights recently used. Agent time in the table begins after setup and warmup.

## Interpreting the hard task

The original plan conditioned a Rust/C++ polyglot trial on a fully accepted positive control. Neither control met that condition. We retained both results and registered a separate exploratory attempt after verifying tool rendering, execution, artifact transfer, scoring and handoff on both. The new attempt started from the public brief without any earlier solution or trajectory.

On this previously exposed task, one earlier Qwen Worker produced a file that compiled under both toolchains and passed all five graded inputs in 607.2 seconds. The public brief, compilers' Dockerfile, test driver and assertions have the same bytes. The current verifier uses the newer Docker init configuration. The earlier Qwen and later GPT‑OSS attempts differ in seed, model, recipe and harness settings. [Earlier Qwen result](scheduling.md#what-changing-the-budgets-bought) · [Verifier configuration change](verifier-modes.md)

GPT-OSS returned two native blocker calls in its first two requests. It described the polyglot as an open problem and assumed that the Rust and C++ programs had to share the same implementation. The brief allows each compiler to see different code in the same file. Worker rejected both handoffs because they supplied neither evidence nor an explanation in the unverified field. The next request contained both rejection notices, including their original arguments, as literal text in user messages.

In request 003 the model sketched a Fibonacci implementation and noticed that its Rust single-line comment could only hide one line. It then wrote nine occurrences of `finish_attempt` into visible text while trying to end its response. “Done” occurred 274 times in reasoning and 982 times in visible text. The backend logged 915 natural reasoning-block endings and 914 reactivations. No block exhausted its allowance. The eighth reopening came 189.5 seconds into the request. None of the four scored control requests reopened reasoning. The request exhausted its 21,291-token output allowance in about 728 seconds and returned zero native tool calls. Exact repetition detection also missed both returned text fields in offline replay. The verifier found no source file.

We replayed the same next turn three ways, with a ceiling of 3,072 output tokens each and no action execution. The original rendered prompt with required tool choice yielded a native blocker (536 tokens). With automatic choice, it returned ordinary text containing a blocker (544 tokens). Representing the two rejected calls as native assistant calls and tool errors with explicit state feedback yielded another native blocker (490 tokens). Both native calls passed the argument validator. Every reply still classified the feasible task as an open problem without testing either compiler. None reproduced the long channel loop. These were cold, capped continuations at one seed, and the original scored request reused 2,786 prompt tokens. The results give us no reason to change the general repair interface or add an abort rule. [Inert replay results](../../results/gpt-oss-repair-169.json) · [Harmony follow-up](https://github.com/othercriteria/harness-lab/issues/169) · [Native message and stop tokens](https://developers.openai.com/cookbook/articles/openai-harmony/#message-format) · [Pinned backend budget implementation](https://github.com/ggml-org/llama.cpp/blob/ddf48f85c933c1f438212a02eb21e7b001d2d37d/common/reasoning-budget.cpp#L137-L151)

## Buying throughput with two more GPU expert layers

On the RTX 4090, the registered baseline keeps 28 of 36 routed-expert layers on the CPU. Moving two of those layers to the GPU (`--n-cpu-moe 26 --fit-target 1408`) raised its model buffer from 14,550.73 to 17,786.52 MiB. We alternated fresh baseline and treatment servers in A/B/B/A order, reversing the two inputs in the second replicate. Each input had an uncached and a cached request with a ceiling of 256 generated tokens. No generated tool calls executed.

| Measure | 28 CPU expert layers | 26 CPU expert layers |
| --- | ---: | ---: |
| Aggregate decode, generated tokens / backend generation seconds | 29.5 tok/s | 32.2 tok/s |
| Aggregate cold prefill, evaluated tokens / backend prefill seconds | 189.0 tok/s | 207.7 tok/s |
| Wall time on an uncached 9,934-token prompt | 57.1–60.9 s | 53.4–54.0 s |
| Minimum sampled free VRAM across both servers | 4,466 MiB | 1,333 MiB |

Both placements reused all but one prompt token on every warm request. The second baseline server decoded more slowly than the first. Returned text and natural stop length also varied on the longer input. The two replicate pairs favor the tighter placement for controlled runs. Task success and desktop headroom during competing workloads remain separate questions. [Placement timings and restoration receipt](../../results/gpt-oss-expert-placement-165.json)

## DeepSeek cold prompt on the retained weights

The 311.8 GiB UD-Q2_K_XL DeepSeek-V4.1-Flash-1017 weights ran with a 150 GiB scope, an 8,192-token context and seven Worker tool definitions. The backend took 2.6 seconds to reach HTTP readiness. The first request then had to process 3,667 uncached tokens. Its first 256 took 370.7 seconds. By 533.6 seconds, the backend had reached 768. At 569.5 seconds the host swap-out counter had grown by 139.1 MiB against a 128 MiB guard. The experiment scope peaked at 108.0 GiB with zero local swap. The host-wide counter includes other processes.

The guard stopped the run before any generated token, native tool call or cached second turn. An earlier attempt failed before HTTP dispatch and another was stopped to correct the tool-continuation history. None supplies a task-quality measurement. This cold-prefix result makes paging and prompt evaluation the first questions for a different runtime or a smaller working set on this host.

[DeepSeek qualification and timings](../../results/deepseek-tool-qualification-165.json) · [GPT-OSS qualification and audit receipts](../../results/harbor-gpt-oss-120b-165.json)

Xolotl reports 178 prompt tokens/s at 6.1K tokens on a 24 GB RTX 4090, using its own mixed quant and NVMe. Its 8K-prompt ablation found a gain from 54 to 103 tokens/s when a layer’s experts were loaded once for the whole prompt. The retained Lab weights were on SATA SSD RAIDZ1 and ran with CPU experts, a 128-token microbatch and no explicit expert cache. The coding-pruned ISTA weights offer a different experiment with a 72.1 GB transformer and separate 110.6 GB lookup tables. The next admission should measure cold prompt, tool execution and cached continuation under the same host guard. [Single-card results](https://github.com/BarachielFallen/xolotl/tree/f7c561b7d4e1ca4ae9c7303adf253cc52fc28e16) · [DeepSeek follow-up and candidate weights](https://github.com/othercriteria/harness-lab/issues/171)

## Qwen3.8-Flash-Next mapped Worker

Select `--profile flash-next-mapped-32k` with an explicit Worker. The profile uses both retained IQ4_NL shards (102.05 GB total), CPU experts and the pinned 32,768-token mapped configuration. The native template defaults to xhigh thinking and preserves historical assistant reasoning. Sampling uses temperature 1, top-p 0.95, top-k 20, min-p 0, presence penalty 0 and repeat penalty 1. Tool choice is automatic. The normal Harbor Worker limits apply to generated tokens, requests and tools.

Before each scored trial, Worker renders and warms its seven-tool task prompt with one output token. The cold warmup permits 900 seconds outside the scored agent clock. Prior mapped runs needed 87 and 240 seconds for their first 1,211 and 1,245 input tokens. Inspect `warm/<trial>/warmup.json` for server timings and `trials/<trial>/agent/worker/request-001.response.bin` for prefix reuse. Launch through the restoring transaction with a 140 GiB scope, zero scope swap, at least 160 GiB available on entry and the 128 MiB global swap-out guard.

### What the two scored attempts did

| Task | Agent time | Returned output tokens | Reward | Independent result |
| --- | ---: | ---: | ---: | --- |
| Log summary | 396.3 s | 7,393 | 1 | All 15 counts and the evidence-backed handoff passed. |
| Rust/C++ polyglot | 900.1 s | 20,773 | 0 | No source file or final handoff. The sixth request timed out. |

Flash-Next inspected the log format and checked its result with a second implementation using shell and awk. It demonstrated why counting severity words anywhere in a message gives the wrong answer. Its 16 model calls took 391.7 seconds, including 314.6 seconds of generation and 76.5 seconds of prompt evaluation. The first successful workspace action came 7.9 seconds into scored time. The separate initial weights check took 120.4 seconds, server startup took 20.4 seconds, and the one-token warmup processed 4,158 input tokens in 307.9 seconds. The first scored response reused 4,154 of them.

On the polyglot, the model ran small compiler experiments in scratch files to check how the two languages parsed comments. Its fifth response explored a line-splicing technique and wrote out portions of a possible implementation in reasoning. That response used 15,154 tokens and 620 seconds of decode, then issued one shell call to create and list the destination directory. A separate reader found 23 fenced blocks in that response. Its full-file outline contained literal omissions, and subsequent blocks supplied separate fragments. There was no complete verbatim candidate to send to the verifier. The required source file was absent. Both attempts used separate servers and cold KV warmups. On Rust, the weights had recently been used, startup took 2.1 seconds, and a 3,930-token warmup took 32.4 seconds. This difference makes host and file residency important to report alongside first-prompt rates. The verifier phases took 5.9 and 5.6 seconds. [Frozen experiments and independent checks](../../results/harbor-flash-next-172.json)

### Expert placement on this workstation

These three fresh servers used the same IQ4_NL weights, native xhigh sampling, seed and 32K context. The latter two spent about 12,150 MiB of additional VRAM. The timing probes kept generated tool calls inert. Each server saw the same full 4,158-token Worker prompt, a short prompt, and the full prompt again with output capped at 128 tokens. A cold KV cache can coexist with resident weight pages.

| Measure | CPU experts, no cache | 9 expert layers on GPU | Individual-expert cache |
| --- | ---: | ---: | ---: |
| First full prompt, backend prefill | 32.80 s | 27.58 s | 31.65 s |
| Repeated full prompt, explicitly uncached prefill | 29.86 s | 24.92 s | 23.39 s |
| First cached full prompt, decode | 26.48 tok/s | 28.99 tok/s | 25.80 tok/s |
| Repeated cached full prompt, decode | 25.81 tok/s | 30.97 tok/s | 29.68 tok/s |
| Full-prompt output length with a 128-token ceiling | 124 | 128 | 76 |
| Minimum observed free VRAM | 14,118 MiB | 1,982 MiB | 2,027 MiB |

The fixed placement used `--n-cpu-moe 39` in place of `--cpu-moe`. Both fixed placements explicitly disabled repacking and matched the expected mapped buffers. The dynamic treatment kept CPU experts and used `--moe-cache-mib 12150`. It cached 4,607 expert slots and logged a 77.4% hit rate for small microbatches and 22.8% for large ones. It had the fastest repeated prefill. The fixed GPU layers had the fastest first prefill and both cached decode rates, so we selected them for the scored follow-up. Output lengths differed even with the same seed. These single sequential measurements support a recipe choice for this host and workload. [Placement, cache and resource receipts](../../results/flash-next-expert-placement-172.json)

### Scored Rust/C++ run with nine GPU expert layers

The selected placement solved `polyglot-rust-c` in **728.7 seconds** of the 900-second agent budget. Harbor awarded 1.0, and Worker submitted a handoff supported by its tool observations. An independent evaluator compiled the same 3,545-byte file with both compilers and checked both executables on 14 inputs, including 92, 93, 94 and 100. The verifier phase took 6.2 seconds. The full wrapper took 797.2 seconds, including a fresh server and a 26.8-second prompt warmup.

The two Rust runs used identical first-request bytes, native prompt renders, seed, task and image identities, sampling and harness limits. Across returned requests, decode rose from 24.3 to 28.8 tokens/s. Even at the higher rate the second response spent 448 seconds generating 12,803 tokens before issuing `mkdir`. Subsequent requests wrote the source, compiled it both ways, compared outputs and finalized. The improved attempt used 18,079 returned tokens in 11 requests. The baseline used 20,773 across five returned requests and timed out in its sixth. The improved run had at least 1,957 MiB of free VRAM across 892 samples. This pair establishes a verified solve on this workstation. The trajectories diverged on the first turn, so the difference in score cannot be attributed to throughput alone. [Matched Rust attempts and resource measurements](../../results/harbor-flash-next-cpu39-172.json)

### Other Flash-Next performance evidence

Flash-Next has 125B main parameters, of which 6B are active per token, plus 51B n-gram embedding parameters and a 4B multi-token prediction component. Keep the large lookup table off the accelerator while comparing ways to spend VRAM on the routed experts. The retained profile already uses the publisher’s thinking-mode sampling settings. Native low and medium effort are separate model treatments that can change the number and usefulness of generated tokens. [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) · [Qwen architecture paper](https://arxiv.org/abs/2608.30320)

The pinned llama.cpp supports a GPU cache of individual experts and reports hits, misses and bytes uploaded separately for small and large microbatches. A previous 4K-slot smoke with an 8 GiB cache decoded its coding and planning replies at 21.35 and 24.10 tokens/s. The earlier mapped baseline measured 12.72 and 21.07 tokens/s on the same short prompts, with uncontrolled file residency. For a direct comparison, hold the quant, native sampling, observed device memory, and Worker prompt constant across cache and fixed-layer placements. Measure prefill and generation separately. [Pinned expert cache](https://github.com/ggml-org/llama.cpp/blob/ddf48f85c933c1f438212a02eb21e7b001d2d37d/src/llama-moe-cache.cpp#L602-L614)

Alternative backends provide testable ideas and different operating points. NInfer reports 6.4% faster decode on a geometric mean across 45 paired 4090 measurements when pacing expert-cache updates, with identical generated tokens. Its experiments used IQ3_S and greedy sampling. Xolotl reports 127.8 decode tokens/s on a 24 GB RTX 4090 with a modified Swift 1.5 IQ3_XXS model. Reproducing that setup would be a joint model and runtime experiment. A separate llama.cpp fork found that default draft acceptance of 33–42% made native multi-token prediction slower than unassisted sampling under its tested conditions. For the Lab, qualify the actual draft weights and count accepted target tokens per wall second before adopting speculation. [NInfer measurements](https://github.com/iamwavecut/ninfer-all/blob/master/docs/qwen3-8-flash-next.md) · [Xolotl model identity and benchmark](https://github.com/BarachielFallen/xolotl/blob/f7c561b7d4e1ca4ae9c7303adf253cc52fc28e16/docs/xolotl/BENCHMARKS.md) · [Draft acceptance measurements](https://github.com/holden093/llama.cpp-qwen3.8-flash-next/tree/qwen3.8-flash-next)
