# When can Worker still finish?

[Two failed attempts](scientific-tasks.md) left very different budgets unused. The simulation needed time to save a file. The renderer needed space for replies and tool output. We replayed the decisions separately and changed the [Harbor Worker defaults](README.md#synchronous-shell-timeouts). We kept the deadline and all cumulative limits.

## Leave time for a quick save

In `tune-mjcf`, Worker requested a 90-second check. By dispatch, about 34 seconds remained. The controller allowed 29 seconds. The check timed out, the supervisor reaped two descendants and Worker had 5.7 seconds left. Proposing a copy took another 3.8 seconds. The controller correctly refused to start it. The final request timed out. The verifier received the unchanged starter, and a separate test of the scratch candidate missed the speed target too.

We found 215 completed outer attempts with Worker traces in the registered Harbor panels. Among 155 submitted handoffs, 149 had a timed last request. Median generation time was 4.58 seconds, the upper quartile was 7.63 seconds and 116 took at most eight seconds. This sample selects for completed submissions. It excludes final tool processing and tells us little about very short tasks.

**For synchronous shell calls, keep five seconds for cleanup and try to leave another eight seconds for handoff.** Keep a one-second command available while it still fits outside cleanup. A hard cutoff at 13 seconds would have blocked the last shell call in two clean submissions. Those calls took 19 ms and 4 ms. The second submission earned full reward.

| Observed under the old rule | Count | Replay at the same dispatch time |
| --- | ---: | --- |
| Refused before dispatch | 6 | Still refused |
| Killed at a shortened wall limit | 4 | Would stop eight seconds earlier |
| Returned before a shortened wall limit | 9 | All nine measured durations still fit |

These 19 commands occurred in 12 attempts. Nine ended with an unfinished model request and an agent timeout. One hit a Worker budget and two submitted. Five had successful file exports, including the unchanged simulation XML. Two earned full reward, one with a handoff and one without. Neither file export nor reward implies a clean handoff.

We also checked for commands that could newly hit a shorter limit. Of 4,942 shell budget records across 135 attempts, 6 were refusals, 89 hit a wall limit, 4,368 ran for less than one second and 364 longer commands reported at least 14.1 seconds left afterward. We could not match 115 longer commands to a reliable remaining-time reading. All 135 attempts had at least 600 seconds of agent time at the start. A useful long check might lose its last eight seconds, and a short save can still consume handoff time.

At the simulation dispatch the new limit would be 21 seconds. Two inert probes showed the same proposed copy at 5.7 and 13.7 seconds left. We changed only the reported remaining time between probes. An earlier kill could change the actual output. We did not execute either proposal.

## Warn before the last window fills

Seven attempts used all eight resets. One then hit its request ceiling. Four ran out of prompt space. The remaining two exhausted format repairs on successively smaller replies. Observatory verified the renderer’s context caps of 131, 82 and 33 tokens and the chess attempt’s caps of 395, 344 and 293 against actual usage. The raw exit status remains `RepeatedFormatError`. A short reply alone is insufficient evidence of context exhaustion. One other attempt completed a tool call with just 46 tokens of room.

The new warning would have reached all six context cases and skipped the request-limited one. At renderer request 137, the model had 13,912 generation tokens left but just 7,315 tokens of shared context. The warning cost 70 tokens. We sampled one next action with and without it on three saved prefixes.

| Task | Original prefix | With warning |
| --- | --- | --- |
| Renderer | Fit the sphere again | Read the sky coefficients script |
| Chess | Inspect an ASCII board | Inspect another ASCII board |
| Scheme | Read four tests | Read the same tests with an output cap |

All three warned proposals still sought information. None delivered a file. An alternate checkpoint request on the renderer took 7.7 seconds and 1,194 generated tokens. The valid summary acknowledged the missing C file and scheduled more fitting before implementation. This measured summary generation only. We did not restore a ninth window. There is little here to justify buying another round of investigation by default.

[Counts, trial identities, suffixes and probe receipts](../../results/harbor-final-turn-368.json) cover the registered panels on 2026-12-18. We used each saved request’s Inkling profile, sampling settings and seed, with nonstreaming responses and no loop interruption. The original prefix ran first and the next probe could reuse its cache. Probe times cannot establish a speedup. The probes executed no tools and received no scores. Future live trials can show whether a warning or shorter wait leads to a saved artifact, a clean handoff and a correct result.
