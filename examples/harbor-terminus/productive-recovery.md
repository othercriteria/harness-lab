# What an interruption can cost

A response can repeat for several paragraphs and still arrive at a useful command. We examined a saved Inkling Coq turn that would have been interrupted by an earlier experimental threshold. The six-copy rule in use at the time let it finish. We also checked which features of the threshold protect other productive responses.

## Can the retry recover a productive proof step?

The archived `prove-plus-comm` request 010 generated three identical 1,061-byte blocks during its reasoning. After 26.70 s and 3,995 output tokens it wrote a scratch proof of `forall m : nat, 0 + m = m + 0`. We reconstructed the workspace from the preceding actions and executed the saved command in isolation. An independent verifier accepted both the original object and a fresh rebuild, checked the theorem type and found no extra assumptions. This is a useful intermediate step in a trial that ultimately failed.

Using the same medium-effort model and seed, we ran two fresh next-action requests with an 8,192-token cap. The first received the archived input. The second received the archived inputs plus the reasoning through one marked copy and a request for a concrete action. The second arm emulated the earlier three-copy rule at byte 7,896 using the recorded response. The recovery contained 5,774 bytes, adding 1,971 input tokens beyond the repair instruction alone. Neither arm received the original tool action.

| Input | Generated tokens | Request time | Verified next action |
| --- | ---: | ---: | --- |
| Archived uninterrupted trajectory | 3,995 | 26.70 s | Produced the checked base-case proof. |
| Fresh unchanged input | 8,192 | 54.73 s | Reached its output cap without an action. |
| Fresh retry with archived working notes | 184 | 3.02 s for retry only | Wrote a scratch induction proof. Coq rejected its unfinished first case. |

The fresh control diverged at UTF-8 byte 61. Both live arms started with a fresh backend and a one-token warmup on the preceding request. The original response had a larger per-call cap and a different cache history. Since the live control did not reproduce the historical fork, the experiment gives no measured end-to-end recovery time. The retained retry quickly produced a compiler diagnostic identifying its unfinished proof. It did not recover the archived base-case result in one action. Reading the compiler output mattered here: piping it through `head` made the shell report success despite the failed proof. [Frozen inputs, generated actions and independent proof checks](../../results/inkling-productive-recovery-live.json)

## Does the Rust within-line loop recur?

The original low-effort Rust/C++ request 017 used 11,867 tokens in 81.71 s and emitted no action. With the six-copy detector listening, the fresh request instead used 1,192 tokens in 9.92 s and proposed a compiler probe. Both had the same rendered prompt and cap. This replay produced no qualifying repetition, so no interruption or retained retry took place. The time difference cannot be attributed to the detector.

The command matched five previous executions in the saved history. It rewrote the same bytes to `/tmp/t.rs` and ran g++ again. An isolated check confirmed the unchanged source compiled as Rust and gave the expected four sample outputs. The C++ compiler rejected it, and the workspace gained no dual-language program. An action can itself repeat a dead end even when the reasoning detector stays quiet. [Model and compiler receipts](../../results/inkling-productive-recovery-live.json) · [Progress calibration follow-up](https://github.com/othercriteria/harness-lab/issues/27#issuecomment-7439871731)

## How much repetition warrants a cut?

We varied the minimum number of copies and the minimum total repeated bytes independently. Each rule looked for exact cycles of up to 32 complete paragraphs, with at least 256 bytes per cycle. The archived Harbor sample contained 505 Inkling responses. Of those, 19 reached their output limit without producing an action. Another 1,508 responses came from native coding tasks. Every native response produced visible output or a tool call, and none of the six rules fired there.

| Minimum copies | Minimum repeated bytes | Harbor actionless caps flagged | Harbor responses flagged before an eventual tool call |
| ---: | ---: | ---: | ---: |
| 3 | 0 | 16 | 3 |
| 6 | 0 | 16 | 2 |
| 3 | 4,096 | 16 | 1 |
| 6 | 4,096 | 16 | 1 |
| 3 | 8,192 | 16 | 0 |
| 6 (earlier rule) | 8,192 | 16 | 0 |

Here the 8,192-byte floor protected all three eventual tool calls. At that floor, reducing the minimum from six copies to three caught six of the same 16 stalled responses earlier. The two thresholds made identical decisions about *which* responses to interrupt across all 2,013 completions.

We separately replayed 98 newer streams, setting aside two with duplicate eligible reasoning. With within-line detection held fixed, both policies caught the same 18 streams among the remaining 96. Three copies moved eight of those triggers earlier by 3–22 seconds of recorded server time. These eight streams had already been cut under the earlier rule. They span three polyglot attempts. The timestamps measure how much earlier the client could have intervened; the retry would still consume workstation time. This makes three copies with the existing byte floor the candidate we took into the live panel below. [Thresholds, source digests and per-stream offsets](../../results/inkling-paragraph-thresholds.json)

### Run the three-copy treatment

Harbor Worker enables streaming detection and recovery by default on the [qualified stock Inkling profiles](reasoning-repetition.md#running-the-online-detector). Worker looks for at least three copies and at least 8,192 repeated bytes across paragraphs. It also checks for exact repetition within a line. On a cut, Worker records the received stream and retries with a warning and the reasoning through one copy, subject to context fit. The first cut is an opportunity to redirect the model. The existing time, token and consecutive-error limits still apply.

| Comparison on qualified stock Inkling | Worker options |
| --- | --- |
| Current default | None |
| Blocking transport, with detection off | `--no-worker-reasoning-loop` |
| Detection with a warning alone | `--no-worker-preloop-recovery` |
| Six-copy paragraph threshold with retention | `--worker-paragraph-copies 6` |

The options work on a single Worker run and on the Worker arm of a paired task. The trial records the resolved policy. Replay a saved complete response with `replay_reasoning.py RESPONSE` to locate the default trigger. Use the original commit for exact historical reproductions.

## What happened when Worker tried the previous tasks again?

We ran one new trial per task on the accelerated 32k Inkling profile. Coq used medium reasoning (seed 20732). The other five used low (seed 21841). These choices matched their earlier traces, including the initial rendered prompts. Each run had a 900 s agent ceiling and a cumulative 131,072-token completion allowance. We selected the three controls and two polyglots before dispatch. A retrospective scan of 505 archived responses from 13 tasks identified Raman fitting as the only other task with a qualifying paragraph loop. We registered it separately before its run.

| Task | Effort | Agent time | Verifier time | Cuts | Outcome |
| --- | --- | ---: | ---: | ---: | --- |
| Regex log | Low | 45.5 s | 15.92 s | 0 | Passed upstream and five independent cases. |
| Log summary | Low | 13.7 s | 15.88 s | 0 | Passed. All counts matched an independent recomputation over 164 files. |
| Coq proof | Medium | 92.9 s | 16.38 s | 0 | Passed. Both the submitted object and a fresh build verified. |
| C/Python polyglot | Low | 187.6 s | 15.62 s | 4 | Worker stopped. No source file. |
| Rust/C++ polyglot | Low | 230.4 s | 5.64 s | 2 | Operator stopped. No source file. |
| Raman fitting | Low | 327.6 s | 5.78 s | 4 | Submitted JSON. Both numerical checks failed. |

The first four trials used the historical verifier preparation. Before running Rust/C++ and Raman, we switched to the validated verifier with Docker init. Only the verifier Compose file changed in the prepared tasks. We recorded new task digests and verified the same images, artifact bindings and initial agent prompts. The table separates agent time from the resulting change in verifier shutdown time. [Verifier controls and backport procedure](timing.md#upgrade-an-existing-preparation)

On C/Python, the first recovery added **10,365 input tokens** and elicited a compiler and interpreter version check. The next two recoveries added 2,866 and 2,384 tokens. Each retry entered a different exact cycle. The fourth cut was the third consecutive one without an intervening successful step, which exhausted Worker's format-error allowance. The run ended with no source file while substantial time and token allowance remained. The six-copy rule would also have cut the first two requests at the same position. On the last two requests the three-copy rule fired earlier on the observed stream.

On Rust/C++, the retries elicited compiler probes. The model repeatedly hid the Rust entry point from rustc or exposed it to g++, reproducing the same diagnostics with renamed scratch files. An operator stopped the run after two recoveries and verified that the required source file was still absent. The earlier six-copy Rust trial was also operator-stopped. These timings describe when observation ended. They cannot establish a speedup or predict either full-budget outcome.

Raman was the clearest case where recovery returned the model to relevant work. Each of its four retries immediately requested a tool. One inspected the raw delimiters. The model still treated decimal commas as field separators and fitted four integer columns in place of two real-valued columns. It submitted in 327.6 s against 623.9 s on the earlier low-effort run. On the reference fitting windows its G-band error increased from 476,990 to 792,485 and its 2D-band error fell from 516,700 to 472,519. The reference fit scores about 357 and 359. The handoff acknowledged an unphysical fit, but its claim that the spectrum lacked peaks was unsupported.

Across ten cuts, the three-copy threshold triggered before six would have on three observed prefixes. Nine subsequent requests received the entire prefix through one copy and the warning, verified on the native model input. Seven of those requests returned a tool call, and two entered another loop. None of the three interrupted tasks earned a reward. The three untouched controls passed, with Coq taking 92.9 s against 60.6 s previously even though neither run triggered the detector. These exposed single seeds show that retention can get an agent acting again. They leave the effects on reliability and typical task time open. [Trial identities, cut-by-cut replay, submitted artifacts and independent checks](../../results/inkling-three-copy-harbor.json)

We adopted the refined policy to collect a prospective signal of stalled work and give Worker a chance to redirect. The panel used exposed tasks and several interruptions came from the same trial. To assess a future first-cut stopping policy, count trials with a first cut that subsequently pass, and measure how much agent time remained after that first cut. In this panel, the interval from writing the first interruption receipt to the end of the agent phase was about 90 s on C/Python, 170 s on Rust/C++ and 225 s on Raman. That totals about 8.1 minutes of observed post-cut work. Rust ended at the operator stop, and Raman produced its submitted, failing artifact during that interval. Future passes after a first cut will show what immediate termination would sacrifice.

## Would one rule across newlines work better?

An offline prototype looked for exact periodic bytes across paragraph boundaries, covering periods up to 4,608 bytes. We froze the rule and a 308-record sample before running it. It caught all 20 existing positives with uncensored completions, and caught the Rust single-line case at the same offset. On 14 measurable earlier triggers, its timing advance rounded to zero or one second. It found no additional natural case among 36 previously missed actionless caps and would have interrupted none of the 155 selected long, productive controls.

Five recorded streams stopped at the current detector's cut before the prototype reached its next 64-character checkpoint. Artificially extending the observed repetition by 2–46 characters produced a hit in each case. A synthetic long repeating passage across single newlines illustrated a genuine improvement in coverage. A deliberately quoted multiline fixture illustrated a new false alarm. The lexical scan also capped its search at 32 candidate positions per checkpoint and reached that bound in 13 natural records.

We kept the shipped paragraph and within-line rules. The prototype offers a way to recognize a wider variety of exact repeats if one turns up in a real missed case. Paired CPU timings were collected while a separate host diagnostic was consuming RAM, so the timing difference carries limited weight. [Frozen rule, changed decisions and CPU samples](../../results/inkling-character-repetition-replay.json)
