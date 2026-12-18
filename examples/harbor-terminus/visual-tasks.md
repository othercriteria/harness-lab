# Reading pseudocode and transcribing a game

On a single RTX 4090, the same Inkling Worker took **10.4 seconds with a PNG and 280 seconds with text tools** to solve a pseudocode task. On a video, it took 28 successful views and still failed to deliver a transcript in 30 minutes. The difference was where the work lay. The first task needed a good reading of one picture. The second required finding hundreds of events and preserving their order.

These are single-seed development runs on two Terminal-Bench 2.1 tasks. They show what the agents did with particular inputs. They give little information about typical speed, reliability or model rank. [Run a vision profile](vision.md) · [Measurements and evidence digests](../../results/harbor-vision-expansion.json)

## Code from an image

The brief supplies a PNG of pseudocode, a short prefix of the expected answer and a file to write. The computation uses the original file bytes. The [decoder](vision.md#what-reaches-the-model) sent a normalized 768 × 532 view of the 1,160 × 804 original. Each successful agent used the original file for the computation.

| Runner and model | Delivered views | Requests | Agent | Verifier | Reward |
| --- | ---: | ---: | ---: | ---: | ---: |
| Worker, Inkling | 1 | 5 | 10.4 s | 6.1 s | 1 |
| Worker, DaisyRose | 1 | 6 | 21.5 s | 6.1 s | 1 |
| pi, Inkling | 4 | 11 | 17.3 s | 6.0 s | 1 |
| Worker, Swift Inkling | 1 | 5 | 7.4 s | 6.1 s | 1 |
| Worker, Qwen4 | 0 | 3 | 3.0 s | 5.8 s | 0 |
| Worker, Inkling with text tools | 0 | 68 | 280.0 s | 6.0 s | 1 |

The stock Inkling comparison holds the seed, task images, model weights, sampling and budgets fixed. The vision arm adds the projector, tool, instructions and image-aware token counting. It generated 1,193 tokens. The text arm generated 29,257 and reset twice. It combined Tesseract, pixel analysis and a search over plausible interpretations using the public prefix. The final calculation was correct. Its handoff overstated agreement between OCR passes. The cited crops disagreed about several characters.

Pi inspected the whole image and several crops. The bridge rejected an additional read outside the workspace before decoding. Pi moved the crop into the workspace and continued.

### A recoverable interface failure

Qwen4 issued the same pair of calls three times. Each time Worker rejected the whole batch without executing anything. The message “Use this tool alone” left the offending tool unnamed. The image call also used the absolute path in the brief, which the adapter would have rejected.

We named the tool in the rejection and accepted the exact task working directory as a path prefix, keeping the same traversal and symlink checks. In a separate same-seed diagnostic the first request was byte-identical and the model proposed the same pair. The next response called only `view_image` with the task path. Qwen4 delivered the correct file in **10.0 seconds**, five requests and one view. The verifier took 6.0 seconds. The original zero stays in the table.

Qwen4 uses a [different expert placement](vision.md#run-it) for vision. The initial projector allocation failed with the text recipe. A synthetic left/right check worked with four expert layers on CPU, reaching 636 MiB free in one-second samples. We selected six for both scored attempts. The passing attempt reached 1,531 MiB free. This measures one host and can miss transient peaks.

## Video transcription

The supplied 190.1-second recording shows someone playing Zork. The brief asks for the inputs in order, one per line. The agents could extract frames inside their offline task containers. The model received at most one PNG at a time.

**The reference itself misses inputs.** A blind reader submitted 284 lines, counting each nonempty submission at a game prompt, including follow-up replies. The grader compares against 280 lines using character-level edit similarity with a 90% threshold. The blind submission scored 99.26% similarity and passed. At 190 seconds the recording shows two final commands present in that submission and absent from the reference. We did not adjudicate every difference. Keep an upstream pass distinct from a claim of complete transcription.

* **Worker with Inkling** timed out at 1,800 seconds without writing the required file. It made 180 requests, reset five times and delivered all 28 successful views. Five more views failed. The 137 requests carrying an image included 136 with returned usage. All 136 matched the preflight token count. Tool receipts accounted for 1,187 seconds, including eight wall limits. The agent tried OCR, cropped prompts and contact sheets. Its last script printed 261 candidate groups with visible recognition errors. The verifier took 5.8 seconds and scored zero.
* **Pi with Inkling** stopped after 31.3 seconds and ten requests. FFmpeg could write JPEGs after failing to encode PNGs. Pi read a JPEG through the text path and received 28,752 characters of binary noise. The next request reported 24,572 uncached input tokens. Its last reply had room for 25 tokens and ended in thinking. No image reached the model and no file reached the verifier. Grading took 5.8 seconds and scored zero.

### Two sources of wasted work

Both agents hit [FFmpeg thread failures](https://github.com/othercriteria/harness-lab/issues/350). With 48 CPUs visible and a quota of one, a short reproduction peaked at 99 tasks. A 64-slot limit reproduced the failure. A single PNG encoder thread was enough to avoid it. A [controlled follow-up](timing.md#agent-processes-and-threads) reproduced the error with a second container using the same numerical UID.

Tesseract could start multiple threads even with `OMP_NUM_THREADS=1`. We timed sequential OCR on the same six 640 × 360 frames after warmup. The default took 4.80 and 4.71 seconds, bracketing two runs at 1.67 and 1.63 seconds with `OMP_THREAD_LIMIT=1`. Output hashes matched. [Fresh OCR preparations](README.md#numerical-thread-pools) now set that variable. The timing covers this small sample only.

### Did pi recover?

On a separate same-seed trial we kept the Docker image IDs and changed two things. The new preparation set the OpenMP thread limit. The pi adapter rejected NUL-containing text reads with a short suggestion to convert an image to PNG.

Pi encountered a JPEG again, converted it and made three successful image reads. We verified 26 requests carrying an image. It reached 382 OCR files, then printed two text results of about 7,700 and 17,000 characters. The last request allowed **one output token**. It stopped for length after 38 requests and 364.8 seconds. No transcript reached the verifier, which scored zero in 5.8 seconds. A scripted run of the isolated CLI also checked a rejected binary read followed by a normal text read and a delivered PNG.

The binary guard addressed one way to fill a context window. The remaining failure also occurs with legitimate text output. This is a useful [pi continuation case](https://github.com/othercriteria/harness-lab/issues/258). We have no end-to-end estimate of the OCR change alone.

### Did fixing FFmpeg solve the video task?

Both agents extracted 951 PNGs at five frames per second with default encoder threading. Each peaked at 103 of 128 process slots with no denials. We kept the repaired pi trial’s images, OpenMP setting, model, seed and time limits. Only the agent Compose file changed in the task preparation. Worker’s original run also predates the OpenMP change. [Replay evidence](../../results/harbor-agent-pids-350.json)

| Agent | Delivered views | Requests | Agent time | Verification | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| pi | 15 | 53 | 656.6 s | 5.9 s | No transcript, reward 0 |
| Worker | 14 | 111 | 1,793.9 s | 6.7 s | 347 lines, 53.80% similarity, reward 0 |

Pi recovered from an [undisclosed 60-second shell limit](https://github.com/othercriteria/harness-lab/issues/352) by batching OCR. It ran into a different limit on the final image read. Pi estimated 27,535 tokens from previous usage plus 123 for the latest tool text and 1,200 for the image. That left less than its 4,096-token reserve in a 32,768-token window. Pi requested one output token and returned no visible answer. The backend reported 27,558 input tokens. Our bridge replaces the older image while pi estimates the new one as an addition. Replaying the pinned estimator matched the requested maximum on all 52 calls after the first. [Continuation investigation](https://github.com/othercriteria/harness-lab/issues/258#issuecomment-7826452049)

Worker spent 1,412 seconds in tools and reset context four times. It eventually used the 190-frame sample at one frame per second, read overlapping sections of the scrolling transcript with OCR and tried to join them. The handoff warned that many commands needed review. The file repeated some sequences and omitted others. At most 173 of the 280 reference lines could be matched exactly in order, or 193 after lowercasing and trimming whitespace. Even perfect deletion of extra lines would leave missing or misread commands. These line counts are diagnostic. The upstream grader scores characters.

In a [bounded continuation trial](pi-recovery.md#two-different-one-token-replies-in-one-video), pi recovered five tool calls after an image read left only one reply token. A large text observation then consumed most of the recovered space.

## Scope and reproduction

We used the [offline Harbor setup](README.md#set-up-a-task-by-name) with the upstream briefs, checks and agent ceilings of 1,200 seconds for `code-from-image` and 1,800 seconds for `extract-moves-from-video`. The oracle passed, the empty submission failed and a scripted Worker transfer reached the verifier and failed on each preparation. Both sealed blind submissions passed in isolation. The agent and verifier ran in different containers. Neither scored agent had network access.

The [profile table](vision.md#run-it) gives the exact 32K recipes. Seeds were 24035 for code and 24036 for video. Agent times exclude loading, warmup and grading. Backend loading alone took about 5–18 seconds. Worker and pi kept their own prompts, tool protocols and generation budgets. For the original environment use the measured revision in the [receipts](../../results/harbor-vision-expansion.json). New preparations include the OCR change and container PID limit. We make no leaderboard claim.
