# What an interruption can cost

A response can repeat for several paragraphs and still arrive at a useful command. We examined a saved Inkling Coq turn that would have been interrupted by an earlier experimental threshold. The shipped opt-in rule let it finish. We also checked which features of the threshold protect other productive responses.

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

## Would one rule across newlines work better?

An offline prototype looked for exact periodic bytes across paragraph boundaries, covering periods up to 4,608 bytes. We froze the rule and a 308-record sample before running it. It caught all 20 existing positives with uncensored completions, and caught the Rust single-line case at the same offset. On 14 measurable earlier triggers, its timing advance rounded to zero or one second. It found no additional natural case among 36 previously missed actionless caps and would have interrupted none of the 155 selected long, productive controls.

Five recorded streams stopped at the current detector's cut before the prototype reached its next 64-character checkpoint. Artificially extending the observed repetition by 2–46 characters produced a hit in each case. A synthetic long repeating passage across single newlines illustrated a genuine improvement in coverage. A deliberately quoted multiline fixture illustrated a new false alarm. The lexical scan also capped its search at 32 candidate positions per checkpoint and reached that bound in 13 natural records.

We kept the shipped paragraph and within-line rules. The prototype offers a way to recognize a wider variety of exact repeats if one turns up in a real missed case. Paired CPU timings were collected while a separate host diagnostic was consuming RAM, so the timing difference carries limited weight. [Frozen rule, changed decisions and CPU samples](../../results/inkling-character-repetition-replay.json)
