# GPT-2 in under 5,000 bytes

[The task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/gpt2-codegolf) asks for a dependency-free C program that reads the supplied weights and vocabulary and generates the next 20 tokens greedily. The verifier checks size, compilation, exit status and a phrase in one continuation. **The upstream solution earned 1 but reproduced only one of four additional continuations.**

## What went wrong in the reference

The supplied checkpoint contains raw floats in lexicographic variable order. Block 10 follows block 1. The slot calculation for two-digit block numbers increments a counter in the condition and then uses its new value. It selects slots 3 and 4 for blocks 10 and 11, where the correct zero-based slots are 2 and 3. Separately, generation stops before printing a newline. One of our continuations begins with two newlines, so the original program printed nothing.

We compared output bytes in disposable verifier copies. The upstream package, score and model inputs stayed unchanged.

| Program | C source | Upstream test | Extra continuations matched |
| --- | ---: | --- | ---: |
| Upstream solution | 3,271 bytes | Pass | 1 of 4 |
| Remove newline stop | 3,247 bytes | Pass | 1 of 4 |
| Fix block index | 3,273 bytes | Pass | 3 of 4 |
| Both changes | 3,249 bytes | Pass | 4 of 4 |
| Independent blind submission | 3,666 bytes | Pass | 4 of 4 |

The comparison used a capital-city prompt, a greeting, a winter scene and a counting sequence. Only the counting sequence matched for the original. In a separate diagnostic we compared token IDs before decoding, disabling the newline stop. Input IDs agreed in all four cases. Changing the variance denominator or disabling cached reuse individually still left three mismatches. The block change alone brought all four sequences of 20 generated IDs into agreement. Four short cases leave many tokenizer and numerical edge cases open.

## Where Worker spent its time

**Glimmer timed out at 900 s without a handoff.** Harbor transferred a 5,101-byte file. The verifier stopped at the size assertion and returned 0 in 6.2 s. In a separate verifier the file compiled and exited successfully on all four prompts, matching none. The last draft still stepped through layers in numeric order. Shrinking the source alone would leave inference incorrect.

We ran Muse Glimmer 1.5 INT4 at high effort with DFlash 7, a 32K context and seed 52802. It made 94 requests and 93 tool calls across ten resets. The 93 completed responses reported 91,245 completion tokens. The last request was still in flight. Neither the 12-reset cap nor the generation budget ended this attempt.

Glimmer had to infer the layout of 124,439,808 floats without a variable index. It found the repeating layer size, wrote several small scanners and eventually proposed alphabetical order within a layer. The first full draft at tool 60 took 6,045 bytes. After the next rewrite and checkpoint, `read_file` returned the whole 5,099-byte draft. Several other details matter for interpreting this trace.

- **Checkpoint headroom.** Request 30 started with 8,225 tokens free, 33 above the reset threshold. A dense numeric probe left 121 tokens. The next context used the fallback pointer to retrieve part of the previous checkpoint. [Boundary measurements](https://github.com/othercriteria/harness-lab/issues/499#issuecomment-7896667594)
- **One oversized argument.** Request 33 spent 79.5 s generating a tool call containing thousands of consecutive integers. Python then echoed so much of the faulty source line that the 12,000-character preview omitted the exception at the end. The command itself took 0.03 s. We saw no comparable integer run in 6,899 earlier Bash requests. [Measurement and caveats](https://github.com/othercriteria/harness-lab/issues/529)
- **Useful recovery.** A scanner hit the default 10 s timeout and ran successfully in 25.2 s after Worker requested 120 s. Later a pipeline reported success with no generated text. Worker reran the binary, saw exit 139, used AddressSanitizer and fixed a buffer access. The next run printed the word “nothing” 20 times. [Timeout and shell status](https://github.com/othercriteria/harness-lab/issues/517#issuecomment-7896754799)
- **Evidence quality.** Seven calls through tool 56 rediscovered that Python could not import NumPy. Several also did other work. The ninth reset correctly recorded which compiler argument order worked, but cited a failed link for that success. [Checkpoint examples](https://github.com/othercriteria/harness-lab/issues/500#issuecomment-7896765237)

Together with the [climate panel](climate.md), the Lab has now attempted **47 of 89** Terminal-Bench 2.1 tasks. Across models and harnesses, 33 have at least one reward of 1 and 28 earned 1 on the earliest retained graded attempt. Controls and blind solutions are excluded. These are selected development tasks with training exposure assumed.

## How to check the finding

1. Use the [Harbor setup](README.md) with `poe harbor-setup "$HARBOR_SMOKE_ROOT" gpt2-codegolf`. Only `/app/gpt2.c` transfers. The empty and scripted Worker controls earned 0. The blind reviewer saw only the brief and public files, inferred the layout, and sealed a solution before grading. The brief leaves prompt echo, whitespace and the domain of valid inputs open.
2. In a separate offline CPU environment with only the public files, run [gpt2_reference.py](gpt2_reference.py) from the data directory. We used PyTorch 2.7.0+cpu and Transformers 4.55.0. The script reconstructs the vocabulary, loads the supplied floats into GPT-2 and emits one JSON object per prompt. It needs no pretrained model download.
3. In a **fresh networkless, resource-limited verifier** with the submission in `/app`, run [audit_gpt2.py](audit_gpt2.py) from there with the four JSON objects as one array argument. It compiles and runs untrusted C. Keep it out of the host and the scoring container. The probe records continuation-only output and prompt echo separately and allows one final newline. The diagnostic copies above matched without that allowance.
4. To isolate the two changes on the pinned upstream solution, subtract one from the assigned slot only in the two-digit branch and separately remove the break before printing a newline token. Recompile each copy and run both sets of checks. The [receipts](../../results/harbor-gpt2-codegolf.json) record source hashes, probe order, control results and diagnostic outcomes.
