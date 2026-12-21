# What survives a Worker reset?

A Worker can spend tokens **writing** a note, **reading** that note alongside evidence in its next request, and **recovering** anything omitted. Those costs can move in opposite directions. We measured them separately for [#500](https://github.com/othercriteria/harness-lab/issues/500) and studied the cost of moving the reset for [#499](https://github.com/othercriteria/harness-lab/issues/499).

## Where memory was lost

We found 309 applied resets in 96 completed Harbor Worker trials with a 32,768-token context and an 8,192-token trigger. Three trial names recurred in different campaigns. We counted distinct trial directories. This development archive mixes models, harness versions and tasks. It excludes attempts with no applied reset.

* Worker saved 247 notes on the first response. One repair recovered 19 of 41 more. Four failures had no repair. First requests consumed 290,715 generated tokens and repairs consumed 56,768.
* Another 17 resets had fewer than 2,560 tokens left after the safety margin. Worker skipped the checkpoint request entirely. We matched all 17 final observations to the original message in the read-only archive. None appeared as tool messages in a saved outgoing request. In the next three actions, only one case named the file directly. A command can also consult history indirectly.
* Of 266 saved notes, 116 exceeded the suggested 250 words. Only five reached 3,800 of the allowed 4,096 UTF-8 bytes. The median Glimmer summary was 1,248 bytes. Its median evidence section was 3,108 bytes and its median **whole notice** was 6,342 bytes. Those medians cover 55 notes and include current facts, counters and retrieval directions in the whole notice.

To examine one trusted local trace without running a model or replaying commands, use

```sh
python3 -BS examples/harbor-terminus/replay_checkpoints.py "$trial/agent/worker"
```

The [diagnostic](replay_checkpoints.py) matches tool call IDs and exact message text against saved request bodies. A pressure measurement alone does not count. Request inclusion cannot establish attention or even successful generation. The first three actions flag literal history mentions and exact repeats of displayed command text. A repeated label such as `edit_file "run.py"` can cover different edits. Byte counts cover each whole result, including other work in a compound command. Missing measurements remain unknown.

## Shorter notes or smaller evidence?

We sampled seven archived Glimmer decisions with six seeds each. We changed only the suggested maximum from 250 to 120 words. Each of the 84 valid first replies then supplied **both** versions of the next request. One included normal excerpts. The other made the manifest optional and gave each selected observation a direct history filename, a command prefix, exit status and truncation flag. Both kept the same model-authored claims, IDs and historical budget counters.

| Suggested words | Note generation | Resumed with excerpts | Resumed with index | Manifest mentions, excerpts / index |
| ---: | ---: | ---: | ---: | ---: |
| 250 | 20,899 | 244,122 | 220,539 | 11 / 7 |
| 120 | 16,816 | 236,886 | 215,669 | 15 / 8 |

Token columns sum 42 probes per row. Manifest counts include every proposed Bash call in the first resumed response. No proposal named a cited file directly. The index saved 44,800 prompt tokens over 84 pairs. The one note without observations cost one extra prompt token. The shorter instruction saved about 97 generated tokens per note. The probes used nonstreaming generation with up to 2,048 tokens for a note and 3,072 for a continuation. We executed no proposed calls. The fixed counters and shared prefix cache make these unsuitable for timing claims.

**Checking content changed the interpretation.** On Core War, six of six ordinary summaries and five of six shorter ones kept both baseline score vectors. On GPT-2 code golf only one ordinary summary and no shorter one mentioned NumPy after a failed import. On the later build decision all 12 summaries kept the bad output. Both lengths sometimes attributed a successful link to `o0069`. That command failed to link, then ran `wc` successfully. The command exited zero. All seven resumed excerpts citing it showed the linker error. The index lost that contradiction every time. A later compile and run in `o0073` supports the substantive claim. These are spot checks on repeated decisions, not 84 independent tasks.

## What if the next result crosses the reserve?

An 8,192-token trigger left too little room for a note in 17 historical windows. Nine followed a generation of at least 6,000 tokens with a tool message under 10,000 bytes. Seven followed a shorter generation and a larger message. One had both. These cutoffs describe the sample. Bytes and generated tokens measure different things.

Changing the trigger would affect many other turns. At 10,240 tokens, 219 of 309 windows had an earlier opportunity, including seven of the 17 skips. At 12,288 the counts were 279 and 12. At 6,144 the trigger would have deferred 218 resets, including 204 that saved notes. These are opportunities on recorded prefixes. The next action could change after any intervention.

We replayed all six Glimmer skips at four seeds each. Each treatment below used the same checkpoint instructions. Eligibility differed.

| Intervention | Valid first notes | Limitation |
| --- | ---: | --- |
| Offer one turn earlier | 24 / 24 | Misses the displaced action and result |
| Keep the whole last result, measure the request and fit the reply to available space | 15 / 16 | Only four cases started with at least 1,280 tokens free. One renderer reply hit the reduced 1,199-token cap |
| Show the first 1,024 and last 512 characters of a large output, with an omission marker | 20 / 20 | Only five outputs exceeded 4,096 characters. The middle can hold the decisive information |

In the MIPS write case all four earlier notes correctly said no file existed. All four fitted replies after the write reported that `vm.js` existed and remained untested. In the code-golf layer scan, earlier and preview notes alike retained a 9,229-block period and the offsets 3,077 and 3,079. Both sets still proposed investigation. Merely producing a valid note did not settle the layout. As a short successful control, we offered a checkpoint at the last PyTorch recovery decision. All four proposals used the available finalization exit.

### A direct path for the missing result

We also replayed each fallback with the [prior note link](checkpoint-replay.md) alone or with a second link to the final observation. All 24 proposals in each arm named the prior note. **21 of 24** with the extra link also named the last result, against **zero of 24** without it. First-response generation totaled 3,821 versus 3,673 tokens. These are proposed commands. Reading a large historical message would consume more context and may be unhelpful.

Worker now supplies this second pointer on a low-space skip when it can bind the result to a visible observation. It identifies the last tool message, including when several tools ran together. The archive stays read-only and retains the original truncation. The notice does not grant evidence credit or restore allowances. The offline verifier checks the observation and the current archive independently of the prior note. Earlier receipts without this pointer remain readable.

## When reasoning uses up the reply

Of 21 historical first replies stopped for length, 18 contained only reasoning. DaisyRose accounted for 12 length stops, 11 reasoning-only. Across its 14 resets, 11 repairs spent another 22,098 tokens and saved just one additional note. Glimmer had no length stops in its 55 first replies.

We replayed the first checkpoint in each of four DaisyRose runs at two new seeds. The sample includes the circuit and ELF tasks and two eigenvalue runs, one with an originally successful note. The total reply limit stayed at 2,048 tokens.

| Requested setting | Valid notes | Generated tokens | Length stops |
| --- | ---: | ---: | ---: |
| Registered medium effort | 3 / 8 | 13,821 | 5 |
| Low effort | 3 / 8 | 13,969 | 5 |
| Medium with native 256-token reasoning cap | 7 / 8 | 8,768 | 1 |

The backend logged forced reasoning closure. The remaining failure was a long, unfinished circuit note. We now request the native cap for checkpoint responses and repairs on Harbor Worker's `daisyrose-27b-q4kxl-32k-medium-b13171-mtp2` only. This includes a handoff made at a checkpoint invitation. Ordinary work, the separate vision profile, overall reply caps and the other harnesses keep their settings. Note validation checks format and references. These probes did not test downstream task correctness.

## Do the savings survive a live attempt?

We ran `cancel-async-tasks` and `adaptive-rejection-sampler` under the original Terminal-Bench 2.1 clocks in isolated Harbor trials. Glimmer used high effort, 32K context and 12 available resets. Each configuration ran once per task and seed (53300 and 53301). We balanced the order across the four blocks. The live panel used the original fallback behavior, 250-word suggestion and 2,048-token reply limit. It tested **one change at a time**. The [receipt](../../results/worker-checkpoint-budgets-500.json) records the freezes, image IDs, profiles, task checksums, observations used for timing and per-attempt results.

All 16 attempts submitted and earned upstream reward 1. That is independent grading of the artifacts under the benchmark checks. We did not audit every handoff claim. The times below are totals for four attempts per row, with the verifier clock separate. The last column is a median across resets.

| Trigger and evidence | Agent | Verifier | Resets | Finished at invitation | Note tokens including repairs | To first test or edit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8,192, excerpts | 921 s | 70 s | 4 | 2 | 1,561 | 5.8 s |
| 8,192, index | 1,159 s | 61 s | 6 | 1 | 4,361 | 20.0 s |
| 10,240, excerpts | 1,153 s | 60 s | 9 | 0 | 4,632 | 8.7 s |
| 6,144, excerpts | 1,178 s | 59 s | 5 | 0 | 2,127 | 15.7 s |

For each reset we manually identified the first candidate edit, execution or substantive diagnostic. We timed from the last tool receipt at the boundary to that observation, excluding file surveys from the endpoint. This includes reorientation and tool time. It measures a return to action, with no claim the action improved the answer. Repeated checks can be warranted after edits. The trace records used for these decisions are available locally, and the selected IDs and reasons are in the receipt.

* The index arm finished sooner in three of four blocks. In one it never saw an index. On the first sampler seed it took 550 s against 230 s. That one difference alone exceeds the gap in totals. The longer run repeatedly surveyed the source and repaired a checkpoint that spent most of its reply on reasoning. It never opened history. Matching seeds do not force identical trajectories up to a reset.
* Only two commands in the panel named history. Each requested the manifest alongside other work. Their complete outputs measured 2,276 bytes on the control and 5,873 bytes on the late arm. The traces cannot isolate bytes delivered by the history read within a compound command.
* The late sampler had 9,514 tokens available before an 8,834-token write. Its tool output was just 104 bytes. With 560 tokens left the controller skipped a note. The attempt recovered. The earlier trigger would have displaced that write. None of these 16 runs exhausted its reset allowance.

### A longer attempt with frequent retrieval

We added one paired seed (53302) on `gpt2-codegolf`. Both configurations had the new fallback link available. Neither skipped a summary. Both submitted incomplete work, described the gaps, and earned reward 0. The excerpts run stopped with a prototype and no final file. The index run left an oversized draft that failed to compile.

| Evidence | Agent | Resets | Median first prompt after reset | All prompt tokens | Commands naming history | Whole output of those commands |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Excerpts | 899 s | 9 | 6,223 | 1,485,959 | 6 | 16,125 bytes |
| Index | 831 s | 12 | 5,236 | 1,782,011 | 21 | 161,657 bytes |

The smaller first prompt coexisted with more total prompt processing. Between the third and fourth index resets, Worker spent the entire interval surveying files and history. There was no test, edit or new calculation to time. One pair cannot tell us how often the index causes extra retrieval.

Both runs repeatedly rediscovered that a NumPy import failed. We counted seven such commands with excerpts and eight with the index. An additional index result (`o0106`) reprinted the diagnostic from history. Only one summary in each run named NumPy. Several commands also did useful work, so counting each failure as a wasted turn would overstate the opportunity.

## Decisions

Keep the 8,192 trigger, 2,560 reserve, 250-word suggestion and excerpts. These data give little reason to trade away the visible counterevidence in the excerpts. They also give little basis for ranking policies by time across tasks. We will [check whether a full reply fits at borderline skips](https://github.com/othercriteria/harness-lab/issues/531) and [test ways to keep evidence of failed probes in scope](https://github.com/othercriteria/harness-lab/issues/532). A failed import describes one invocation in one environment. A later retry can be warranted.
