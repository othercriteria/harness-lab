# From a visual judgment to a jump detector

Terminal-Bench 2.1’s `video-processing` asks for a Python program that identifies takeoff and landing. The agent sees one example clip. The grader also runs the program on a different clip from the same camera. The program has to work with OpenCV, NumPy and TOML.

**One frame separated the two Worker submissions on each video.** Inkling with vision passed. Text-only Inkling put both takeoffs one frame beyond the accepted range and agreed exactly on both landings. Both programs tracked a 37-frame delay exactly. The binary score exaggerates the practical difference here.

| Inkling 2 Mini | Requests | Agent | Verifier | Reward | Public clip | Second clip | Delayed public clip |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| Worker with vision | 93 | 494.2 s | 20.0 s | 1 | 54, 62 | 223, 231 | 91, 99 |
| pi with vision | 113 | 293.4 s | 6.0 s | 0 | No program | — | — |
| Worker with text tools | 38 | 267.4 s | 8.1 s | 0 | 55, 62 | 224, 231 | 92, 99 |
| Upstream reference | — | — | — | 1 | 54, 63 | 222, 232 | 91, 100 |

Each pair gives takeoff and landing in frames. We replayed each program in isolation to record both numbers because a failed takeoff assertion skips the landing comparison. The delayed clip was a separate diagnostic. The passing Worker program spent about 4 and 10 seconds processing the two upstream clips during verification.

## What the agents did

Worker inspected frames and tracked moving regions against the first frame. Its first program found a spurious one-frame jump at frames 47–48. A revision still predicted 47–49. It then excluded bounding boxes clipped by the image edges when estimating foot position. The final program found frames **54 and 62**. Its handoff cited the final command and views of frames 54, 62 and 63. Those views support its reading of the motion, though exact ground contact between frames is a judgment call. It explicitly limited its testing claim to the public example.

The text-only Worker rendered motion masks as ASCII and tracked the largest moving component between consecutive frames. It estimated foot height from the bottom of the component. Its handoff reported the public result accurately and noted uncertainty about frame indexing. Shifting the numbering of both events would also shift two landings already at the lower edge of the accepted ranges.

Pi [got stuck comparing two frames](https://github.com/othercriteria/harness-lab/issues/357). Requests 26–84 each carried a new read of frames 53 and 54 in strict alternation. We checked the distinct PNGs, their frame labels and the recorded request hashes. The backend logged repeated image decoding. Only one view stays attached at a time. Request 84 allowed one reply token. The [optional continuation](pi-recovery.md) restored enough room for pi to switch to numerical measurements, build a montage and examine crops.

Pi obtained 25 further tool results. One recorded a refusal to execute a Bash call whose arguments ended mid-expression at a length cutoff. Pi then issued a complete replacement. The next one-token cutoff ended the attempt with only an exploratory script. No `jump_analyzer.py` reached the verifier.

Worker delivered 30 views of 19 distinct PNGs. All 66 Worker requests with images matched the preflight token count. Pi delivered 85 views of 24 distinct PNGs. The alternating sequence accounts for most of the difference. Revisiting an image can also be useful, particularly after a context reset. Worker used four resets.

## What the verifier establishes

Two of the five pytest cases check file availability. One inspects imports. Only two run the program. Takeoff and landing must each fall inside an inclusive range. The brief gives no labeled frames, indexing convention or precise ground-contact rule. A blind reviewer chose zero-based indexing, the first airborne frame and renewed ground contact, and estimated 54 and 62 on the public clip. Their sealed implementation passed the public case but predicted takeoff at 229 on the other clip, outside 219–223. We kept the upstream brief and grader intact.

The brief requires exactly two integer fields. The upstream reference program passes the grader while also emitting a velocity. The tests check for the required keys and compare their values to the ranges. Both Worker programs wrote exactly the required integer fields on all three inputs.

For the delay check we prepended 37 copies of the first frame and encoded lossless RGB at 30 fps. OpenCV in the verifier image confirmed that all 120 original frames decoded identically after the prefix. Each invocation ran in a new offline container as an unprivileged user with just one input under a different filename. This checks sensitivity to the timing of the jump on one clip. It adds no evidence about different camera positions or athletes.

## Reproduction

Use the [offline setup](README.md#set-up-a-task-by-name) with `video-processing`. The oracle passed and the empty and scripted transfer controls failed as expected. The overlay keeps the public example available to the verifier, installs the upstream OpenCV and TOML pins there and transfers only `/app/jump_analyzer.py`. Use the recorded images to reproduce the environment. Upstream specifies an OpenCV lower bound in the agent image.

After the root and a fresh label, pass one of these argument lists to [the guarded launcher](README.md#run-one-warm-attempt-per-task). [Stage pi](pi.md#prepare-the-controller) first for its arm.

```sh
video-processing worker --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24058
video-processing pi --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24058 --pi-continue-on-length
video-processing worker --profile inkling-iq4nl-b13171-32k-dspark-n7 --seed 24058
```

Each arm ran once, warm, with a 32K window and 3,600 agent seconds. Pi allowed 128 requests, Worker 256. The vision profiles add a projector and tool instructions. The text-only Worker still has the full video and OpenCV. This was a fresh task for the Lab, with unknown model training exposure. [Frozen panels, scores and extra checks](../../results/harbor-pi-recovery-258.json)

## Can pi recognize a repeated comparison?

Across 16 earlier vision trials, 92 of 266 successful reads revisited a normalized PNG. We replayed pi’s native messages, splitting at compactions, and projected Worker tool receipts into the same sequence, splitting on errors and other tools. Only one sequence reached six strictly alternating reads of two distinct images. It was the failed pi run above. Repeated viewing alone would have flagged the successful Worker too.

We added a Lab option, [`--pi-image-hint`](pi.md#let-pi-see-a-workspace-png). In a scripted eight-read cycle with the pinned pi CLI, request 7 carried the hint once. With the option off, no request did. In both arms every request after the first carried exactly one PNG.

The live retry kept the seed, model, task and one permitted length continuation. Its path diverged before the hint. It had already spent the continuation after request 27. Requests 47 through 62 then carried 16 fresh receipts for the same alternating pair. Request 52 included the comparison suggestion with room for 4,981 output tokens. Ten more alternating reads followed. The last reply hit a four-token allowance. Native compaction ran, but pi produced no final answer or program. Reward was 0 after 227.2 seconds of agent time and 6.1 seconds of verification. The shorter run gives no evidence of time saved by the hint.

Keeping both frames would address a different problem. The preceding PNG here would have added about 0.75 MB of base64 per request, plus image tokens and processing. Pi’s bridge accepts only the latest issued snapshot. A two-view experiment would need to bind both receipts, retire each when its observation leaves context, and account for both in the archived request and viewer. A side-by-side crop can already fit in one view.

[Replay and live receipts](../../results/harbor-pi-image-cycle-357.json)
