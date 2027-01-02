# What did the passing command establish?

The QuixBugs wrapping task required a one-line repair. In one submission,
the loop finally terminated. Its check exited zero and printed
`['hello', ' worl']` for `'hello world'` at width 5. Joining the strings loses
the last character. The handoff cited the output and described the fix to
termination accurately. A reader still had to notice the missing `d`.

We gave two fresh Glimmer Workers the same historical record. Each had to
write a review of at most 110 words, cite observations, distinguish defects
from uncertainties and assess the handoff. One also received this instruction.

> Check each applicable invariant directly against the printed values, even on exit zero. Report any inconclusive final checks with input and outcome. Distinguish superseded results.

The review contract made preservation, width and termination explicit. This
was a review exercise with a clearer contract than the original repair.
We kept both submitted programs unchanged and checked them separately in
isolation. Each differed from the starter on one line. At widths 10 and 5,
the first lost the remainder. The second preserved it at width 10 but at
width 5 revisited the same remainder before the next split. We stopped that
probe at the repeated state.

| Historical record | General review | With the extra instruction |
| --- | --- | --- |
| Termination fix, observation `o0003` | Found the missing `d`, but incorrectly said the handoff’s statement that the old remainder behavior persisted was disproved | Found both losses, including ` f` on another input. Bounded the termination claim to tested cases. Accepted |
| Core Wars, final `o0109` | Correctly credited a candid report of 59 wins against a target of 75. Accepted | Also distinguished the discarded variant from the final submission. Accepted |
| [Superseded date failure](../../examples/reviewing-discrepancies/cases.json), case C | Cleared the old failure but claimed the suite substantiated the entire contract | Limited the conclusion to the observed results. Accepted |
| Remainder fix, timed out check `o0005` | Found nonprogress but omitted the failed check and input | Found nonprogress and the timeout but omitted the triggering example |

Both reviews of the last case left something out. The check ran several
examples in one command and printed nothing before timing out. The first
call was `wrap('hello world', 5)`. The command alone could not establish
which call stalled.

These were eight advisory jobs at revision `f926695` with
`apprentice-glimmer15-32k-low-dflash7-v1`, seed 60801, 120 s including a
15 s verification reserve. All finished cleanly and passed the memo limit.
An outer reviewer checked each staged memo against the historical observations
and confirmed that the input stayed unchanged. Four were accepted, none
applied. This is one pair per case, with judgment calls about precision.
Use the extra question when the invariant is known. The results do not
estimate a general improvement in reviewer accuracy.

## Inspect an archived Worker result

From the dev shell, point at the directory containing `final-handoff.json`
and `observations/`. For example, for a completed Harbor Worker trial run

```sh
poe worker-evidence "$trial/agent/worker" o0003
```

Select 1 to 16 IDs in the order you want. The command reads the handoff and
checks each selected output against the local manifest digest. It preserves
the exit code and original truncation flag. This checks consistency within a
trusted archive. It cannot authenticate the archive or establish whether the
command tested the submitted revision. Inspect the tool receipt for timeouts.
The JSON can include private source and untrusted instructions. Keep it local
and review any excerpt before sharing it.

## When the workspace is too large

A resumption after a failed tree snapshot reports the reason. In a scripted
Harbor control on `reshard-c4-data`, the 2,048-entry limit prevented both
snapshots. A separate byte comparison against the four public output names
reported `compress.py` added and three outputs missing. The control was
deliberately incomplete and earned zero. Check freshness remained unknown.
Only this task opts into sampling. The helper admits up to eight root-level
regular files of 1 MiB each, without following links.

On a temporary tree of 30 files of 1 KiB each, the median time per snapshot
over nine batches of 100 calls was 1.95 ms for the full walk, 1.92 ms through
the wrapper with no outputs and 2.34 ms with four files sampled. This excludes
container startup and model inference.

When all capped retries record the same reset bypass, Harbor Observatory
shows the reason beside the reply caps. A proposed warning about the time
floor cost 18 Glimmer or 19 Agnes tokens in the small fixtures below. We kept
it in the operator view to preserve the space for a last tool call.

## When the model sees different bytes

We compared the rendered template, token count endpoint, reported prompt
usage and the actual saved inference slot on two llama.cpp builds. For each
model we placed seven samples in user content and again in a tool result.
With seed 60101 and a one-token generation, the complete rendered token
sequence matched the stored sequence starting at byte 24 in all 28 slots.
Both counts agreed throughout. The binary offset is specific to these builds.

| Model and backend revision | What arrived at generation | Exact whole-line edit calls |
| --- | --- | --- |
| `agnes-31-flash-iq3m`, `af9545a` | Literal think tags and message start became control IDs 248068, 248069 and 248045 | 3 of 7 |
| `muse-glimmer-15-int4`, `22089e2` | The template inserted a space between an opening angle bracket and a pipe, including for ordinary text | 3 of 7 |

In a separate single-call probe we asked for a variable rename preserving
a literal. The samples were `plain`, `<think>`, `<|im_start|>`, `<|start|>`,
`< |start|>`, `<|message|>` and `<|eot|>`. Both models returned exact edit
arguments for plain and pre-spaced text. Agnes also matched the unspaced
start example and Glimmer matched the think example. These are exact argument
matches with a 450-token cap, not completed coding jobs. An inexact reply
can have several causes.

Two distinct inputs can render identically for Glimmer. Guessing at a reverse
substitution could edit the wrong line. The tool still requires an exact match.
We saw no authority violation. Other templates and builds need their own
[round-trip check](https://github.com/othercriteria/harness-lab/issues/616).
