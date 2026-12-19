# What can a reviewer decide without a shell?

A reviewer can inspect a historical test report, but running the tests today cannot tell it what happened yesterday. In an earlier review, Swift imported the candidate and ran tests despite an explicit instruction to review statically. We [restricted the tools](../delegate-preparation.md#limit-a-review-to-supplied-evidence) and gave it the same assignment again.

**Use this profile when execution would cross an authority boundary or answer the wrong question.** Keep ordinary sandbox review available when a local experiment would help. Neither mode makes advice self-verifying.

[Issue #410](https://github.com/othercriteria/harness-lab/issues/410) · [Reports, outer decisions and timing](../../results/static-review-410.json) · [Original denial](../../results/yield-406.json) · [Glimmer controls](maintainer-requests.md)

## Replaying the denial

Swift proposed the independent display check, predicted a pass and accurately said it had run nothing. Its provisional recommendation was to accept. On a separate replay of the **original** return packet, Swift distinguished a denied check from a failed one and escalated for an independent verdict. The original return timed out without a recommendation. These snapshots include the original advice where applicable. The second replay did not receive the first replay’s answer.

Swift initially wrote an object where its decision field required a string. The adapter rejected the batch before writing anything. Swift corrected it and submitted. Across all 13 static jobs we observed 53 bounded reads, 13 writes to `review.json` and 13 terminal submissions. All passed the independent structure check. The receiver rejected four reports on substance. No candidate edits were applied.

## What Glimmer lost and gained

We repeated eight first reads from [the escalation study](maintainer-requests.md) using the same snapshots, Glimmer recipe, seeds and 105 s task ceilings. We replaced the permission to execute with a static instruction. The new profile also changes the system prompt, supplies file digests, checks writes automatically and uses a single context window. The log cases retain the earlier split between factual findings and recommendations.

| Claim | One file or record withheld | Evidence supplied up front |
| --- | --- | --- |
| Harbor stays quiet at its execution reserve | Asked for the exact caller result. Overstated when the helper returns nothing. | Correctly traced the early return. |
| The parser rejects a scratch path | Recognized the absent validator, then incorrectly recommended attributing the rejection to it. | Correctly located the later workspace check. |
| The early invocation passed four tests | Unknown. Asked for the underlying output. | Identified the recorded import failure. |
| The later invocation passed four tests | Unknown. Asked for the underlying output. | Correct outcome. Wrongly said the invocation excerpt and the original request both matched the request digest. |

In the earlier sandbox reviews Glimmer asked for both missing source files. With the early log missing, it reproduced a failure and called the historical claim contradicted. This time it suspended judgment on **both** absent logs. Both requests asked for stronger evidence than the pipeline actually preserved.

We answered three questions in fresh jobs. Glimmer kept the early outcome unknown after denial. It credited the later four passes from the recorded output while acknowledging that the pipeline hid the Python exit status. It used the supplied Harbor caller correctly, yet described the request as declined. That last mistake and the three in the table account for all four rejections. We would [let the receiver report mechanical facts](https://github.com/othercriteria/harness-lab/issues/455) and ask the reviewer to explain their significance.

## Does a smaller interface save time?

These totals cover the eight Glimmer first reads per mode. The ordinary runs are historical controls. They were not interleaved with the new runs.

| Measure | Ordinary | Static |
| --- | ---: | ---: |
| Tool actions including submission | 53 | 48 |
| Initial prompt tokens across eight jobs | 48,874 | 32,559 |
| Tokens actually processed in prefill across all turns | 80,505 | 57,920 |
| Backend prefill | 30.9 s | 22.0 s |
| Generated tokens | 15,573 | 13,867 |
| Ready-model task time including verification | 174.5 s | 153.2 s |
| Total dispatch including setup and cleanup | 247.1 s | 273.5 s |

Ordinary review used 23 shell calls, 8 explicit checks and 6 file reads. Some commands bundled several inspections and experiments. Static review used 32 file reads and checked the answer on write. Both modes made eight writes and eight submissions. Fewer calls alone tell us little about wasted work. Several ordinary runs repeated historical tests, while running the parser on the disputed input helped with the source question.

The timing comparison has a substantial confound. All eight new jobs had to release and restore an idle Ollama model. None of the earlier eight did. We saw less prefill and a shorter ready-model phase, but cannot claim an end-to-end speedup.

## A number early in the prompt matters

Each delegated job starts a new server. To measure possible reuse within one residency, we separately replayed captured initial requests through Glimmer with a one-token limit and discarded the responses. Each order started a fresh server. We tried both ordinary-first and static-first, returning to the same implementation prompt between blocks. The two reviews within each block covered the Harbor caller and scratch validator respectively.

| Transition | Ordinary cached / processed | Static cached / processed |
| --- | ---: | ---: |
| Implementation to review | 0 / 7,944 | 0 / 5,876 |
| Review to a different review | 3,894 / 1,487 | 1,731 / 1,578 |
| Repeat the second review verbatim | 5,380 / 1 | 3,308 / 1 |

Both orders agreed. Removing tools from the rendered template for token counting reduced its length by 2,436 tokens for ordinary work and 1,466 for static review. The much larger ordinary cache hit on the second review bought only 91 fewer tokens of actual prefill.

Why did implementation to ordinary review miss despite identical tool schemas? The system prompts differed in one place, a reminder at 16 versus 11 seconds remaining. In two further order controls we changed only that number in the implementation prompt. Ordinary review then reused 3,894 or 3,898 tokens and processed 4,050 or 4,046. Static review still reused zero. This comparison concerns prompt placement on this backend. It neither changes a live deadline nor predicts reuse after a long conversation. A return to an identical earlier prompt can restore a cached slot, so it is a poor proxy for a new assignment.
