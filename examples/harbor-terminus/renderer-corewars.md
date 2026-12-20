# When the commands change but the output repeats

Glimmer spent 196 seconds investigating a renderer and ran out of context before writing the requested C file. Its agent clock allowed 1,800 seconds. Counting identical tool calls would have missed most of the rereading.

These were the Lab’s first runs on two Terminal-Bench 2.1 tasks. Assume training exposure. We used Glimmer 1.5 with DFlash 7, high effort and a 32K context, one Worker attempt per task, with separate offline verifiers. The renderer profile offered image input. Worker never called `view_image`. [Run receipts, model identities and controls](../../results/harbor-renderer-corewars.json)

## Reconstructing a renderer

In `path-tracing-reverse`, Worker must reproduce an executable’s behavior in a small standalone C program. Glimmer established the size and hash of the output image and started mapping the binary’s named functions and constants. It kept returning to disassembly. Tools 10 and 15 issued different commands but saw the same 12,000 characters. The extra requests in the second command fell beyond the output limit.

Across 47 Bash calls, two repeated a prior command and result exactly. To look for partial repeats, we applied [the three-line comparison](repeated-actions.md#how-many-calls-repeated) separately to command text and archived, model-visible Bash output. Matching spans covered 305 of 13,564 command bytes and 172,562 of 366,876 output bytes. Each match required at least 32 bytes and an earlier call. The comparison counts repeated bytes once within each later call.

How much came from looking back more than one context? We held the [survey replay](worker-recovery.md#when-the-next-context-starts-with-another-survey) fixed at eight consecutive lines and at least 128 bytes. We checked the archived output hashes, split at the eight resets and included the final partial context. These counts include the checkpoint tool responses. The workspace digest stayed the same at every reset.

| Earlier contexts searched | Matched bytes out of 368,143 |
| --- | ---: |
| Immediately preceding context | 88,114 |
| All earlier contexts | 165,177 |
| Additional bytes found only in older contexts | 77,063 |

The existing replay would never have advised Worker to change course. A longer lookback found many more matches, especially late in the attempt. Some rereading was useful. A reset removes the very material Worker needs to interpret the next instruction. These byte counts cannot tell us how much compute was wasted or whether an earlier intervention would help. [Offline comparison follow-up](https://github.com/othercriteria/harness-lab/issues/497)

At reset five, a tool cycle left only 1,473 tokens of headroom, below the 2,560 needed to request a summary. Worker got a file digest and a pointer to 66 archived messages. The preceding summary was still there in `m0058.json`. Tools 31–34 searched history and returned 48,002 visible bytes, all four responses truncated. About 21 seconds separated resets five and six. The sixth summary recovered many earlier facts. [A narrower way to locate the previous checkpoint](https://github.com/othercriteria/harness-lab/issues/496) would be worth testing.

Worker used its eighth reset at 176 seconds. The next context filled after tool 54. Harbor recorded a budget stop and reward 0. No source transferred. Raising the wall clock alone would leave that constraint unchanged.

### What does “identical” mean?

The public brief asks for identical behavior and a source smaller than 2k when piped through gzip. The upstream tests accept zlib output under 2,100 bytes and cosine similarity of at least 0.995 on decoded image channels. They do not compare progress messages. We kept the upstream brief and grading intact.

For a separate, stricter check we compiled the sealed first submission and the upstream solution with the prescribed static GCC invocation. Each candidate ran with the original executable hidden in a fresh offline container. We compared exit status and SHA-256 digests of stdout, stderr and the PPM file against an independent run of the public executable. Both passed the upstream checks and matched the 5,362,624-byte PPM, empty stdout and exit status. Only the blind submission matched stderr, with 9,719 bytes versus the upstream solution’s 24. The sources measured 1,035 and 1,439 gzip bytes respectively, below either interpretation of 2k. This checks one invocation. [Image review follow-up](https://github.com/othercriteria/harness-lab/issues/363)

## Five opponents, five separate thresholds

In `winning-avg-corewars`, each candidate plays 100 rounds against each of five supplied programs in the pMARS simulator. The name suggests an average, but a single missed threshold fails the task. The pinned opponents govern where the brief’s descriptions are loose. For instance, the supplied Paper spreads instructions rather than copying its entire body. The verifier checks all five original hashes. We remove its baked-in copies before transfer so a deleted opponent cannot silently reappear.

Glimmer tested the bundled examples against all five opponents at tool 3. Rave met four thresholds, missing Stone by 16 wins. The first checkpoint preserved all 15 baseline scores. By checkpoint four, testing those three programs had become the first proposed next step. Tool 45 reproduced all 15 scores and tool 73 revisited baselines again. Rewording the commands or printing scores differently can hide the repeated computation from a textual comparison.

There was also productive recovery. At tool 51 a 42-variant sweep piped through a sort timed out after 10 seconds with no visible output. The harness confirmed cleanup of 18 descendants. Worker set the next tool timeout to 120 seconds and wrote results to a log. It finished in 29.4 seconds. The sweep’s best result against Stone was 73, with 26 against Snake. Both fell short.

The survey replay would first advise at reset seven. The workspace appeared unchanged, but experiments and logs persisted under `/tmp`, outside that comparison. At tool 70 a shorter version of a previously oversized hybrid assembled and ran. It beat Stone 97 times but won only six against Snake. A repeated survey can coexist with real progress.

### How sensitive were the controls to the match series?

The public invocation uses the fixed series (`-b -r 100 -f`). We also ran the same programs in 100 separate one-round matches per opponent, explicitly setting the second warrior’s position with `-F`. We used the same offsets for every pair, drawn with Python 3.13 `random.Random(49603).sample(range(101, 7900), 100)`. This changes the start schedule, including who moves first. The probe is a diagnostic and does not alter reward.

| Program and schedule | Stone | Vampire | Paper | Snake | G2-Clear |
| --- | ---: | ---: | ---: | ---: | ---: |
| Required wins | 75 | 75 | 75 | 33 | 33 |
| Sealed blind attempt, official | 100 | 99 | 94 | 65 | 97 |
| Sealed blind attempt, probe | 100 | 100 | 93 | 65 | 100 |
| Upstream solution, official | 75 | 89 | 91 | 33 | 46 |
| Upstream solution, probe | 75 | 85 | 95 | 34 | 47 |
| Glimmer, official | 59 | 94 | 92 | 40 | 73 |
| Glimmer, probe | 56 | 94 | 94 | 46 | 66 |

After 991 seconds and ten resets, Glimmer submitted a derivative of the bundled Rave scanner. It matched Rave’s original win counts against every opponent. The verifier confirmed the submitted scores and opponent integrity, with reward 0. The final handoff accurately identified the Stone failure and compared it to a discarded variant with 71 wins against Stone but just nine against Snake. Its `unverified` list also included the known failure. The shell check printed the scores successfully and exited 0 without enforcing any threshold. [Reporting known failures separately](https://github.com/othercriteria/harness-lab/issues/476) matters even when the summary is candid.

## What to try next

The immediate opportunity is to preserve the results of investigations across resets. [Test whether the next checkpoint distinguishes tried and untried approaches](https://github.com/othercriteria/harness-lab/issues/366). On Core War, the tenth summary proposed a shorter hybrid again, even though the eighth had recorded its results. On the renderer, finding a previous summary quickly could save a window of searching. Neither change guarantees a better program.

To repeat the setup, follow the [Harbor instructions](README.md#set-up-a-task-by-name) with `path-tracing-reverse` and `winning-avg-corewars`. Both preparations passed the oracle, unchanged-workspace and scripted transfer controls. Use the profiles and seeds in the receipt. Training overlap, a single sample per task and exploratory follow-up checks limit generalization. Timings separate agent and verifier phases and should not be used as throughput measurements. CPU checks also ran on this host during the campaign.
