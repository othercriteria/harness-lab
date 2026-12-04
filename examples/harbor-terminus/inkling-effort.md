# What does more thinking effort buy Inkling on terminal tasks?

Low effort used less agent time than medium on five of six tasks at seed 21841. Both settings earned full upstream reward on the same five tasks and passed the stricter supplemental checks on the same four. On the new data-merger task, low and medium produced byte-identical files that also matched the oracle. On scheduling, medium found and wrote the same meeting in four calls, while low spent eleven calls, several of them debugging its search script. [Per-trial results, independent checks and handoff reviews](../../results/harbor-inkling-effort-breadth.json)

| Terminal-Bench 2.1 task | Low agent time | Medium agent time | High agent time | Artifact outcome |
| --- | ---: | ---: | ---: | --- |
| Coq addition proof | 46.5 s | 69.9 s | 77.2 s | All three proofs compiled from source and passed the submitted-object check |
| Calendar scheduling | 61.5 s | 28.8 s | 41.4 s | All selected the right meeting, preserved the inputs and earned full reward. All used LF-only lines. High also omitted the event timestamp |
| Async cancellation | 16.4 s | 85.0 s | — | Both failed the upstream test and the independent asynchronous cleanup check |
| Git recovery | 13.8 s | 28.7 s | — | Both passed the file checks and preserved both original tips on master |
| Log summary | 12.2 s | 22.5 s | — | Both matched every required CSV row in an independent count of 164 logs |
| Multi-source data merger | 21.0 s | 36.6 s | — | Both passed upstream and independent checks of four typed rows and three conflicts |

Across six attempts, **low took 171.3 agent seconds and medium took 271.4**. About 68.6 of the 100.1 seconds saved came from failing the cancellation task faster. Both implementations cancelled tasks a second time while asynchronous cleanup was suspended. Medium spent additional time testing interrupt delivery and still missed that case. On the five upstream-passing tasks, low took 155.0 seconds versus 186.4. Across all six, dispatch through backend closure took 563.3 seconds at low and 661.5 at medium. These totals give one trial to each task. [Recorded clocks and token counts](../../results/harbor-inkling-effort-breadth.json)

The merger's two handoffs differed despite identical artifacts. Medium read back the records and identified its assumption about how to encode optional status values. Low also disclosed that assumption, but described a conflict-list-length and string-type check more strongly than the cited command warranted. The independent verifier inspected the list and the Parquet schema. [Merger audit and controls](merger.md)

## Did high effort get stuck?

Every one of the 119 completed responses proposed a parseable tool call, including all 19 high-effort responses. None hit its length ceiling. The previously calibrated detector found zero long exact repetitions in the reasoning channel. On the archived failed proof it detects three consecutive actionless responses totaling 35,010 generated tokens and 234.5 HTTP seconds. [Detector and original positive control](reasoning-repetition.md)

A separate inspection of each trial's longest reasoning response caught shorter repetition in different words. In the high-effort proof, call seven revisited the direction of a rewrite several times before testing a different tactic. The full response took 20.0 seconds and 2,618 tokens. Medium spent 16.5 seconds in a similarly mixed proof response. Both proceeded to a compiler action. Counting the entire response as waste would also count the work that produced that diagnostic.

## Conditions and interpretation

The first four runs crossed low and medium on Coq and scheduling. A second freeze added high on those two tasks and low/medium pairs on four more. The data merger was new to this Lab panel. Its admission used CPU controls before model scoring. The same accelerated 32k Inkling and draft weights, temperature 0.6, seed, Worker, 131,072 cumulative output-token allowance and upstream time limits applied across efforts. Each cell started a fresh backend and warmed the first prompt. Within task, first rendered prompts matched after normalizing the single native effort marker (0.2, 0.7 or 0.9). CPU controls for task admission and timing overlapped some trials. All fourteen originals are included. [Exact configurations and trial identities](../../results/harbor-inkling-effort-breadth.json)

Low is a candidate when choosing an economical setting for the next exploratory Harbor panel. These single-seed pairs give little information on reliability differences. High was tested on two tasks. The upstream rewards and the supplemental format checks answer different questions, particularly for calendars. A future within-session effort switch has its own cache cost. [Adaptive-effort investigation](https://github.com/othercriteria/harness-lab/issues/144)

The panel used the original verifier shutdown behavior. Subsequent CPU controls measured the separate payoff from graceful verifier shutdown. [Verifier timing](timing.md#verifier-shutdown-on-the-reference-workstation)
