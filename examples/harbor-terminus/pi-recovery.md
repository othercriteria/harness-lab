# Can pi make progress after hitting a limit?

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
