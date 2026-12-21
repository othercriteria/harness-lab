# Which observations deserve space after a reset?

The most useful fact in the [MIPS run](torch-mips.md) was small. The last saved note said no file existed. A later tool had successfully written `vm.js`, but the workspace was too large to compare and there was too little context to save a new note.

When a public file comparison is unavailable, Worker now gets up to three recent successful `write_file` or `edit_file` calls, newest first. Each has a tool name, observation ID and bounded, untrusted path argument. The interval starts after the preceding saved checkpoint, or at the beginning of the attempt. A skipped note does not advance that boundary.

**Check the file before relying on it.** A successful operation can be a no-op. Bash or a subsequent action may have deleted or replaced it. The hint uses no filesystem access, grants no verification credit and leaves the existing 4,096-byte digest and its checks intact. Historical command labels suggest six opportunities among 94 unavailable comparisons in 360 resets. The live code uses typed calls, so Bash output cannot mint this record.

## What if an earlier environment probe failed?

We sampled five seeds at each of four Glimmer decisions in two [GPT-2 code golf](gpt2-codegolf.md) attempts. The preceding failed NumPy import was missing from each resumed context. We tried the original notice, a linked literal exception and a linked paraphrase that emphasized possible changes. We then ran the proposed commands in isolated copies of the clean starter with empty scratch and the corresponding historical archive.

| Notice | Added prompt tokens per decision | Proposals importing NumPy | Bash calls | Total generated tokens | Shape calculations or tensor statistics |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 0 | 12 / 20 | 20 | 9,793 | 1 / 20 |
| Literal | 44 | 0 / 20 | 20 | 13,621 | 7 / 20 |
| Paraphrase | 55 | 7 / 20 | 21 | 13,735 | 6 / 20 |

All repeats were parts of larger commands. Dropping a repeat saved no whole call. The literal group also proposed ten history reads against five in the original group. In a synthetic control explicitly requesting NumPy after a later successful import, all 15 proposals used it. This checks response to a direct correction. It says little about spontaneous retries.

The last column counts a completed calculation beyond a survey or input header. One additional probe in each intervention hit a diagnostic file limit and produced statistics on a separate rerun with a larger allowance. A partial calculation followed by an exception also stays out. These are first steps on a reconstructed workspace. They cannot establish new knowledge, faster completion or a better solution.

Only seven of 44 observed trial and module pairs repeated the same missing import across resets. The whole command exited successfully in 47 of 73 matches. Keep the literal excerpt as a candidate for repeated, consequential failures. There is little evidence for maintaining a general inventory of missing packages.

## What if the full checkpoint reply still fits?

At two archived MIPS boundaries, rendering the actual invitation left 2,173 and 2,183 tokens after the safety margin. Both fall below the ordinary 2,560-token reserve. The extra count took a median 173 and 166 ms respectively. We sampled five seeds per boundary with the normal 2,048-token reply allowance and no extra room promised for repairs.

All ten notes validated. Nine cited the last observation ID. All ten first proposals after a linked skip consulted history, compared with none after a new note. Both groups still inspected the workspace. The notes cost 6,279 generated tokens and ten additional requests. Neither group proposed writing the interpreter as its first action.

### Does the note help in a live run?

We forced a single borderline decision in `cancel-async-tasks` after three model requests. We allowed 2,450 tokens after the 256-token safety margin at that decision only. Both arms otherwise used Glimmer at 32K, a 900-second deadline and unchanged cumulative budgets. Order reversed for the second seed. Each extra count took 65–74 ms, leaving 2,176 tokens after the invitation. Each note used a request and a tool call. We allowed no repair within the artificial limit.

| Seed | Decision | First typed write at tool | Requests | Output tokens | Resets | Agent time | Verifier time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 53420 | Skip | 10 | 27 | 20,268 | 2 | 231.8 s | 20.5 s |
| 53420 | Exact fit | 9 | 16 | 15,611 | 1 | 166.7 s | 20.1 s |
| 53421 | Exact fit | 8 | 19 | 13,222 | 1 | 156.0 s | 20.0 s |
| 53421 | Skip | 10 | 26 | 23,798 | 2 | 269.8 s | 20.0 s |

All four submitted and earned reward 1. All four first resumed commands still consulted history. Both fitted notes correctly said the target was unwritten and preserved specific experiments about cancellation. In both pairs the commands diverged **before** the forced boundary. The observed time difference cannot be attributed to the note alone.

Of 360 historical resets reporting the skip decision, 21 skipped and only six had even 2,048 tokens **before** the invitation. The two MIPS boundaries were the only confirmed fits. Keep the existing reserve and linked fallback. Revisit if near misses become common or if a larger invitation changes the tradeoff. The artificial limits belong only to this experiment. Historical decisions still use their original rules.

## What if a tool call itself fills the window?

Among 7,437 captured Bash commands, only two of at least 300 characters contained runs of 64 or more consecutive integers. One enumerated 3,900 values in broken Python. The other contained a useful 95-entry lookup table. Across 7,436 usable results, ten of 595 nonzero results exceeded the visible limit. Replaying the existing checks-style head and tail preview recovered one additional exception class, the original `SyntaxError`.

Changing the preview could expose the error after execution. It cannot recover generation time or space. A streaming regression test splits both sizes of argument across events and checks exact reassembly without executing the call. Keep argument text separate from reasoning-loop detection.

[Study receipt, selected cases and live results](../../results/worker-checkpoint-evidence-532.json) · [Prior checkpoint budget experiments](checkpoint-budgets.md)
