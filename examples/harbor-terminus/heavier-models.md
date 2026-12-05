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

This case motivates a short, inert replay of the repair turn. Its two controls show the model can make a native tool call under this recipe. The failed turn leaves open how the required-tool setting, the repair history and the native channel parser interact. [Harmony follow-up](https://github.com/othercriteria/harness-lab/issues/169) · [Native message and stop tokens](https://developers.openai.com/cookbook/articles/openai-harmony/#message-format) · [Pinned backend budget implementation](https://github.com/ggml-org/llama.cpp/blob/ddf48f85c933c1f438212a02eb21e7b001d2d37d/common/reasoning-budget.cpp#L137-L151)

## DeepSeek cold prompt on the retained weights

The 311.8 GiB UD-Q2_K_XL DeepSeek-V4.1-Flash-1017 weights ran with a 150 GiB scope, an 8,192-token context and seven Worker tool definitions. The backend took 2.6 seconds to reach HTTP readiness. The first request then had to process 3,667 uncached tokens. Its first 256 took 370.7 seconds. By 533.6 seconds, the backend had reached 768. At 569.5 seconds the host swap-out counter had grown by 139.1 MiB against a 128 MiB guard. The experiment scope peaked at 108.0 GiB with zero local swap. The host-wide counter includes other processes.

The guard stopped the run before any generated token, native tool call or cached second turn. An earlier attempt failed before HTTP dispatch and another was stopped to correct the tool-continuation history. None supplies a task-quality measurement. This cold-prefix result makes paging and prompt evaluation the first questions for a different runtime or a smaller working set on this host.

[DeepSeek qualification and timings](../../results/deepseek-tool-qualification-165.json) · [GPT-OSS qualification and audit receipts](../../results/harbor-gpt-oss-120b-165.json)

Xolotl reports 178 prompt tokens/s at 6.1K tokens on a 24 GB RTX 4090, using its own mixed quant and NVMe. Its 8K-prompt ablation found a gain from 54 to 103 tokens/s when a layer’s experts were loaded once for the whole prompt. The retained Lab weights were on SATA SSD RAIDZ1 and ran with CPU experts, a 128-token microbatch and no explicit expert cache. The coding-pruned ISTA weights offer a different experiment with a 72.1 GB transformer and separate 110.6 GB lookup tables. The next admission should measure cold prompt, tool execution and cached continuation under the same host guard. [Single-card results](https://github.com/BarachielFallen/xolotl/tree/f7c561b7d4e1ca4ae9c7303adf253cc52fc28e16) · [DeepSeek follow-up and candidate weights](https://github.com/othercriteria/harness-lab/issues/171)

## Qwen3.8-Flash-Next mapped Worker

Select `--profile flash-next-mapped-32k` with an explicit Worker. The profile uses both retained IQ4_NL shards (102.05 GB total), CPU experts and the pinned 32,768-token mapped configuration. The native template defaults to xhigh thinking and preserves historical assistant reasoning. Sampling uses temperature 1, top-p 0.95, top-k 20, min-p 0, presence penalty 0 and repeat penalty 1. Tool choice is automatic. The normal Harbor Worker limits apply to generated tokens, requests and tools.

Before each scored trial, Worker renders and warms its seven-tool task prompt with one output token. The cold warmup permits 900 seconds outside the scored agent clock. Prior mapped runs needed 87 and 240 seconds for their first 1,211 and 1,245 input tokens. Inspect `warm/<trial>/warmup.json` for server timings and `trials/<trial>/agent/worker/request-001.response.bin` for prefix reuse. Launch through the restoring transaction with a 140 GiB scope, zero scope swap, at least 160 GiB available on entry and the 128 MiB global swap-out guard.
