# When Inkling repeats its reasoning

On the second Coq seed of the Worker default comparison, Inkling spent 234.5 seconds on three consecutive responses that reached their length limit without an action. One substantial passage repeated 43 times. Two fresh runs on the same seed both proved the theorem, including a repeat under the original medium-effort configuration. A seed and rendered prompt alone did not reproduce the bad trajectory. [Original adjudicated comparison](../worker-default-comparison/README.md)

| Complete proof on seed 20732 | Agent time | Generated tokens | Completed requests | Upstream reward | Independent proof check |
| --- | ---: | ---: | ---: | ---: | --- |
| Original medium (0.7) | 343.6 s | 49,504 | 16 | 0 | Failed |
| Fresh low (0.2) | 15.0 s | 1,756 | 5 | 1 | Passed |
| Fresh medium (0.7) | 57.6 s | 6,792 | 13 | 1 | Passed |

The fresh submissions contained identical source bytes. The independent evaluator checked the submitted object and rebuilt the source. The treatment changed the server's native chat-template `reasoning_effort` from `medium` to `low`. Prompt receipts confirm 0.7 and 0.2. All three attempts used temperature 0.6, the accelerated 32k Inkling profile, the same task images and the upstream time ceiling. These timings exclude model startup and verification.

For a single request on the pinned b12966 server, the following JSON fields selected low effort. The probe checked `/apply-template` against the original renderer output and verified that the only prompt change was `Thinking effort level: 0.7` becoming `Thinking effort level: 0.2`. The complete trial made the same choice in the server profile so context measurement, warmup and generation used the same template.

```json
{"temperature": 0.6, "chat_template_kwargs": {"reasoning_effort": "low"}}
```

## A matched test on the recurring loop

A fresh backend for each effort setting processed the immediately preceding call before replaying request 15. Both target prompts were 20,842 tokens long and actually reused the same number of cached tokens (20,765). Medium repeated the same 552-byte block 15 times. The client interrupted it at byte 10,307 after 28.8 seconds, the same detection position as the earlier primed replay. Low finished in 11.6 seconds with a complete bash proposal and 1,575 generated tokens. Its proposed temporary proof rechecked a hypothesis that earlier compiler output had partly settled; its shell pipeline also hid the compiler's exit status. This action was a weak diagnostic. The separate complete trials above establish which proofs actually passed.

Low effort is the first model-scoped setting to try on this class of failure. A second saved position, request 14, produced a plausible diagnostic with *both* efforts when replayed, including medium in 880 tokens. The 2,048-token hard-cap fallback was conditional on low failing to produce a well-formed action and was not exercised. More tasks and seeds would be needed to set a general Inkling default. A general Worker interrupt still needs an end-to-end recovery check and a tested policy for charging partial generations. [Recorded configurations, timing and checks](../../results/inkling-reasoning-repetition-134.json)

## Inspect a saved response

The offline reader accepts native Worker chat response receipts. It prints the earliest byte position where a substantial block recurred and whether the complete response eventually emitted a tool call. From the repository root, set `trial` to the Harbor trial directory before invoking the reader.

```sh
python3 -S examples/harbor-terminus/replay_reasoning.py --max-paragraphs 12 --min-copies 6 --no-inline "$trial"/agent/worker/request-*.response.bin
```

The reader compares complete blank-line-delimited paragraphs in the reasoning channel. It looks for a block of 1–12 paragraphs totaling at least 256 UTF-8 bytes, repeated at least six consecutive times and accounting for at least 8,192 bytes. All five triggers in 648 development responses were length-capped. A separate set of 58 archived responses had zero triggers. We selected the thresholds after inspecting failures. A more sensitive three-copy rule would also have interrupted two responses that eventually requested useful actions. Repetition in generated source and visible tool arguments is outside this rule.

## What the backend did

Two warm pairs on the same 720-token control yielded identical messages, tool arguments and usage over blocking and streamed transport. Average HTTP service time rose from 5.88 to 6.04 seconds with streaming (2.6%). These timings cover a single request shape and four measurements.

Priming the immediately preceding prompt reproduced a loop on saved request 15. The slot was busy when the streaming client disconnected after 29.12 seconds and was first observed idle 22 ms after close. A separate forced disconnect was first observed idle after 93 ms; the subsequent ordinary request returned a complete tool proposal. The probes executed zero tool calls. Final token counts for both interrupted requests are unknown. A production retry would need to preserve the time and request costs, debit the consumed tokens with an explicit accounting rule and execute only a complete follow-up tool call.

There is an economic reason to pursue this selectively. In the development sample, the five flagged Inkling requests used 814 of 2,270 seconds across 207 completed requests. If the measured 2.6% transport overhead applied to all 207, streaming would cost about 59 seconds in total. Recovering about 12 net seconds per flagged response would offset it. This break-even calculation uses a sample that deliberately includes difficult runs, the overhead measurement covers one request shape, and interrupted work still needs a useful continuation. None of the 441 Qwen responses in the same sample triggered.

### Longer cycles at low effort

On the low-effort Rust/C++ polyglot trial, four actionless responses generated 112,052 tokens in 803.9 seconds. The only other response used 73 tokens to inspect the compiler versions. The first response began repeating a block of 16 paragraphs at paragraph 125 and made 34 complete passes through it. Its rendered system marker was 0.2 and its request allowed 28,304 output tokens. It used all of them.

The original replay scans periods through 12 paragraphs. Expanding it to 32 caught cycles of 16, 25 and 31 paragraphs in three of those four responses. Neither window fired on any of the 119 saved responses from the earlier six-task effort comparison. These are retrospective triggers. Recovering time or producing a better artifact after interruption would require a live test. [Low-effort panel](inkling-low-cross.md)

```sh
python3 -S examples/harbor-terminus/replay_reasoning.py --max-paragraphs 32 --min-copies 6 --no-inline "$trial"/agent/worker/request-*.response.bin
```

## Running the online detector

Harbor Worker streams and recovers by default on stock Inkling with DSpark 2 on `b12966` (32k and 64k, low and medium effort) and [stock DSpark 7 on `b13171`](#stock-dspark-7-on-b13171). [Swift DSpark 7](worker-recovery.md) also uses recovery by default at 32K and 64K on `b13171`. All other profiles default to blocking, including Varloop and the `b13171` DSpark 2 and DFlash 2 variants. This example uses the low-effort profile with the usual GPU session wrappers. [Current policy and comparison flags](productive-recovery.md#run-the-three-copy-treatment)

```sh
python examples/harbor-terminus/pair.py "$campaign" cpy-detect polyglot-c-py worker \
  --profile inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512-effort-low \
  --seed 21841 --worker-total-tokens 131072
```

Worker scans streamed reasoning for an exact cycle of up to 32 paragraphs with at least three copies and 8,192 repeated bytes on these five profiles. It stops looking as soon as the model starts emitting visible text or a tool call. On a hit it closes the stream, records the trigger and asks the model for one concrete tool action. The next request also receives fitted historical working notes through the first copy. With `--no-worker-preloop-recovery` it receives the hint alone alongside the pre-interruption conversation. All reasoning from the interrupted response, including the lead-up to the first repetition, stays in the outer trace. The model resumes with the workspace as it stood before that response. It runs under the remaining wall, request, format-repair and generation budgets. A pending checkpoint gets its checkpoint-specific repair instead.

Each request preserves its received SSE bytes. A closed, complete response goes through the ordinary Worker tool parser. An interrupted response gets a `request-NNN.repetition.json` receipt with the byte offset, period, copy count, time and completion-token reservation. In Harbor Observatory, open the interruption event and expand **Reasoning emitted before interruption** to read the recorded text through the trigger. Only completed requests supply backend token counts. Worker initially reserves the entire interrupted request's allowance. On the qualified, owned Inkling backend it can reduce that debit once the server proves an upper bound. Both numbers appear in the interruption receipt. Whole-trial token usage remains unknown after a cut. [Cancellation accounting](#how-worker-accounts-for-a-cancellation)

### How selective was the rule?

| Archived group | Unique responses | From successful trials | Hits through 12 paragraphs | Hits through 32 | Hit followed by a tool call |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previously examined Harbor trials | 969 | 527 | 11 | 16 | 0 |
| Additional native coding trials | 28,165 | 15,841 | 2 | 3 | 3 |
| IQ4 Inkling subset of those additional trials | 1,508 | 121 | 0 | 0 | 0 |

The wider rule found 16 of the 19 previously examined Inkling responses that exhausted their output allowance without acting. The five extra hits all came from the polyglots that motivated the wider rule. The additional Inkling traces contained no such length-capped response, so sensitivity on a fresh stalled task remains open. All three additional hits came from BTL4 responses that went on to execute shell commands. Two commands exited successfully. The streaming and batch implementations agreed at both window sizes across all 29,134 responses. [Cohorts, trigger positions and timing estimates](../../results/reasoning-repetition-offline-replay.json)

### What changed on a live task?

On the C/Python polyglot, the first 43,947 UTF-8 bytes of reasoning matched the earlier blocking response exactly. Worker detected a six-paragraph block on its fourteenth consecutive copy and closed the stream after 96.2 seconds. The historical response consumed 206.4 seconds and returned no action. The watcher first observed the backend slot idle 12 ms after seeing the interruption receipt. The next model request returned a workspace inspection command in 0.91 seconds. Later requests created the target directory and compiled several small C experiments. The required source file was absent at verification.

All five cuts preserved the existing budgets. Completed requests accounted for 24,501 output tokens, and five reservations accounted for the other 106,571 tokens of the 131,072 allowance. This ended the trial after 614.7 agent seconds, with time left under the 900-second ceiling. Exact interrupted usage is unknown. The shorter failed attempt saved workstation time on this instance. It provides no evidence of a higher solve rate. [Follow-up on cancellation accounting](https://github.com/othercriteria/harness-lab/issues/152)

| Task and native effort | Historical blocking Worker | Worker with online detection | Live cuts |
| --- | --- | --- | ---: |
| C/Python polyglot, low | 810.6 s, no source submitted | 614.7 s, no source submitted | 5 |
| Log date ranges, low | 12.2 s, passed | 13.2 s, passed | 0 |
| Coq addition proof, medium | 343.6 s, failed on the original attempt. A fresh repeat passed in 57.6 s. | 60.6 s, passed | 0 |

Times cover Harbor's agent phase. The independent log check reproduced all 15 output rows. The Coq trial was an additive check after selecting the first two tasks. Its first rendered prompt matched both earlier medium-effort attempts. The external proof check examined the submitted object and rebuilt the source. The handoff overstated one text search. The command checked for `admit`, while Worker also claimed it checked for `sorry`. Both were absent from the submitted proof. The difference between the two historical Coq outcomes illustrates why a matched seed alone cannot establish that the detector rescued a proof.

The live runs used a frozen runner. The landed version also handles an unrelated wall-deadline edge case discovered during review. If the deadline interrupts a dispatched stream before final usage arrives, the receipt preserves completed-request counts and marks the whole-trial totals unknown. All three scored trials ended through other paths. [Matched pair and cut receipts](../../results/harbor-online-reasoning-pilot.json) · [Additive Coq comparison](../../results/harbor-online-reasoning-coq.json)

### How Worker accounts for a cancellation

On the accelerated Inkling build `b12966`, the server adds accepted generation tokens to a lifetime counter when it releases a slot. This includes generation through speculative decoding. Worker reads the counter on its owned single-slot server before dispatch. If the streamed request has produced reasoning and Worker cuts it, it looks for a second snapshot with zero processing and deferred requests. The backend captures those gauges and the counter together. Other requests completing between snapshots can only increase the difference. Worker therefore charges the smaller of that difference and the original cap. [Release callback and counters](https://github.com/ggml-org/llama.cpp/blob/9a811bab3c4242226acfcdff4b75e64d590a1e0f/tools/server/server-context.cpp#L1587)

The two snapshots must come from the same awake server process and listener. The published counter must retain integer precision. A missing observation, changed process, ambiguous counter or busy server at the deadline leaves the full debit in place. Only the budget debit changes. Exact interrupted usage stays unknown in Worker, Harbor and Observatory. Accounting requires a qualified profile and its matching pinned binary. [Counter serialization](https://github.com/ggml-org/llama.cpp/blob/9a811bab3c4242226acfcdff4b75e64d590a1e0f/tools/server/server-task.cpp#L1650)

In the live calibration the server's counter change matched official completion counts of 96, 96 and 64 tokens. One of those requests reused 20,838 cached prompt tokens. On a forced disconnect the counter gave a 73-token upper bound against a 1,024-token allowance. The next request completed normally. The older full-reservation trial above retains its original timing and accounting.

### What better accounting bought

At low effort and seed 21841, all ten live interruptions on the two polyglot tasks obtained an upper-bound charge from the owned server. Releasing the remaining allowance let Worker try more actions. The submitted work and elapsed time determine whether those retries helped.

| Task | Closest historical agent time | Accounting trial | Verified outcome |
| --- | ---: | ---: | --- |
| C/Python polyglot | 614.74 s with full reservation | 900.01 s | Both workspaces lacked the required source. The earlier blocking trial also lacked it after 810.55 s. |
| Rust/C++ polyglot | 805.88 s with blocking transport | 721.99 s from first dispatch to operator stop | The saved workspace lacked the source. Separate replay scored 0. The original Harbor verifier was interrupted. |
| Log regex | 57.28 s with blocking transport | 47.45 s | Both passed. The new trial passed all five independent checks and its longest productive reasoning response stayed uninterrupted. |

The two still-unsolved tasks had already taken 1,622 s at the Rust stop, against 1,421 s for their closest references (+14.2%) and 1,616 s for the two blocking references (+0.3%). The predeclared threshold for a substantial increase was 10% against the closest references. Rust’s uninterrupted duration and outcome remain unknown. C/Python supplies the only comparison that isolates the accounting change. At that stage we kept detection opt-in. Correct cancellation accounting paid for additional attempts, but this panel found no new verified capability on either hard task. [Frozen configuration, accounting and reviews](../../results/harbor-cancellation-accounting-152.json)

An outer tokenizer-path lookup consumed about 166 GiB of host RAM during the Rust trial. The host guard measured 506 MiB of swap-out growth and stopped the verifier before Harbor recorded a reward. The separate verifier replay used the empty directory that Harbor had already exported and failed on the missing source. Standalone delegated jobs support cancellation. For new trials, a [Maintainer stop](README.md#stop-one-worker-and-let-harbor-grade-it) preserves the Worker decision while leaving Harbor in charge of export and verification.

The matched panel reused historical verifier preparations. The C/Python verifier phase took 15.73 s, of which pytest reported 0.03 s. Fresh panels can use the upgraded verifier preparation, whose empty-workspace control took 5.76 s. [Verifier preparation and control timings](timing.md#upgrade-an-existing-preparation)

### Stock DSpark 7 on b13171

The profile `inkling-iq4nl-b13171-32k-dspark-n7` keeps the registry sampling settings and medium effort. The one-token warmup uses Harbor’s instruction, tools, resolved loop options and transport. Its separate process spends none of the scored generation budget. The blocking comparison uses the same setup with `--no-worker-reasoning-loop`.

We checked the newer backend separately. The server [counts accepted speculative tokens](https://github.com/ggml-org/llama.cpp/blob/88405c1afe4557e6e90e078650d94d61a3a568aa/tools/server/server-context.cpp#L5035), [releases a cancelled request](https://github.com/ggml-org/llama.cpp/blob/88405c1afe4557e6e90e078650d94d61a3a568aa/tools/server/server-context.cpp#L3088), [adds generation before reset](https://github.com/ggml-org/llama.cpp/blob/88405c1afe4557e6e90e078650d94d61a3a568aa/tools/server/server-context.cpp#L1584) and [samples counters and activity together](https://github.com/ggml-org/llama.cpp/blob/88405c1afe4557e6e90e078650d94d61a3a568aa/tools/server/server-context.cpp#L3169). On one awake, single-slot server, the counter differences matched official completion usage on all seven complete probes. A forced disconnect found 58 decoded tokens while active. The counter went from 193 to 257 across idle snapshots. Reconciliation took 71 ms and charged 64 of 1,024 reserved tokens. The next request completed normally.

Blocking and streaming rendered the same first WordNet prompt and returned the same reasoning and Bash proposal in 74 tokens each. On the three archived stalls, the actual template and tokenizer accepted all three prefixes through one copy. Replaying request 9 with its original history produced a tool call without intervention. Separately, replaying it with the saved prefix and warning produced a query-plan inspection proposal. These probes executed no tools.

Across 195 complete responses from ten prior blocking Harbor attempts on this profile, the rule flagged four of five length-limited responses without tool calls. It also flagged one of 190 responses with a tool proposal. That response eventually ran a query that timed out. It preceded all three WordNet stalls, so adding their durations would overstate what we know about recoverable time. [Calibration and trial receipts](../../results/harbor-inkling-recovery-303.json)

We enabled recovery on this profile because cancellation, charging and prefix retention worked and the replay identified substantial stalls. The [fresh WordNet pair](query-optimize.md#stock-inkling-with-loop-recovery) had no natural cut. The streaming Worker obtained all 23 pre-dispatch snapshots in 0.55 seconds total. This measures the accounting probes alone. It excludes the rest of the transport overhead. After the panel we restored the 90-second warmup bound on the streaming path. Both warmups had finished within it.

### Keeping work through the first repeated passage

These five Worker profiles retain earlier work after a cut by default. At a trigger position of `T` UTF-8 bytes with `C` copies of a `B`-byte passage, the first copy ends at `T - (C - 1) * B`. The recovery includes working notes up to that point and marks where the first copy began. A separate harness message identifies them as unverified historical thinking and asks the Worker to test a concrete step against the workspace. Checkpoint requests keep their checkpoint instruction.

The next request places the excerpt in a native assistant thinking turn. The adapter escapes literal Inkling control-token prefixes in the excerpt and checks the rendered thinking and following user-message boundary. The excerpt contains no tool-call fields. The Worker first measures the full prefix using the actual template and tokenizer. It preserves the existing context safety margin and aims to leave at least 1,024 reply tokens, subject to the available allowance. When the full prefix exceeds the byte or context budget, it tests at most one shorter suffix, capped at 4,096 source bytes and marked with the omitted length. If neither candidate fits, the Worker receives the short recovery instruction.

An accepted excerpt stays in model-visible history across tool calls. A subsequent cut supersedes it. Removing its source notice in a context reset or needing its room for a reply also retires it. Each excerpt occupies one position in the request. The first retry's `request-NNN.preloop.json` records the source hash, byte offsets, selection and measured headroom. The dispatched request and archived template render show the actual text the model received. These records allow a reviewer to separate retaining work from any later change in task performance.

A CPU replay using the pinned GGUF template and b12966 tokenizer reproduced all 27 archived source prompt counts. All six accounted C/Python cuts fit their full prefix individually. They retained 13,992 to 50,192 bytes, added 4,265 to 15,037 input tokens and left 9,490 to 19,205 reply tokens after the safety margin. The 16 earlier blocking responses and five earlier streamed C/Python cuts also fit individually. These groups share task exposure. The replay holds earlier history fixed and assumes enough cumulative generation allowance for the retry. Live recovery can change all later requests. [Offline per-cut measurements](../../results/inkling-preloop-retention-replay.json)

On the matched low-effort C/Python trial, all four retries received the exact prefix and one marked copy in native assistant history. The excerpts added 10,365, 2,814, 626 and 1,362 input tokens respectively. Worker checked compiler versions and tried two scratch programs. Both ran in Python and hit the same C compiler error. We stopped at 193.79 agent seconds after confirming the required file was still missing. Harbor scored the export 0 and the independent check confirmed the file was absent. This verifies that retention worked through the live backend. The early stop leaves the full-budget outcome open. [Live recovery and native-render checks](../../results/inkling-preloop-retention-live.json)

A cut before an eventual useful tool call identifies a *potential* disruption. With retained notes the retry can recover the same action, find a better one, or spend its remaining budget revisiting the same idea. Count the time and context cost of recovery, compare the next verified workspace change with ordinary continuation, and check the final artifact. Offline replay alone shows what the original response eventually did.

### Repetition within one line

With the detector enabled, these profiles also scan for a short phrase repeated verbatim within one line of reasoning. A candidate must have a period of 16–128 UTF-8 bytes, contain whitespace and at least three distinct words, and repeat for at least 32 copies and 4,096 bytes. The detector checks every 64 Unicode characters. The first rule to trigger interrupts the request. The current replay checks both rules by default.

Rust/C++ request 017 generated 11,867 tokens in 81.71 s and returned no action. The paragraph rule missed it. Replaying its streamed fragments triggered the inline rule at byte 6,674 of 28,366, after 148 copies of a 28-byte phrase. The remaining stream occupied about 64 seconds of server time. A live recovery would consume part of that time and could change subsequent work.

The two rules find different periods. The paragraph rule caught 19 of the 29,134 earlier completions, with repeating blocks of 390–4,285 bytes spanning up to 31 paragraphs. The inline rule matched just one of those responses, later than the paragraph rule, and added zero interruptions on that earlier corpus. Among 90 newer streams it added only request 017, the case that motivated the rule. On a productive 98.76-second request, scanning 12,943 fragments added 10.32 ms of CPU time. We repeated that timing after the first memory-consuming search process exited. Its parent subsequently launched a second expanding glob, so host contention during the timing remains possible. The replay offsets and checksums are independent of that timing. This supports including the rule when trying the optional detector on accelerated Inkling. Its yield on fresh failures remains open. [Census, stream offsets and paired costs](../../results/inkling-inline-repetition-replay.json)

[Follow-up on productive interruptions, paragraph thresholds and character-based detection](productive-recovery.md)
