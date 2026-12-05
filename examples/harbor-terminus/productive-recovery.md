# What an interruption can cost

A response can repeat for several paragraphs and still arrive at a useful command. We examined a saved Inkling Coq turn that would have been interrupted by an earlier experimental threshold. The shipped opt-in rule let it finish. We also checked which features of the threshold protect other productive responses.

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

The original low-effort Rust/C++ request 017 used 11,867 tokens in 81.71 s and emitted no action. With the shipped opt-in detector listening, the fresh request instead used 1,192 tokens in 9.92 s and proposed a compiler probe. Both had the same rendered prompt and cap. This replay produced no qualifying repetition, so no interruption or retained retry took place. The time difference cannot be attributed to the detector.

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
| 6 (shipped) | 8,192 | 16 | 0 |

Here the 8,192-byte floor protected all three eventual tool calls. At that floor, reducing the minimum from six copies to three caught six of the same 16 stalled responses earlier. The two thresholds made identical decisions about *which* responses to interrupt across all 2,013 completions.

We separately replayed 98 newer streams, setting aside two with duplicate eligible reasoning. With within-line detection held fixed, both policies caught the same 18 streams among the remaining 96. Three copies moved eight of those triggers earlier by 3–22 seconds of recorded server time. These eight streams had already been cut under the shipped rule. They span three polyglot attempts. The timestamps measure how much earlier the client could have intervened; the retry would still consume workstation time. This makes three copies with the existing byte floor a candidate for a future live comparison. [Thresholds, source digests and per-stream offsets](../../results/inkling-paragraph-thresholds.json)

### Run the three-copy treatment

For a prepared Harbor task, pass all three options to the usual guarded Worker launch:

```sh
--worker-reasoning-loop --worker-paragraph-copies 3 --worker-preloop-recovery
```

The first option enables streaming detection. The second lowers the minimum paragraph count from six to three while retaining the 8,192-byte repeat floor and the existing within-line rule. The third returns the interrupted reasoning through the first copy, with a warning that the notes are unverified and a request for a concrete next step. Exact interrupted text remains in the outer trace. The recovered excerpt must fit the native context, and each recovery receipt records whether the full prefix, a suffix, or only the warning fit. Replay a complete saved response with `replay_reasoning.py --max-paragraphs 32 --min-copies 3 --inline` to inspect the same rule.

## Would one rule across newlines work better?

An offline prototype looked for exact periodic bytes across paragraph boundaries, covering periods up to 4,608 bytes. We froze the rule and a 308-record sample before running it. It caught all 20 existing positives with uncensored completions, and caught the Rust single-line case at the same offset. On 14 measurable earlier triggers, its timing advance rounded to zero or one second. It found no additional natural case among 36 previously missed actionless caps and would have interrupted none of the 155 selected long, productive controls.

Five recorded streams stopped at the current detector's cut before the prototype reached its next 64-character checkpoint. Artificially extending the observed repetition by 2–46 characters produced a hit in each case. A synthetic long repeating passage across single newlines illustrated a genuine improvement in coverage. A deliberately quoted multiline fixture illustrated a new false alarm. The lexical scan also capped its search at 32 candidate positions per checkpoint and reached that bound in 13 natural records.

We kept the shipped paragraph and within-line rules. The prototype offers a way to recognize a wider variety of exact repeats if one turns up in a real missed case. Paired CPU timings were collected while a separate host diagnostic was consuming RAM, so the timing difference carries limited weight. [Frozen rule, changed decisions and CPU samples](../../results/inkling-character-repetition-replay.json)
