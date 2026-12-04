# When Inkling repeats its reasoning

On the second Coq seed of the Worker default comparison, Inkling spent 234.5 seconds on three consecutive responses that reached their length limit without an action. One substantial passage repeated 43 times. Two fresh runs on the same seed both proved the theorem, including a repeat under the original medium-effort configuration. A seed and rendered prompt alone did not reproduce the bad trajectory. [Original adjudicated comparison](../worker-default-comparison/README.md)

| Complete proof on seed 20732 | Agent time | Generated tokens | Completed requests | Upstream reward | Independent proof check |
| --- | ---: | ---: | ---: | ---: | --- |
| Original medium (0.7) | 343.6 s | 49,504 | 16 | 0 | Failed |
| Fresh low (0.2) | 15.0 s | 1,756 | 5 | 1 | Passed |
| Fresh medium (0.7) | 57.6 s | 6,792 | 13 | 1 | Passed |

The fresh submissions contained identical source bytes. The independent evaluator checked the submitted object and rebuilt the source. The treatment changed the server's native chat-template `reasoning_effort` from `medium` to `low`. Prompt receipts confirm 0.7 and 0.2. All three attempts used temperature 0.6, the accelerated 32k Inkling profile, the same task images and the upstream time ceiling. These timings exclude model startup and verification.

## Inspect a saved response

The offline reader accepts native Worker chat response receipts. It prints the earliest byte position where a substantial block recurred and whether the complete response eventually emitted a tool call. From the repository root, set `trial` to the Harbor trial directory before invoking the reader.

```sh
python3 -S examples/harbor-terminus/replay_reasoning.py "$trial"/agent/worker/request-*.response.bin
```

The reader compares complete blank-line-delimited paragraphs in the reasoning channel. It looks for a block of 1–12 paragraphs totaling at least 256 UTF-8 bytes, repeated at least six consecutive times and accounting for at least 8,192 bytes. All five triggers in 648 development responses were length-capped. A separate set of 58 archived responses had zero triggers. We selected the thresholds after inspecting failures. A more sensitive three-copy rule would also have interrupted two responses that eventually requested useful actions. Repetition in generated source and visible tool arguments is outside this rule.

## What the backend did

Two warm pairs on the same 720-token control yielded identical messages, tool arguments and usage over blocking and streamed transport. Average HTTP service time rose from 5.88 to 6.04 seconds with streaming (2.6%). These timings cover a single request shape and four measurements.

Priming the immediately preceding prompt reproduced a loop on saved request 15. The slot was busy when the streaming client disconnected after 29.12 seconds and was first observed idle 22 ms after close. A separate forced disconnect was first observed idle after 93 ms; the subsequent ordinary request returned a complete tool proposal. The probes executed zero tool calls. Final token counts for both interrupted requests are unknown. A production retry would need to preserve the time and request costs, debit the consumed tokens with an explicit accounting rule and execute only a complete follow-up tool call.
