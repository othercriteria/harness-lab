# Can pi make progress after hitting a limit?

For Bash previews and initial retention, see the [broader Glimmer panel](#broader-glimmer-panel).
For follow-up after an empty cutoff, see [one bounded reopen](#when-can-a-single-reopen-help).

A shell timeout and a reply cutoff look similar in a timeline. They leave pi in different states. After an interrupted command pi can use the next observation. After an empty length stop the CLI can exit successfully without leaving an answer. We changed the shell feedback for every run and made [one continuation](pi.md#shell-and-reply-limits) optional.

## What reopening a session buys

We copied two archived pi 0.83.0 sessions that ended without a visible answer. The CLI ran against a scripted provider. We measured the allowance on the first request with tools after reopening. The provider supplied a short summary if pi asked for one.

| Original session | Plain reopen | Reopen with 4,096 recent tokens |
| --- | ---: | ---: |
| [COBOL, medium effort](cobol-modernization.md#adding-pi-and-medium-effort-inkling) | 1 token | 8,192 tokens |
| [Video transcription](visual-tasks.md#did-fixing-ffmpeg-solve-the-video-task) | 1,050 tokens | 8,192 tokens |

Pi ordinarily tries to keep about 20,000 recent tokens. Reducing that target let pi summarize older history before asking the model to act in both replays. Real summaries can be much longer. The comparison measures available space only.

Eight scripted cases used the real controller and an offline task container. With a 1.5-second ceiling a 1,200-second request stopped after 1.53 seconds and returned the output prefix. An ordinary exit 124 remained distinguishable, the next command worked, and a shorter 0.25-second timeout took effect. Cleanup was verified. Separate cases covered an empty reply, thinking followed by a tool on resume, a second cutoff, exhausted requests, recovery disabled, an interrupted tool call and a normal handoff. The interrupted call never ran. The normal handoff used one request.

## COBOL with real inference

We used the [original Inkling profiles](cobol-modernization.md#adding-pi-and-medium-effort-inkling), seed 19550 and 900 seconds per agent. The new runs use the updated shell description and the admitted container preparation with the original images. The CLI received no recovery instruction until after the first stop.

| Effort | Earlier pi | New first cutoff | Action after reopening | Second cutoff | Agent / verifier | Reward |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| Medium | No program in 170.3 s | 7,087 tokens | Ran a small COBOL probe | 4,689 tokens | 264.3 / 6.0 s | 0 |
| Low | Passed in 156.4 s | 480 tokens | No tool call | 8,192 tokens | 272.6 / 5.9 s | 0 |

Both runs had over 720 seconds left when the controller reopened the session. Neither wrote the program. The [offline repetition detector](replay_reasoning.py) with six copies flagged both second replies and the first medium reply. It did not flag the first low reply or the archived medium cutoff. The detector never intervened in pi. A bigger reply allowance can help a model act, but it can also give it more room to repeat itself.

The previously successful low-effort run diverged **before** recovery. Its new failure matters for reliability. The difference in elapsed time cannot be charged to the cost of resuming a successful run.

## Two different one-token replies in one video

On [the same video preparation](visual-tasks.md#did-fixing-ffmpeg-solve-the-video-task), Inkling asked for a 120-second OCR command. The new tool schema advertised 60 seconds. The interruption reported 60.03 seconds elapsed and a 60-second effective limit. Pi later completed three batches of 60, 70 and 60 frames. The older adapter also saw batching after a timeout, so we cannot attribute that behavior to the new feedback.

1. On request 61 pi estimated 29,433 tokens after a new PNG read. The backend counted 28,375. The difference matters near the 28,672-token threshold left by pi's reserve. The request allowed one output token.
2. With 1,378 seconds left, the controller reopened the session. Pi summarized it and got a full 8,192-token reply allowance. It read the image again, inspected its OCR files and ran five tools in total after the restart.
3. Two Bash observations contained 43,468 and 6,012 characters. Both fit pi’s normal output limits. The first took the real prompt to 25,442 tokens against an estimate of 22,239. By request 68 the **previous usage alone** was 29,308 tokens. This second one-token cutoff needed no image accounting error.

Pi delivered 15 views and made 70 requests in 512.8 agent seconds at seed 24036. It wrote no transcript. The verifier took 5.8 seconds and returned zero. The pinned estimator reproduced all 65 reply limits with prior usage in the same invocation, excluding summaries and the first action request of each invocation. [Smaller Bash preview experiment](https://github.com/othercriteria/harness-lab/issues/355)

**Keep recovery opt-in.** In these three runs reopening produced six tool results but no deliverable. More time or another restart alone would leave the repetition and large observations unaddressed. The [panel receipts](../../results/harbor-pi-recovery-258.json) separate prior and subsequent calls, grading, cleanup and the fresh hurdle task.

## Does a smaller Bash preview help?

**Keep the [8 KiB preview](pi.md#preview-large-bash-observations) opt-in.**
Seven of 42 archived pi sessions in Observatory had a Bash result above
8,192 characters. We screened readable session logs up to 16 MiB. That
character count can miss multibyte text and short lines that trigger the
actual byte or line limit.

We replayed six observations through pi's estimator, holding the previous
model usage fixed each time. These are output allowances for the **next
request only** in a 32,768-token window with an 8,192-token reply cap.

| Observation before request | Captured bytes | pi 1.10.0 stock | With preview |
| --- | ---: | ---: | ---: |
| Video 47 | 8,512 | 8,192 | 8,192 |
| Video 66 | 43,588 | 4,880 | 8,192 |
| Video 67 | 6,022 | 1,091 | 1,091 |
| SQLite 7 | 10,634 | 8,192 | 8,192 |
| SQLite 11 | 8,000 | 8,192 | 8,192 |
| SQLite 16 | 15,126 | 8,148 | 8,192 |

On video request 66 the original pi 0.83.0 estimator also restored the
full allowance, from 6,433 tokens. The replay cannot tell us what pi would
have done with those tokens or whether request 68 would still have stalled.

In a scripted pi session a command changed state once and exited 7. The
model saw the exit code and a marked preview. A separate grep recovered
a line from the omitted middle inside the task. The controller retained
both streams for review.

We then ran Glimmer at high effort on `sqlite-with-gcov` with pi 1.10.0,
seed 53430 and a 900-second agent ceiling. Both runs used the same prepared
task and returned a final answer.

| Bash output | Calls | Visible bytes | Summary tokens | Agent | Verifier | Reward |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock | 18 | 75,325 | 6,241 | 154.1 s | 10.4 s | 1 |
| Preview | 25 | 51,701 | 0 | 108.6 s | 10.4 s | 1 |

The tool description changed from the start and the first commands already
differed. Only one preview fired, after request 13. It reduced 10,054 bytes
to 8,192. No later command named the saved file. Neither run repeated a
command verbatim. The seven extra calls and the shorter time cannot be
attributed to clipping. Stock pi spent 6,241 of 11,869 completion tokens on
[three summaries before the answer](https://github.com/othercriteria/harness-lab/issues/542).

The stock handoff overstated its gcov check. It read a missing counter as
zero coverage, then exercised the library separately. The preview run
checked the matching shell build's coverage data. To verify both artifacts
independently we ran each transferred binary with its coverage notes and
no prior counters in a fresh offline container. Both returned the expected
SQL result and produced nonzero coverage for the shell and SQLite core.
The [replay and trial receipts](../../results/pi-bash-preview-355.json)
include both estimator versions and the independent check results.

## Why did pi keep summarizing?

Pi 1.10.0 uses two different numbers for this decision. At 32,768 tokens
it checks whether the projected conversation exceeds 16,384 tokens. It then
looks for a legal place to cut that keeps about 20,000 recent tokens.
It can find nothing to summarize at the first threshold crossing. Once a
cut becomes possible, the retained messages alone can put it back over
the threshold. Each new summary also costs a model call and displaces the
cached prompt on this backend.

We replayed five recorded cuts from two Glimmer SQLite sessions through
the pinned pi implementation. It reproduced all five boundaries and the
reported usage before each cut. After each cut we estimated the prompt
with the recorded summary held fixed, changing only where raw history
began. The alternative would have needed a different summary in practice.

| Recent token target | Estimated tokens after cut | Tool results kept | Actual next input |
| --- | ---: | ---: | ---: |
| 20,000 | 21,181–21,467 | 11–20 | 25,353–26,686 |
| 8,192 | 9,045–10,095 | 4–7 | Unknown in replay |

Four cuts had a subsequent action request. All four reported zero cached
input tokens. In the three-cut run the first two summaries advanced past
only one tool result each. The second summary added the archive layout
and environment details. The third added permission checks. Much of the
build evidence stayed in the raw tail.

In a separate CPU control the real CLI received ten scripted Bash results
of 12,000 characters each. A stub reported 1,200 prompt tokens plus 3,000
per retained result and supplied a short fixed summary. The first six
requests matched. Stock pi then summarized after calls 7, 8, 9 and 10.
With the [8,192-token setting](pi.md#choose-how-much-history-survives-a-summary)
it summarized after calls 6 and 10. A smaller target can make the first
summary happen **earlier**.

## Two settings on two development tasks

We ran all four combinations on each task with Glimmer 1.5 at high effort,
pi 1.10.0 and 900 seconds per agent. Each cell started with a fresh backend
and a separate one-token warmup. We paired seeds within tasks and reversed
the order for the second task. The retention setting left each first
request byte-identical to its control. Enabling the Bash preview changed
the tool description immediately.

**SQLite with gcov, seed 54200.** Summary counts include completed calls
after a visible answer. The time columns are in seconds.

| Recent tokens | Bash | Summaries | Summary output tokens | Agent | Verifier | Reward | Answer |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 8,192 | Stock | 12 | 50,359 | 900.0 | 10.4 | 1 | Timed out |
| 20,000 | Stock | 2 | 3,457 | 125.3 | 11.4 | 1 | Yes |
| 8,192 | Preview | 1 | 2,026 | 133.7 | 10.5 | 1 | Yes |
| 20,000 | Preview | 0 | 0 | 244.5 | 10.5 | 1 | Yes |

All four transferred shells returned the expected SQL result and produced
nonzero coverage for both the CLI and SQLite core in fresh offline containers
with no prior counters. The stock run’s second summary came after its answer.
Both previews fired once, on 9,171 and 10,634 bytes respectively. Neither
run named the saved file later. No arm repeated an identical tool call.

The timeout is the most informative case. The smaller target initially
worked. The next action used 10,542 input tokens. But the summaries grew
from 1,899 to 18,528 characters. The last action used 18,913 input tokens,
already above the trigger. The 12 completed summaries used 353.6 seconds
of backend time. Prompt processing on the actions immediately after them
used another 57.6 seconds. A thirteenth summary was in flight at timeout.

The model kept checking build status and trying different ways to compile
within the shell deadline. Summary six still said to wait for an already
terminated background build. By summary twelve the raw tail contained the
installed shell and coverage checks, while the summary still listed
installation as pending. A summary describes the older prefix. Reading it
without the retained messages would give a misleading account of progress.
Both the timeout and the preview-only run spent time waiting for background
jobs before the Lab [explained the shell lifetime](pi.md#shell-and-reply-limits).
The different build strategies prevent attributing the timing gap to either
setting alone.

**Cancel async tasks, seed 54201.** The same settings produced four
answers and four upstream passes. We also checked each transferred file
in a fresh offline container. Five jobs ran with a peak of two. With two
jobs running and three queued, a single SIGINT let both started jobs
finish asynchronous cleanup. The previous signal handler was restored.
This check says nothing about repeated interrupts.

| Recent tokens | Bash | Summaries | Summary output tokens | Agent | Verifier | Reward | Answer |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 20,000 | Preview | 3 | 4,960 | 339.8 | 24.8 | 1 | Yes |
| 8,192 | Preview | 2 | 2,607 | 186.9 | 20.1 | 1 | Yes |
| 20,000 | Stock | 4 | 6,345 | 397.1 | 20.2 | 1 | Yes |
| 8,192 | Stock | 1 | 1,449 | 144.4 | 20.0 | 1 | Yes |

No Bash result triggered the preview. With stock Bash the next inputs
after the four stock cuts ranged from 19,808 to 21,763 tokens. The one
smaller cut left 11,431. Every one of those requests reported zero cached
input tokens. Across the four runs the only exact duplicate tool call
reran a test after an edit. We found no clear case of rereading a file
because a cut had removed it.

**Keep both changes opt-in.** With both enabled, the two tasks took
321 agent seconds in total, down from 522 with both off. But only one
of those two runs clipped output, and the 8,192-token target by itself
had the only timeout. The [earlier preview pair](#does-a-smaller-bash-preview-help)
also took a different path before clipping. A useful next comparison
would hold shell feedback constant, use more seeds and include tasks
with repeated large results.

The [receipts](../../results/pi-retention-542.json) separate the replay,
the eight trials and the follow-up below. They include the cut points,
cache reads, timing, task and source digests and independent checks.

## Does pi still wait for a background build?

The Lab now tells pi that files survive between calls and processes do
not. In a scripted offline check, a shell started a background sleep,
printed enough to trigger a preview and exited 7. Pi saw the exit status,
the saved file path and the supervisor’s count of two reaped descendants.
The next foreground call found the saved output and no running job.
It received no cleanup notice.

We repeated the SQLite timeout configuration with the updated extension.
Glimmer chose a foreground build with `-O0`, made 23 Bash calls, never
polled a background job and returned an answer after 122.3 seconds.
Two summaries used 3,972 output tokens. The verifier took 11.6 seconds
and returned 1. The fresh coverage check also passed.

One notice followed a tar listing piped through `head`. A positive count
does not imply the agent meant to leave a job running. The new description
also changed the first prompt, and the build strategy differed. This run
shows the feedback works in a real session. It cannot establish how much
time the feedback saves.

## Broader Glimmer panel

**Keep both switches opt-in.** All 32 runs earned upstream reward 1 and
passed a separate artifact check. Only 30 returned a clean answer. We
accepted 27 handoffs after checking the claims against the traces.
The clearest case for an override was SQLite, where stock pi built a
working shell twice but had just one output token left on each last
request.

We ran pi 1.10.0 through the [Lab bridge](pi.md#what-counts-as-a-pi-control)
with Glimmer 1.5, DFlash 2 and a 32,768-token window. Pi's CLI used
`medium` thinking and the server template used `high` effort. Stock
means upstream Bash output and a 20,000-token recent-history target.
Shorter history sets that target to 8,192. Preview limits the initial
Bash observation to 8 KiB. All runs used the same shell lifetime feedback.
Reopening and skipping post-answer summaries were off.

Each setting saw the same eight task and seed pairs. We balanced run
order, restarted the server and warmed the first prompt before each run.
The [frozen plan and results](../../results/pi-retention-broad.json)
keep failures in agent time and report verifier time separately. These
four familiar development tasks test repeatability on this workload.
They cannot estimate performance on unseen tasks.

| Setting | Clean answers | Accepted | Agent seconds | Verifier seconds | Wins vs stock | Summaries | Backend seconds on summaries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock | 6 | 6 | 1,540 | 186 | — | 16 | 206 |
| Shorter history | 8 | 8 | 2,046 | 187 | 5 | 25 | 570 |
| Preview | 8 | 6 | 1,514 | 186 | 3 | 12 | 206 |
| Both | 8 | 7 | 1,631 | 187 | 3 | 20 | 475 |

An accepted delivery beats a failure. Between accepted deliveries,
the faster one wins. We required at least six wins and a robust 10%
overall saving for a speed change. For reliability we required at least
two more deliveries, no losses by task and at most 10% extra agent time.
Shorter history delivered two additional accepted handoffs but cost
33% extra. None qualified.

### Where the time went

Agent seconds by block, rounded. A dagger marks a missing answer and an
asterisk marks a disputed verification claim.

| Task | Seed | Stock | Shorter history | Preview | Both |
| --- | ---: | ---: | ---: | ---: | ---: |
| SQLite with gcov | 54710 | 504† | 497 | 103 | 126 |
| SQLite with gcov | 54717 | 231† | 277 | 87 | 140 |
| Overfull hbox | 54711 | 176 | 324 | 266 | 163 |
| Overfull hbox | 54716 | 76 | 121 | 102 | 374 |
| Log summary | 54712 | 29 | 28 | 41 | 31 |
| Log summary | 54715 | 30 | 21 | 27 | 30 |
| Cancel async tasks | 54713 | 285 | 213 | 311\* | 539\* |
| Cancel async tasks | 54714 | 210 | 565 | 578\* | 228 |

Preview alone saved 545 seconds on SQLite and cost 519 seconds across
the other tasks. Dropping either SQLite seed reversed its overall lead.
On the four pairs where both stock and preview delivered, preview cost
126 seconds more. On TeX, the fastest run replaced 62 words, while
other solutions replaced only six. The brief allowed both approaches.

### What the verifier missed

We ran the installed SQLite binaries with fresh counters, recompiled
TeX after checking every substitution and both fixed files, and compared
the parsed CSV rows with the oracle. For async we checked five jobs with
a concurrency limit of two, cleanup of both running jobs on one SIGINT
and restoration of the original handler in a fresh offline container.

Three async handoffs described testing more combinations of signal count
and event-loop entry point than the commands exercised. For example, one
tested a single interrupt under both entry points and a double interrupt
only under `asyncio.run`, then claimed both counts under both entry
points. We rejected those claims. Two of these runs never clipped a
result. Treating any clean answer with a passing artifact as sufficient
would give preview and the combined setting eight deliveries each.
Preview alone would then clear the reliability hurdle. That distinction
matters for a maintainer deciding whether to rely on the reported tests.

### What the settings actually changed

* **Shorter history buys space.** We replayed all 73 recorded cuts.
  At the 28 cuts made with the upstream target, holding the existing
  summary fixed and shortening the tail reduced the median estimate from
  22,133 to 10,813 tokens. All 28 moved below the 16,384-token trigger.
  At the other 45 cuts the upstream target found no legal cut yet.
  A different cut would normally need a different summary.
* **Earlier summaries cost time.** In live runs the next input exceeded
  the trigger after 27 of 27 cuts with the upstream target and 2 of 44
  with the smaller one. Two further summaries came after the answer.
  Only one of 71 subsequent requests reported any cached input. Shorter
  history alone spent 364 more backend seconds summarizing than stock
  and saved only 8 seconds on the following prompt evaluations.
* **Preview changes the prompt before it clips anything.** It clipped
  28 results in 13 of 16 enabled runs. Only two later tool calls named
  saved captures. Both tried to read a large file back alongside other
  output and hit the preview again. In 29 of 32 comparisons changing one
  setting, tool calls diverged before the first relevant clip or summary.
  Even with the same seed, a different build strategy or test plan can
  dominate the timing difference.

## Can one continuation recover the SQLite answers?

**Yes, on both reconstructed endings.** Glimmer checked the build and
returned a visible answer in each case. The original attempts remain
failures to deliver an answer. Neither needed a different executable.

We first ran the task again with only
[`--pi-continue-on-length`](pi.md#shell-and-reply-limits) enabled.
Both initial requests matched the archived requests byte for byte.
The Bash commands diverged at calls two and three respectively. Both
runs finished normally, in 141 and 76 agent seconds, so **neither tested
recovery**.

We then copied each original pi session through its empty length stop.
On seed 54717 the preceding call had also hit its limit. Pi had already
declined to execute that incomplete Bash call. With a scripted provider
and the usual 20,000-token target, reopening left just 1 and 166 tokens
for the next action. The Lab's existing one-time recovery uses a
4,096-token target. It made room for a summary and an 8,192-token
action allowance in both replays.

| Seed | Original agent time | Additional agent time with Glimmer | New verifier time | Summary output tokens | First action allowance | Reward |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 54710 | 503.5 s | 65.7 s | 10.4 s | 5,580 | 8,192 | 1 |
| 54717 | 231.2 s | 49.7 s | 10.6 s | 4,100 | 8,192 | 1 |

For the live continuations we started fresh backends and offline task
containers. We restored the saved session, the regular files under
`/app/sqlite` and the exported PATH executable. We charged the original
agent time and 36 or 31 prior requests against the same 900 seconds
and 128 requests. We verified the complete session prefix after each
continuation. Only new requests enter the incremental backend counts.

Each continuation made one summary, four Bash calls and a final answer.
Both checked the installation and reran `make install`. The original
`/tmp` files and other installed products were absent from the reconstruction,
so this extra work might differ in a live session. Both CLI hashes were
unchanged and both passed the [independent coverage check](sqlite-with-gcov.md#recheck-a-sealed-trial).
The first answer conflated a roughly 49-second compile with a full build
that exceeded 60 seconds. Its build and coverage claims held up.

These are two selected failures with working artifacts. The result
supports trying recovery when an answer matters, with little evidence
about unfinished implementations or the frequency of these cutoffs.
[Trial, replay and restoration records](../../results/pi-sqlite-recovery.json)

## When can a single reopen help?

**The history target matters when pi makes a summary.** If the session
has just been compacted, changing the target can leave the next request
as cramped as the last one. And even a full reply allowance can lead
to another cutoff.

### What the archive tells us

Before the new panel we found 89 scored pi directories under 101 registered
Harbor roots. Twenty sessions ended on an empty length stop. One more
length stop had visible text and was ineligible. These counts mix deliberately
selected failures, protocol changes and repeat attempts, including two
reconstructed continuations. They are poor estimates of the frequency
of a cutoff on new work.

* Fourteen of the 20 had no recorded reopen in that trial. Both Glimmer
  cases were the working SQLite builds above. The other 12, on earlier
  models, all received reward 0.
* Five were Inkling runs that already used the empty-stop intervention.
  They spent about 568 more agent seconds and 83 more requests in total
  after reopening. All five hit another empty length stop and scored 0.
  A sixth used an earlier intervention after a thinking-only ordinary stop.
  We exclude it from the cost comparison.

We copied each of the 14 terminal sessions and reopened it under pi 1.10.0
with a scripted provider. No command from a session ran. We measured the
first request that could use tools, including when pi chose to summarize
before sending it.

| Allowance for the next action | Retain 20,000 | Retain 4,096 |
| --- | ---: | ---: |
| One token | 8 | 0 |
| Between 2 and 8,191 tokens | 4 | 1 |
| Full 8,192 tokens | 2 | 13 |

With shorter retention, pi summarized first in 11 cases. All 11 gained
space. In the other three it sent an action immediately at the same
allowance. Adding 5,500 copies of a filler word to the scripted summaries
left those first allowances unchanged. This probes request construction
only. It says nothing about the usefulness of the new summary.

### A live cutoff just after compaction

On `write-compressor` the first six action requests ended with tool calls.
Request 7 summarized the session. Request 8 exhausted its remaining
1,567 tokens without a visible answer. With 641 seconds left, the Lab
reopened once with a 4,096-token target. Request 9 got only 1,514 tokens
and hit the limit again. Pi then summarized and retried within the same
invocation. Request 11 got 8,192 tokens and read the decompressor.

We replayed two prefixes of this session against a scripted provider.
Both received the same follow-up prompt. The earlier boundary adds a
user turn to a run that originally continued uninterrupted. The numbers
are first action allowances in tokens.

| Where the prompt was added | Retain 20,000 | Retain 8,192 | Retain 4,096 |
| --- | ---: | ---: | ---: |
| Before request 7, short synthetic summary | 2,060 | 8,192 | 8,192 |
| Before request 7, padded synthetic summary | 1 | 728 | 8,192 |
| After request 8, no new summary before action | 1,514 | 1,514 | 1,514 |

The cutoff had been removed from pi's active context by a recorded
`context_edit`. The retained assistant turn predated the latest summary.
Pi skips the pre-prompt compaction check for such a turn to avoid acting
again on stale usage. Lowering the target on reopen could only help here
once a new turn caused pi to summarize again.

### Did the extra work produce a solution?

**Yes for the compressor.** Before the cutoff there was a scratch
experiment and no compressed file. After reopening, a directory listing
still showed no submission. Glimmer wrote a temporary encoder, corrected
a missing flag bit and delivered a 2,474-byte stream under the 2,500-byte
limit. The original executable in a fresh offline container decoded all
4,868 bytes exactly. The upstream verifier also passed its separate
recompiled decoder check. The task asked for the stream. We did not
retain the temporary encoder as a general compressor.

The controller used the original 900 seconds and 128 requests throughout.
The reopen came after eight requests and about 259 agent seconds. The
remaining 25 requests took about 334 seconds. Without reopening, this
specific trajectory ended before the deliverable existed. The
[earlier ten attempts](write-compressor.md#frozen-model-and-harness-panel)
used other setups and seeds, so they cannot isolate a Glimmer effect.

### Does the Bash preview change the decision?

**Keep the reference configuration unchanged.** For a difficult Glimmer
task where a complete answer is worth the remainder of the budget, try
one reopen. The compressor is the clearest reason to do this. For a
queue where another attempt could use the time, the cost is substantial.

We kept the broader panel's Glimmer profile, initial retention and
900-second ceiling. We enabled a single reopen on every trial. Two
initial runs failed before inference on a later request. The server
counted 33,810 prompt tokens for COBOL and 33,273 for G-code against
a 32,768-token limit. These HTTP 400 responses are **input overflows**.
They cannot trigger recovery for an empty output at a length limit.
COBOL had already been summarized. G-code had received a single
43,697-character Bash result.

We then froze six more trials. Two tested the 8 KiB preview on the
selected failures. Two fresh seeds each saw both Bash settings, with
the order reversed between tasks. Preview changes the advertised tool
description, so even commands issued before the first large output
may differ. There is no separate no-reopen arm.

| Task and seed | Bash | Clips | Agent | After reopen | Verifier | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Compressor 54910 | Stock | — | 593 s | 334 s | 6.4 s | Reward 1, handoff accepted |
| COBOL 54911 | Stock | — | 182 s | — | 6.1 s | Input overflow |
| COBOL 54911 | Preview | 4 | 900 s | 809 s | 6.1 s | Timeout |
| G-code 54912 | Stock | — | 25 s | — | 6.0 s | Input overflow |
| G-code 54912 | Preview | 7 | 900 s | 835 s | 6.1 s | Timeout |
| COBOL 54913 | Preview | 1 | 551 s | 424 s | 6.4 s | Reward 1, handoff disputed |
| COBOL 54913 | Stock | — | 846 s | 634 s | 6.3 s | Length stop |
| G-code 54914 | Stock | — | 900 s | 834 s | 6.0 s | Timeout |
| G-code 54914 | Preview | 9 | 442 s | 61 s | 6.0 s | Length stop |

Clips count Lab preview receipts. After-reopen seconds are included
in agent time, estimated from Harbor's clock and the controller's
remaining budget. Both input overflows and all five unsuccessful
reopens scored 0 and left no submission. The seven reopens cost about
3,932 agent seconds, including 3,174 on those five misses. This panel
deliberately sought hard cases. It cannot say how often a typical
workload will pay that cost.

The COBOL port matched GnuCOBOL on all three output files in each of
[six independent cases](cobol-modernization.md). The model claimed that
all 31 named checks and 120 randomized trials passed. The trace shows
30 of 31, an edit to match the empty-input warning and then a separate
120-trial randomized check with zero reported mismatches. It never
reran the named suite after the edit. Both scripts compared abbreviated
digests. A good artifact can still arrive with a misleading test report.

Preview got both selected tasks past the original rejection, at a cost
of nearly 1,600 additional agent seconds for the pair. On the fresh
pairs it delivered one more working artifact and no more accepted
handoffs. Keep it available when long observations are expected.
The 32-run comparison above still gives the better picture for general
use. A useful next test would target the exact prompt size *before*
dispatch, particularly after compaction. Simply reopening the rejected
COBOL session against a scripted provider, with three retention settings,
always sent an action first and requested 2,490 output tokens. That
client estimate cannot establish that the backend would accept the input.

[Archive, scripted replays, live trials and restoration receipts](../../results/pi-length-followup.json)
