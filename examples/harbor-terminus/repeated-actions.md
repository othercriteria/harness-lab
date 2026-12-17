# When a Worker repeats the same tool action

Across 615 stored attempts, 482 had adjacent shell-backed tool calls we could compare. Five of those 482 had a run of at least three identical calls with matching results. All five used three-pass Inkling with zero reasoning budget. This occurred on both Harbor and the native ladder. We would use the offline diagnostic when qualifying another recipe or investigating a suspicious trace. The sample gives little reason to introduce a reminder into routine Worker sessions. [Issue #279](https://github.com/othercriteria/harness-lab/issues/279) · [Counts by recipe and burst boundaries](../../results/repeated-tool-actions.json)

A later [chessboard attempt](chess-best-move.md#varloop-lost-eight-pieces-recovered-them-and-still-had-no-black-king) adds a case outside that sample. Varloop's final nine commands all queried the same incomplete position. The first and last results were 44 seconds apart. The Worker had already used all eight context resets.

## Which runs had the opportunity to repeat?

| Source | Attempts | With an adjacent pair | Bursts of 2 or more | Bursts of 3 or more |
| --- | ---: | ---: | ---: | ---: |
| Harbor Worker | 161 | 114 | 8 | 5 |
| Native five-task Inkling comparison | 120 | 93 | 10 | 3 |
| Native DaisyRose and base Qwen comparison | 56 | 31 | 0 | 0 |
| Delegated work | 278 | 244 | 1 | 0 |
| **Total** | **615** | **482** | **19** | **8** |

The scan covered 8,977 shell exchanges and 7,314 adjacent pairs. At the three-call threshold, 5 of 44 eligible three-pass attempts triggered, compared with 0 of 438 on other recipes. A separate check of 1,700 stored `read_file` results found zero consecutive calls with identical arguments and a usable read result on both sides. The samples come from previous experiments, some selected because they exposed repetition. Task mix, harness version and model settings varied. These frequencies describe the archive. They do not isolate the effect of the reasoning budget.

## What followed the eight longer bursts?

| Attempt | Repeated action and number of calls | Seconds from first to last returned result | What followed |
| --- | --- | ---: | --- |
| ARC merge, seed 23931 | Retry merge and inspect history, 60. Inspect example grids, 7. | 106.1 and 12.0 | Checkpoint after each. Worker resumed inspection and edited the grid program. The upstream grader passed it, but the requested merge was missing. |
| ARC merge, seed 23932 | Print rows from the example grids, 8 | 22.7 | Checkpoint, fresh inspection and an edit. The submitted repository contained the correct merge. |
| Compressor | Read the same input slice, 32. Print the input length, 32. | 53.5 and 46.3 | Checkpoint and further encoder debugging after the first burst. An accurate incomplete handoff on the final allowed model request after the second. |
| SQLite migrations, seed 19902 | Read the same CLI source, 6 | 5.8 | Checkpoint, inspection of other sources and tests, eventual submission. Canonical checks passed. Full acceptance failed. |
| SQLite migrations, seed 19905 | Read the same entry point, 53. Read the same CLI source, 5. | 65.6 and 4.7 | Checkpoint after each, followed by different inspection or test actions. The trial left edits and hit a limit. Canonical checks passed. Full acceptance failed. |

In seven of eight cases the harness issued its ordinary context-checkpoint request immediately after the last repeated call. The Worker then changed actions. The eighth ended in submission. These traces establish that a checkpoint can coincide with a change of course. They leave open whether an earlier factual reminder would help and whether the same Worker would have changed course on its own. Terminating at the third call would have discarded the successful ARC attempt. [ARC outcomes](arc-sweep.md) · [Compressor outcome](write-compressor.md) · [SQLite reviews](../../docs/studies/inkling-overnight-workload.md)

The eight bursts span 316.8 seconds from the first observation to the last. A reminder issued **after the third observation** would have had 291.3 seconds of subsequent repetition to influence across all five attempts. That is an optimistic ceiling on time recoverable inside those bursts. Generating a different action, doing the remaining work and reviewing its result also cost time. If this phenotype recurs in another recipe we want to use, the third observation offers a concrete point for a sealed comparison with ordinary continuation.

Pairs alone were less informative. One Coder-Next delegate repeated an identical `run_checks` validation 29.2 seconds later. A stock Inkling Harbor Worker repeated one G-code inspection and moved on after 4.2 seconds. Neither got to a third identical exchange. Even a command that returns identical bytes can mutate state: the 60-call ARC example invoked `git merge`. An unchanged job status can also be a legitimate reason to poll again.

## Replaying one trace

Pass a Harbor trial's `agent/worker` directory or a native `experiment/trial-*` directory to the offline reader. Add `--include-commands` to inspect the literal, untrusted command and the following command locally.

```sh
python3 -BS examples/harbor-terminus/repeated_actions.py /path/to/worker-trace
```

The reader compares consecutively numbered `bash` or shell-backed `run_checks` records within one attempt. It matches the public tool, arguments, shell command, recorded timeout or command budget, captured stdout and stderr, exit status and stop reason. Different tools, missing results and gaps in numbering break a burst. A result represents what the trace captured. Identical results do not establish identical workspace state. Repetition across an intervening edit, equivalent commands with different spelling and cycles involving several commands are outside this measure.

Duration uses the recorded tool-message timestamps. Result-file modification times identify the closest matching tool and command within one second. Ambiguous, missing or non-increasing matches leave the duration unknown. The reports carry the burst boundaries even when the clock cannot be recovered. The controls exercise unchanged polling, an append with no visible output change, tests repeated across an edit, a changed observation or budget, and separated attempts.

The archive selection used completed Harbor result records under `research/*/trials/*/agent/worker`, the two pinned ladder receipts, and delegate trials with both experiment and trial summaries. It includes graded failures, timeouts and trials that produced no tool record. One Harbor trial and four delegate trial directories lacked the required terminal records. The receipt records a digest of the attempt list and omits raw command and output text. [Inkling panel](../../results/inkling-overnight-workload.json) · [DaisyRose and Qwen panel](../../results/daisyrose-base-qualification.json)

## Repeated programs with changing arguments

The same command also returns `multiline_reuse`. It counts UTF-8 bytes covered by matching windows of three consecutive lines totaling at least 32 bytes, including their original line endings. The first occurrence must be in an earlier completed Bash exchange in this trace. Overlapping windows count once per byte. Unlike the adjacent test, a changed result or intervening edit does not break a match. The first earlier tool listed for a command accounts for its first match and may explain only part of the overlap.

`first_threshold_tool` marks the first point where at least three later commands have matches and the cumulative overlap reaches 2,048 bytes. The per-command time is the entire recorded shell duration when available. It includes any new work. It excludes model generation. Neither byte count nor duration estimates what a reminder would save.

This retrospective threshold fired in 34 of 181 completed Harbor Worker traces. Of the 34, 16 earned upstream reward. A Worker can rewrite a large program to fix a small bug, or keep a useful test and change only the input. Conversely, a one-line loop can consume an hour without registering here. Use this to locate exchanges for review. [What happened when we actually suggested reuse](worker-decision-probes.md)

## Same request, varying results

A timing command can produce a new number on every call. The adjacent exact-match test then finds no burst. The separate `varying_results` list groups identical shell-backed requests with at least three completed calls and at least two distinct recorded results anywhere in one attempt. It preserves tool indices, so a reviewer can look for intervening edits or other reasons to run the command again. The same request can also appear in an exact burst when some of its results match.

In the [eigenvalue panels](largest-eigenval.md#offline-rerun), Swift ran one timing command ten times in the original attempt. Stock Inkling ran another seven times in the rerun. In the latter case the two functions being compared performed the same operations under different variable names. This is a diagnostic for review. It does not stop execution or imply that repeated measurements are unnecessary.
