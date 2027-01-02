# Can Agnes 3.1 Flash do local Worker jobs?

Yes, with a qualification. On an RTX 4090, the IQ3_M build used tools correctly and delivered the Git backport. It also produced working Tabreport code but ran out of time before handing it back. Keep Glimmer as the first choice for these jobs.

The [C4 resharding trial](../../examples/harbor-terminus/reshard-c4-data.md) put both models on a fresh Terminal-Bench task with a full hour available. Glimmer handed back working scripts in 77 seconds. Agnes exhausted its context resets.

We also tried [three earlier challenges](../../examples/harbor-terminus/harder-worker.md). Agnes handled async cleanup in 85 seconds, but failed to deliver a working dual-language program or a circuit. Glimmer passed all three at both low and high effort. On the [Scheme interpreter](../../examples/harbor-terminus/harder-worker.md#could-the-interpreter-run-itself), Agnes delivered no file. Both Glimmer artifacts passed, but only low submitted.

## The cost of delivery

One seed per task, both previously used in development. We alternated model order. Ready seconds include isolated verification. Batch seconds also cover the process launch, weight metadata check, server load, prefix warmup and teardown for that one attempt. Filesystem caches could be warm. The separately timed review and extra probes are outside both clocks.

| Task | Worker | Tokens generated | Ready | Batch | Canonical checks | Accepted handoff |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Git smoke | Agnes | 1,234 | 19.7 s | 37.9 s | Pass | Yes |
| Git smoke | Glimmer | 725 | 9.2 s | 25.9 s | Pass | Yes |
| Tabreport | Glimmer | 2,552 | 23.8 s | 40.9 s | Pass | Yes |
| Tabreport | Agnes | 8,760 | 106.8 s | 124.0 s | Pass | No |

The 120 s Tabreport protocol reserves time for evaluation. Agnes spent the end of the agent phase fixing its own expected values for mixed-case sort order. It changed the test to check the specified sort key and left an unused expected list. The last in-session suite run was red. A separate isolated replay of the final files passed all 31 tests. There was no submission.

Glimmer accurately reported 24 tests passing. Its tests left files open and one assertion compared a file to itself. Nevertheless, its suite caught six of the seven [previously used mutations](january-worker-screen.md#what-did-the-extra-time-buy), against five for Agnes. Only Glimmer caught a zeroed addition delta. Both missed the stdin exit-code mutation. Both passed the carriage-return CSV check and printed a module-import warning. The [record](../../results/agnes-flash.json) includes the individual checks.

## What actually fit?

The [community conversion](https://huggingface.co/Preyazz/Agnes-3.1-Flash-GGUF) maps [Agnes](https://huggingface.co/Agnes-AI/Agnes-3.1-Flash) to Qwen4Exp, including the delta and global attention layers. We inspected the mapping and used the existing CUDA build of llama.cpp at `b13895`. No repository plugin or custom model code ran. We checked the GGUF SHA-256 and compared its embedded template byte for byte with the downloaded template.

The 10,987 MiB n-gram table stayed on CPU. With 32K context, Q8 KV and explicit tensor placement, the backend could only warn when the requested 1,536 MiB reserve was infeasible. Check available VRAM before reuse. A sample every 200 ms can miss brief peaks.

| First expert layers on CPU | CUDA model | Minimum sampled free | Prompt tokens/s | Generated tokens/s |
| ---: | ---: | ---: | ---: | ---: |
| 9 | 15,552 MiB | 3,086 MiB | 2,027 | 74 |
| 3 | 17,634 MiB | 991 MiB | 3,723 | 97 |

The speed columns use the first uncached 10,181-token synthetic prompt and 192 output tokens per placement. The second placement benefited from the first load. Server startup fell from 42.3 s to 4.9 s, so do not attribute that difference to placement alone.

Use `agnes-31-flash-iq3m-b13895-32k-low-cpu3` for this text experiment. The comparator was `muse-glimmer-15-int4-b13494-32k-low-dflash7`. They have different backends, samplers and decoding strategies. Low effort is a template setting specific to each model.

## What did the tool probe establish?

At each placement Agnes requested the right file and submitted the correct value and observation ID in three variants of the reply. The template rendered off as a closed thinking block and medium as high. The arithmetic probe returned 42 in both modes. Prompt token counts agreed across template tokenization, the input-token endpoint and completion usage.

Literal `<think>` and `<|im_start|>` in tool data still became special IDs 248068 and 248045 when tokenizing the rendered prompt with special parsing enabled. The reference encoder distinguishes data from control text. Correct answers here establish neither tokenizer parity nor robustness to misleading input. Vision and speculative decoding for Agnes remain untested.
