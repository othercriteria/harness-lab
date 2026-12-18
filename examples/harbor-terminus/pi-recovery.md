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
