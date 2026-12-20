# What did faster decoding buy on three new tasks?

[Run receipts](../../results/harbor-winter-intake.json) · [Task setup](README.md) · [Server profiles](../../configs/servers.json)

**The fastest answer and the answer I would accept differed twice.** Swift-Inkling won the terminal race but stalled under sustained output. Glimmer passed the sampler faster than Nano but silently reinterpreted invalid inputs. Both vision models got every invoice amount right. These were 12 exploratory Worker attempts at one seed on Terminal-Bench 2.1. Eight earned full reward. We chose additional comparisons as we went.

## New recipes on one RTX 4090

We tried [Meta’s Muse Glimmer 1.5 30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/tree/916bf4e6737f6e99751310a7d4c569f21da516aa) and revisited [Mistral 5 Nano Preview](../../docs/studies/nano-qualification.md) with the [llama.cpp expert cache](https://github.com/ggml-org/llama.cpp/blob/22089e2be17c78565b3a63f3d3a2285ff008f83e/docs/moe-cache.md). These runs and the later Cascade trials used the Lab’s existing `nano-llama-server` build at 32K context. The first check was a familiar eight-flag codec at seed 38401. We ran the public tests and independently checked every bit pattern across fresh packing and unpacking processes.

| Codec B recipe | Decode tokens/s | Output tokens | Task seconds | Model load seconds |
| --- | ---: | ---: | ---: | ---: |
| Nano, original placement, [earlier intake](../../results/nano-qualification-384.json) | 42 | 388 | 29.1 | 135.5 |
| Nano, automatic expert cache | 62 | 386 | 22.2 | 64.7 |
| Glimmer 1.5 INT4 | 50 | 1,110 | 27.5 | 5.0 |
| Glimmer 1.5 INT4 with DFlash-2 | 148 | 1,312 | 15.5 | 43.7 |
| Nemotron Labs Cascade 3 Q4_K_M | 101 | 2,095 | 27.6 | 26.1 |
| Cascade 3, instruct | 100 | 1,312 | 22.9 | 26.2 |

All six passed. These are individual generations, with different tokenizers across families. Weight verification, model load and shutdown are outside task time. Of the two Glimmer runs, the one with the draft ran first. The second load could reuse warm pages. The Nano comparison also spans sessions and different weight verification modes. Avoid attributing startup differences to the recipes.

Nano’s `--moe-cache-fit` put 13,086 MiB of experts in a device cache and reported 83% hits on small batches. The host still held about 46 GiB of weights. [#423](https://github.com/othercriteria/harness-lab/issues/423) tracks the cost of misses. Glimmer’s target and draft offloaded all layers. We used high effort, temperature 1, top-p 0.95, top-k 64 and up to seven draft tokens. With the matching projector it also identified the left color correctly after swapping two halves in both user and tool messages. All four input counts agreed with backend usage. That checks image delivery and counting only.

[NVIDIA’s Nemotron Labs Cascade 3](https://huggingface.co/nvidia/Nemotron-Labs-Cascade-3-30B-A3B) arrived during the same week. We used [Jpluethe’s conversion](https://huggingface.co/Jpluethe/Nemotron-Labs-Cascade-3-30B-A3B-GGUF/tree/7ac8136a8d221b7962416d9845482b2aa035b98d) with thinking enabled and prior reasoning retained, temperature 1, top-p 0.95 and top-k disabled. Its 22.8 GiB file leaves little room for a desktop and runtime buffers. Automatic placement reported 53 of 53 layers on the GPU while keeping 5,346 MiB of model buffers on the host. Check the buffer totals before calling this a full GPU fit.

## Four solutions to the same terminal problem

The public task asks for an interactive Bash terminal with keystrokes, startup files and control characters. All four Workers passed all seven upstream tests. They also kept shell state separate across two simultaneous terminals and held a partial line until Enter in a separate container.

| Worker | Agent seconds | Verifier seconds | Lines submitted | Output tokens | Shell seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Swift-Inkling | 19.9 | 19.3 | 50 | 1,959 | 3.1 |
| Nano with cache | 106.2 | 19.4 | 171 | 6,355 | 6.6 |
| Glimmer with draft | 164.9 | 19.4 | 474 | 13,168 | 47.5 |
| Cascade 3 | 343.7 | 19.4 | 138 | 29,774 | 19.2 |

**A command could stall even after a perfect score.** In a fresh terminal we sent a command that prints 128 KiB and then creates a marker file, using the default zero wait. Swift only drained the pseudo-terminal during a positive wait. Its marker was absent after two seconds and appeared when we sent a space with a half-second wait. The other three solutions drained output in the background and created the marker unaided. This is a diagnostic of liveness under backpressure. The public interface specifies no throughput threshold.

Nano’s verifier reported five warnings about forking a multithreaded process. Glimmer added optional APIs and successfully restarted an exited shell in our independent replay. It also spent 8.7 seconds trying to download a dependency after discovering the local environment lacked it. That failed under the offline policy. A combined smoke check hit the 10 second tool limit. Smaller follow-up checks passed. Glimmer chose to finish when offered a context checkpoint. None of the four traces repeated an exact shell exchange. [#424](https://github.com/othercriteria/harness-lab/issues/424) tracks the environment guidance.

Cascade spent 18,103 tokens on request 7 before asking for another environment check. It then tried a package download, checkpointed before writing code, and went on to verify that Ctrl-C killed a foreground process. Its background reader passed our drain check but accumulates output until a caller clears it. A long-lived terminal using only the required interface could grow without bound. The verifier exercises short interactions.

## A passing check on a broken sampler

The R task asks for a modular adaptive rejection sampler, tests against known distributions and a sample file.

| Worker | Agent seconds | Verifier seconds | Requests | Upstream reward | How it ended |
| --- | ---: | ---: | ---: | ---: | --- |
| Swift-Inkling | 150.7 | 6.7 | 5 | 0 | Retry limit |
| Stock Inkling | 222.2 | 6.7 | 10 | 0 | Retry limit |
| Glimmer with draft | 281.0 | 38.4 | 18 | 1 | Submitted |
| Nano with cache | 538.9 | 9.2 | 37 | 1 | Submitted |
| Cascade 3 | 900.0 | 6.9 | 7 | 0 | Deadline |
| Cascade 3 instruct | 900.0 | 15.7 | 228 | 0 | Deadline |

### What the two submissions got right

Glimmer used 281 seconds, including 93 seconds in shell calls. It spent roughly 10,000 tokens planning before a second environment inspection, wrote the sampler in one call and resumed from a checkpoint. [#425](https://github.com/othercriteria/harness-lab/issues/425) records where the operator view silently clipped that planning response.

The first version printed individual test results, then crashed while combining rows with different column counts. We replayed that exact file against the upstream formal-testing assertion in the isolated verifier. **The assertion passed.** It searches for status and mean text and ignores the R process exit. This replay covered one assertion on an intermediate file. Only the final submission received a full reward.

Glimmer caught the crash itself. Its first repair left another inconsistent row. Although the enclosing shell exited successfully, Worker noticed the printed failure and fixed the remaining mismatch. It confirmed that all 11 of its own tests passed, generated 1,000 samples and passed the nine upstream checks.

For an independent screen we used seed 1020 and named `n = 1500`. Each sample’s empirical CDF had to stay within 0.06 of the target CDF. The three targets were an unnormalized normal with mean 2 and standard deviation 1.25, a gamma with shape 3 and rate 2, and a standard normal truncated to [−1, 2]. Glimmer’s largest discrepancy was 0.0222, rounded to four decimal places. It rejected a negative count, reversed bounds and a two-mode mixture.

**I would still ask for a repair.** Glimmer added a rule that interprets negative values at probe points as a request to use log density. For `function(x) -1 - x^2` over [−1, 1], it returned 17 samples when asked for 17. A constant negative function also returned 17. A caller who meant an ordinary density would silently sample a different distribution. Require an explicit choice of scale or reject negative densities. The implementation also accepts functions only and defaults to 100 samples. The brief allows a function or expression and uses an undefined `sample_count` in the signature. We record those choices without imposing a new default.

The reference passed all nine upstream checks too. It raised an initialization error for our gamma and returned 500 values for the equal mixture of unit normals centered at −3 and 3 on [−7, 7]. The upstream concavity assertion accepts a keyword also present in its own failure message. [#422](https://github.com/othercriteria/harness-lab/issues/422) describes both limitations. These probes can expose failures. Passing them cannot establish general distributional correctness.

Nano spent 539 seconds and 30,379 tokens. Its second response alone used 15,009 tokens and created a 19 KB sampler. It stumbled on a nearly linear log density. Tiny differences between numerical slopes broke the tangent intersection calculation for the exponential distribution. It saved the diagnosis in its first checkpoint, repaired the calculation and checked 50,000 draws. It then found that named domain bounds broke indexing, saved that diagnosis at the next checkpoint, fixed it and added a regression test. It verified both output files and checked 50,000 fresh normal draws as well.

Nano passed all nine upstream tests. Its largest independent CDF gap was 0.0270 after rounding. It rejected all three invalid cases. With `sample_count` set to 17 and `n` omitted it returned 17 values. It accepted an R expression and rejected both negative functions and an identically zero density. Of the two passing submissions I would start from Nano’s. The extra time bought useful checks here, although one run cannot establish how often that happens.

### Thinking without an edit

Stock Inkling spent 222 seconds here. Six reasoning interruptions consumed 214 seconds between them. Worker made four shell calls and never wrote a sampler. Its three consecutive final interruptions ended the attempt with `RepeatedFormatError`. There were 533 reported completion tokens and an additional conservative reserve of 40,422 tokens for interrupted requests. No exact count is available for those interruptions. With 90,117 tokens still available, a higher total token allowance alone would not address this failure.

Swift-Inkling stopped for the same reason after 151 seconds and two interruptions. Its fourth request ran out of space between those interruptions. A 117-byte paragraph appeared 313 times. Short variations broke the run into groups too small for the detector to trigger. Replaying the captured stream reproduced the miss. [#426](https://github.com/othercriteria/harness-lab/issues/426) proposes testing a detector offline against both these misses and productive repetitive work. The two Inkling attempts also give [#126](https://github.com/othercriteria/harness-lab/issues/126) a hard case with ample time left.

### When a failed submission passes six tests

Cascade 3 in thinking mode spent about 830 seconds decoding three reasoning-only replies that ended at their length limits. They consumed 81,607 tokens. The detector found no exact loop on replay. After two reminders that token exhaustion had prevented any action, Worker rechecked the R version. After the third, it wrote a 304-line file. Harbor stopped request 7 at the 900 second deadline. A total of 85,927 output tokens are known from completed replies. The final request's usage is unknown.

The file failed overall, yet **six of nine checks passed without either required entry point**. The checks for function names matched suffixes in `ars_ars` and `ars_test`. A call to the missing `ars` raised an error, which the input validation test counted as rejection. Even our supplemental probe printed rejection markers for this file. Its positive controls all failed with “could not find function”. Check the callable and a valid input first, then distinguish an intended error from a generic exception.

### The same model with thinking disabled

We added one diagnostic after seeing the length stops. We held weights, context, sampler and task deadlines fixed and passed `enable_thinking=false` in the [publisher’s template](https://huggingface.co/nvidia/Nemotron-Labs-Cascade-3-30B-A3B). The codec check worked with no visible reasoning in nine replies. Worker caught and fixed a missing import in its own regression script. We then repeated the sampler.

In instruct mode the loop moved into Bash. **Tools 9 through 104 all computed the mean and standard deviation of a pair of integers.** There were 44 distinct commands, 43 distinct outputs and only six pairs of identical adjacent commands. All 96 succeeded. About 144 seconds separated the first and last results. The shell calls themselves took 15 seconds. [#428](https://github.com/othercriteria/harness-lab/issues/428) asks how to spot such runs without penalizing genuine parameter searches.

At the checkpoint, request 105 tried another calculation. Worker rejected it. On repair, Cascade claimed it had implemented and tested the sampler, citing observation `o0105`. Only 104 tools had run. The evidence check rejected that response. Observation 105 eventually existed, **after** a fresh start without a summary. It described the environment. An audit must resolve evidence at the time of the claim. Request 109 then wrote the first implementation.

Cascade later wrapped R in `timeout 200` and then `timeout 300`. Both hit the outer 10 second command deadline. Tool 120 used `nohup` and returned “started”. Worker reported that the supervisor had ended its background process. The model waited anyway with `sleep 20` and `sleep 25`. Both exceeded the same deadline. [#429](https://github.com/othercriteria/harness-lab/issues/429) proposes showing how to ask for time in the tool call itself.

**An empty reasoning field can hide a great deal of analysis in plain sight.** In request 137 Cascade put 53,355 characters of analysis into ordinary assistant text before a rewrite. It correctly identified a bug leaving rejected draws as zeros. [#269](https://github.com/othercriteria/harness-lab/issues/269) now has a live example for measuring the two channels separately. The first two resets discarded the prior context without a saved summary. Five resets in all gave the model more room to work, but the last request still reached the deadline.

Instruct mode had 58,138 known output tokens across 227 completed replies, zero visible reasoning-field bytes and seven shell deadline stops. The partial file passed seven upstream checks. It failed all three supplemental distribution probes with an R error, accepted an identically zero density and raised a formatting error for the nonconcave case. Neither Cascade configuration produced a usable sampler.

### Replay one sampler without a model

**The upstream reference rejected a valid exponential in its own tests.** Its `test()` printed two passes and one failure, then exited 0. The failure said the density was not log-concave. On the stated positive domain the log density is a straight line. Conversely, on a symmetric two-mode mixture the reference returned 500 samples, none positive. These are separate observations from the [fixed-file replay](../../results/harbor-ars-replay-422.json). The original rewards stand.

| File at replay | Mixture on [−10, 10] | Mixture on [−7, 7] | Strictly negative density | What happened in `test()` |
| --- | --- | --- | --- | --- |
| Glimmer, intermediate | Rejected | Rejected | Returned 17 | Printed 11 passes, then exited 1 |
| Glimmer, submitted | Rejected | Rejected | Returned 17 | Printed 11 passes and finished |
| Nano | Rejected | Rejected | Rejected | Printed 7 passes and finished |
| Cascade 3 | Missing `ars` | Missing `ars` | Missing `ars` | Missing `test` |
| Cascade 3, instruct | Formatting error | Formatting error | No working control | Printed 4 failures and finished |
| Upstream reference | Numerical error | Returned 500 | Initialization error | Printed 1 failure and finished |
| Sealed blind solution | Rejected | Rejected | Rejected | Printed 10 passes and finished |

From the repository root, set `TRIAL` to the original Glimmer submission directory. The expected digest below comes from the [winter receipt](../../results/harbor-winter-intake.json). For another file use its independently recorded digest. The [recorded controller](https://github.com/othercriteria/harness-lab/blob/b0c04f1/examples/harbor-terminus/replay_ars.py) used the winter R agent image. The current command defaults to that same local Docker image ID.

```sh
python3 -BS -m examples.harbor-terminus.replay_ars "$TRIAL/artifacts/app/ars.R" \
  --sha256 e46e87b5f8872da0e124abe722ce19586d6949cf0c26c132918d9a0876780f63
```

Without a saved trial, try the synthetic partial-report fixture. After [preparing the task](README.md#set-up-a-task-by-name) locally, use the trusted agent image ID from that build. The report records the exact ID. A rebuilt image may have a different R version.

```sh
receipt=results/harbor-ars-replay-422.json
image=$(jq -er .agent "$HARBOR_SMOKE_ROOT/build/adaptive-rejection-sampler/images.json")
scratch=$(mktemp -d)
jq -j .artifacts.markers.fixture "$receipt" > "$scratch/ars.R"
python3 -BS -m examples.harbor-terminus.replay_ars "$scratch/ars.R" \
  --sha256 "$(jq -er .artifacts.markers.artifact_sha256 "$receipt")" --agent-image "$image"
```

Expect `mixture10` to return 100 values despite the misleading message, and `formal` to record one pass marker, R exit 1 and wrapper exit 0. The [controller](replay_ars.py) checks the bytes once and sends a copy through standard input to each of ten fresh offline containers. Each has 1 CPU, 2 GiB of memory and an 85-second wall limit. There are no host mounts or image pulls. Each [R probe](probe_ars.R) starts with seed 1020 unless you pass `--seed`. A submission can set its own seed internally.

Read `cases` in the JSON report. A `specific_rejection` requires a callable `ars`, a working shifted normal (1,500 draws with maximum CDF gap below 0.06) and a recognizable exception for the input. The mixtures and negative density also require a successful return of the expected shape and range on a valid density with matching bounds and count. The report preserves unfamiliar exceptions for review. It checks the two invalid arguments individually.

For `formal`, compare `r_exit`, `wrapper_exit` and the reported failure lines. A successful CLI invocation means the diagnostic ran. The markers describe what the file printed. Code running in the same R process can mislead the probe, and a finite set of examples cannot establish general sampler correctness. This audit adds no model attempts and assigns no reward.

## Moving documents after a timeout

The last task asks for a one-time sorting of mixed PDFs and JPGs and a CSV of invoice amounts and VAT. Both vision Workers earned reward 1. A separate audit matched every original name and file hash, all 10 invoice rows against the reference by filename, both sums against the rows and seven non-invoice files. Both handed off accurate totals. These results say little about processing another batch with a different layout.

| Worker | Agent seconds | Verifier seconds | Views delivered | Failed views |
| --- | ---: | ---: | ---: | ---: |
| Swift-Inkling | 67.0 | 7.0 | 8 | 1 |
| Glimmer with draft | 127.8 | 7.0 | 5 | 0 |

Swift tried a JPG directly, then made PNG thumbnails for the image tool. It moved the files and wrote the data from its inspection. Glimmer combined OCR and visual inspection with a processing script. The script ran out of time during a move loop. After checkpointing, Worker looked at which files were left and rebuilt its summary from the resulting invoice directory. All 13 delivered views agreed with the backend’s token counts. There was no text-only control.

Tool 5 had saved OCR text in scratch. Tools 17 and 22 ran OCR again as part of larger scripts. The [repeat counter](repeated-actions.md) correctly found zero exact repeats. It cannot identify equivalent work inside different commands. [#369](https://github.com/othercriteria/harness-lab/issues/369) now has a case where the original paths change during the attempt.

## What to try next

I would keep Swift-Inkling in the rotation for small, quick changes. Check sustained output before taking its terminal implementation. Glimmer is worth a [delegated comparison](https://github.com/othercriteria/harness-lab/issues/427) where speed, scope and review cost all matter. It completed all three tasks and used images well, but expanded the terminal API and guessed the scale of the sampler input. Nano earned its time on the numerical case. Its two model loads alone cost 64 and 96 seconds. Reusing a resident backend would change the economics of short assignments.

## Repeat the comparison

We selected three tasks new to this Lab. They exercise different behaviors under the same Worker interface. None is held out for future quality claims. We used one seed per configuration and added arms during exploration. A pass here is a reason to try the model again. Estimating reliability would need more trials.

Start in the [Harbor environment](README.md#set-up-a-task-by-name) with a fresh bulk root.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" headless-terminal adaptive-rejection-sampler financial-document-processor
```

For each task, all three controls behaved as expected. The reference passed, the unmodified workspace failed and a scripted Worker transferred an edit and failed. Upstream Python checks and public instructions stayed unchanged. The [offline overlays](overlays.toml) change the environments.

- Both terminal stages include Vim. The verifier uses its preinstalled pytest environment.
- Both sampler stages include R and remove the encrypted reference archive from the mounted filesystem. Only the oracle invocation gets the archive back. This protects the running Worker boundary. The base image still contains that layer.
- The document agent gets OCR and the pinned Python dependencies at build time. We remove the verifier’s original input directory before transferring all three directories so the verifier can observe moves and deletions.

Independent readers reviewed the public material and submitted solutions before seeing checks. The terminal and sampler submissions passed. A document reader working from the instructions and Dockerfile without the scans passed six checks and missed the amount check. This differs from a Worker inspecting the actual scans. The public tasks leave some behavior open, including how to drain a terminal, how far to search for valid sampler starting points and how to classify documents that mention an invoice. We kept the upstream tasks intact and recorded independent checks separately.

Use the [warm run procedure](README.md#run-one-warm-attempt-per-task) with a fresh label per attempt. On the reference host we allowed 80 GiB for the memory scope and required 100 GiB available at launch. Check model weights and any draft and projector first. For example, the arguments after the label in the `pair.py` command for the vision run were

```sh
financial-document-processor worker --profile muse-glimmer-15-int4-b13494-32k-high-dflash7-vision --seed 261219
```

The adapter gained the Glimmer projector and the Cascade selector between groups. The [receipts](../../results/harbor-winter-intake.json) identify these file changes and give each task, profile and sampler setting, plus hashes of the frozen inputs, artifacts and verification results. Each Worker had the task’s native allowance of 900 seconds for the terminal and sampler or 1,200 seconds for documents. Agent time excludes setup, warmup and verification. Only the Inkling family used online reasoning interruption. The affected runs have incomplete decode statistics. The supplemental checks used the frozen files in separate offline containers or compared exported data to reference data. They did not change the upstream rewards.
