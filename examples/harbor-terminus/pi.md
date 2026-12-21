# Run pi on a prepared Harbor task

The Lab runs pi 1.10.0 with its own system prompt, conversation loop, tool schemas, file editing and final response. Each of its four tools operates inside the offline task container. The verifier receives the same submitted files as it does from Worker and Terminus-2.

## What counts as a pi control?

We install the [upstream release](pi/package.json) from its npm lockfile.
Pi builds the prompt, selects the conversation history, computes edits,
summarizes and produces the answer. The [Lab extension](pi/remote-tools.mjs)
uses pi’s remote operations interface to run Bash, read, write and edit in
the task. A [controller](pi_runner.py) relays the requests, bounds time and
records evidence. Only those four tools are exposed. Task-local extensions,
skills and context file discovery are disabled.

Here **stock** refers to the specific behavior under test, such as pi’s
Bash output limit or its retention target. Every arm uses the bridge.
A default interactive installation or Harbor’s installed pi agent can
behave differently. To identify a run, check `agent.kwargs` in `config.json`
for overrides, `agent/pi/settings.json` for the actual CLI settings and
`agent/pi/request-001.json` for the tools the model saw. A reopened
session has its own `resume-settings.json`.

## Prepare the controller

Use the Lab dev shell with Node 24.19.0. Set `HARBOR_SMOKE_ROOT` to a new bulk directory. Stage the controller while network access is available.

```sh
example="$PWD/examples/harbor-terminus"
poe harbor-setup "$HARBOR_SMOKE_ROOT" polyglot-rust-c
mkdir -p "$HARBOR_SMOKE_ROOT/pi"
cp "$example/pi/package.json" "$example/pi/package-lock.json" "$HARBOR_SMOKE_ROOT/pi/"
npm ci --prefix "$HARBOR_SMOKE_ROOT/pi" --cache "$HARBOR_SMOKE_ROOT/npm-cache" \
  --ignore-scripts --no-audit --no-fund
```

Before a new pi series, exercise the staged CLI with a scripted loopback model.
Run from the Lab checkout with its Worker environment. Choose a fresh output
directory for each check.

```sh
PYTHONPATH=. .venv/bin/python -B "$example/check_pi_bridge.py" \
  "$HARBOR_SMOKE_ROOT" "$HARBOR_SMOKE_ROOT/pi-control-001"
```

This CPU control starts the real CLI in its isolated network namespace. The
controller relays model requests to the script. A stub records tool commands
without running them. It checks a write, read, edit, timed Bash call and PNG
attachment, then asks for the disabled built-in `ls`. Only the four registered
tools should appear on the wire. The control also checks the rejected call,
session usage, stop reasons, image references and final text. A scored trial
still needs the real task container and verifier.

Both 0.83.0 and 1.10.0 passed the control. On the exposed `prove-plus-comm`
task with Harbor 0.27.0, both earned reward 1 with Glimmer high and seed
47801. The archived 0.83.0 trial took 17.049 agent seconds and the 1.10.0
trial took 13.591. This single pair
checks compatibility. Use the [earlier lock](https://github.com/othercriteria/harness-lab/tree/1ccb394/examples/harbor-terminus/pi)
with its matching checkout to reproduce the older setup.

Under the restoring GPU transaction described in the [Harbor guide](README.md), use this as the client command. Each invocation needs a fresh label. The default profile loads Qwen. The Inkling invocation selects its 32k profile explicitly.

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" pi-qwen-001 polyglot-rust-c pi
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" pi-inkling-001 polyglot-rust-c pi \
  --profile inkling2-mini-b12966-32k-q8kv-fit1536
```

The task declares a 900-second agent phase. Model loading, a one-token warm-up using pi's first prompt and tools, and verifier execution have separate clocks. The scored CLI starts a fresh session. The controller requests medium thinking in pi. The local provider uses the backend's thinking template and sends the Qwen recipe's 2,048-token reasoning budget. Inkling uses its backend default. Both use temperature 0.6 and seed 19550. The Harbor pi adapter allows 8,192 generated tokens per response, 128 model requests and up to 60 seconds per shell operation, all subject to the agent deadline.

## Shell and reply limits

Pi’s Bash tool starts a new shell for every call. Files persist in the
task. Background jobs cannot outlive the call, even with `nohup`. If
the supervisor reaps descendants on an ordinary exit, the extension adds
a notice after the command output and records the count in the session’s
`details.reaped_descendants`. That count includes any adopted descendants.
One shell job can create several processes. The notice leaves the exit
status and any saved output intact.

The Bash description and timeout parameter advertise the configured command ceiling. Omitting the parameter uses that ceiling. A positive timeout can shorten it. The remaining trial time can shorten either value. When the controller stops a command, pi sees the reason, elapsed time, effective limit and up to 2,048 trailing characters of captured output. It omits output containing NUL. A program that exits with status 124 still reports an ordinary nonzero exit. The Lab keeps the 60-second default to bound synchronous calls. Split longer work into batches and save intermediate results in the workspace.

For a recovery experiment, append `--pi-continue-on-length` to a scored pi invocation. The default is off. If pi exits normally but the final assistant message ends in `length` with only thinking, whitespace or no content, the controller can reopen the same session **once**. A visible partial answer or tool call is ineligible. The controller never replays a partial call. The reopened CLI keeps the workspace and uses pi's native compaction with a smaller recent-history target of 4,096 tokens. It asks for a concrete next step or final handoff. Read a PNG again to reattach it.

The original deadline and request count include summaries and the second invocation. Pi can compact and retry inside an invocation. A second incomplete ending still fails the clean-finish check. Inspect `agent/pi/continuation.json` for the original session prefix length and hash, prompt, prior call count and remaining time. The session log preserves both attempts.

In Harbor Observatory, **Reopen on length** means the option was enabled. **REOPEN** marks the controller prompt when it matches the receipt after a **LENGTH** step. The budget shown there is what remained at that point. A later **LENGTH** can precede a native retry. Check the final answer and verifier result separately. [What recovered in the trials](pi-recovery.md) · [Two SQLite endings with a working build](pi-recovery.md#can-one-continuation-recover-the-sqlite-answers)

### Choose how much history survives a summary

Use `--pi-keep-recent-tokens 8192` on a single pi run to ask pi to keep
about 8,192 recent tokens verbatim. Leaving the flag off uses the pinned
release’s 20,000-token target. The value is an estimate. Pi keeps tool
calls with their results. The system prompt, tool definitions and summary
also need room.

This uses pi’s `compaction.keepRecentTokens` setting. It leaves the
32,768-token window, 16,384-token compaction reserve, 8,192-token response
limit and overflow handling alone. If you enable the separate length-stop
recovery, its second invocation still uses 4,096. You can combine the
retention setting with `--pi-bash-preview`. The preview changes what
reaches the model on a new tool call. Retention controls how long the
result stays in the conversation.

**Leave both flags off for the reference run.** In the
[32-run Glimmer panel](pi-recovery.md#broader-glimmer-panel), all four
settings produced working artifacts. For SQLite builds specifically,
the preview is worth trying. Both reference runs finished the build but
ran out of reply space before giving an answer.

### Preview large Bash observations

For a separate Lab variant, add `--pi-bash-preview` to a single pi run
in `pair.py` or `trial.py`. Both the warmup and the active session advertise
the limit. Stock pi shows up to 2,000 lines or 50 KiB of combined output.
The variant keeps up to 8 KiB and 2,000 lines, including a notice between
the beginning and end. The exit status remains separate.

After a large command finishes, the unprivileged task account saves the
captured text in a private `/tmp/pi-output-*.txt` file inside the task.
The notice gives the exact name. Use `grep`, `sed` or `cut` on that file to
recover the relevant part without repeating a command that may change state.
The file is ordinary writable task scratch. It expires with the container.
If saving fails, the notice says so.

This is the bridge's decoded stdout followed by stderr. It cannot reconstruct
binary bytes, original stream interleaving or output past the supervisor's
128 KiB capture limit. Stopped commands retain their existing timeout or
output-limit feedback. File reads, edits and images keep their own limits.
For independent review, `agent/pi/bash-preview-NNN.json` records the full
captured streams, preview, task path, originating request and exit status
outside the task. Keep those records private like the rest of the trace.

Repeat the [bridge check](#prepare-the-controller) with `--bash-preview`
and a new output directory. [What changed on video and SQLite](pi-recovery.md#does-a-smaller-bash-preview-help)

## Let pi see a workspace PNG

Stage pi as above, choosing a [supported task, model and matching projector](vision.md#run-it). Use the same guarded launcher.

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" pi-vision-001 chess-best-move pi \
  --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24027
```

Use the corresponding text profile in the [profile table](vision.md#run-it) with a fresh label for a control. All profiles in the table use the full registered sampler. The four tools stay the same. On a vision profile, `read` on a workspace path ending in `.png` uses [the same bounded decoder as Worker](vision.md#what-reaches-the-model). A shell command that prints a path cannot trigger it. Save generated plots under the task working directory. Read one PNG per turn. If a second read would replace the first before the model sees it, the bridge asks pi to retry on the next turn without spending a view.

For a Lab-assisted diagnostic, append `--pi-image-hint` to a vision pi run. After six consecutive single-image reads alternating between two distinct normalized snapshots, the next request suggests comparing crops side by side or measuring the difference in code. The suggestion appears once per uninterrupted cycle. Every image read still runs. It changes only that model request, so look there for the hint when auditing a [repeated comparison](hurdles.md#can-pi-recognize-a-repeated-comparison).

The remote text reader rejects NUL bytes in the first 131,073 bytes, including on the read path for edits. This prevents a JPEG from consuming most of a context as garbled text in the [video example](visual-tasks.md#video-transcription). It is a binary heuristic. Shell output still arrives as text.

Pi's context extension attaches the latest successful snapshot while its matching read result remains in context. Its OpenAI-compatible transport puts the image in a subsequent user message. Worker sends it in the tool result and pre-counts the whole prompt. Pi keeps its own context management, response limit and compaction. These are comparisons of complete harnesses.

Under `agent/pi/`, inspect `image-*.result.json` for decoder receipts and `request-*.media.json` for the requests that actually carried an image. The latter record the wire digest and snapshot reference. The normalized PNG is private to the local run under `images/`. Session logs and archived chat requests keep references in place of inline media.

## Find the answer when pi compacts on exit

In Harbor Observatory, look for **ANSWER** and **COMPACT**. The first
identifies a visible final assistant message with a normal stop and no tool
call. The second holds pi's session summary. A **LENGTH** ending can also
have a summary after it. Neither a summary nor a visible answer establishes
a clean exit or a correct artifact. Check the trial outcome and verifier
separately.

For a completed trial, `summary.pi_ending` names the step in the trace API.
The trailing token count is a subset of Harbor's recorded output. It is
unknown when any trailing compaction lacks usage. A request interrupted
before pi saves its summary can be absent from ATIF entirely. Check
`agent/pi/request-*.json` for attempts. Keep the full elapsed time.

In a [review of 42 local trajectories](../../results/pi-ending-537.json),
nine ended with a marked compaction. Seven followed length stops. Only two
followed visible answers. On the SQLite trial, step 24 was the answer.
Step 25 used 1,895 of 9,202 output tokens. The 12.003 seconds between step
timestamps include other work and cannot establish time saved.

### Try a disposable session

For stock pi compaction, leave the flags unchanged. For a separate Lab
variant, add `--pi-skip-final-compaction` to a single pi run in `pair.py`
or `trial.py`. Record the variant alongside the recipe. This is only for
one-shot print mode where no later prompt will need the summary.

Pi 1.10.0 checks for compaction after `agent_end` and before print mode
settles. The [extension](pi/one-shot.mjs) cancels a threshold summary before
dispatch only when the same answer still ends the branch, no messages are
queued and no retry is pending. Overflow recovery, length stops, warmup
and the optional single reopen keep their original behavior. Both variants
now close the local HTTP connection after each response so idle sockets
cannot keep the CLI alive.

To repeat the CPU check after staging pi, choose a fresh output directory.

```sh
PYTHONPATH=. .venv/bin/python -B "$example/check_pi_ending.py" \
  "$HARBOR_SMOKE_ROOT" "$HARBOR_SMOKE_ROOT/pi-ending-001"
```

The scripted server reports high usage after three inert tool calls. Both
variants recovered from an empty length stop with compaction and reopened
a short session when requested. All 16 shared requests were byte-identical
within their pairs. With one second left at the answer and a
deliberately slow summary, the stock run exceeded its deadline. The variant
exited in time. With the earlier keep-alive relay both missed that deadline.
These controls exercise the CLI lifecycle with synthetic traffic. They do
not measure typical GPU savings or model quality.

## Inspect an attempt

Harbor Observatory shows pi's model, phase limits and native ATIF steps. For the underlying evidence, open these paths under `trials/<name>/`.

| File | What it records |
| --- | --- |
| `timing.json` | Effective Harbor phase limits and, after completion, elapsed trial time |
| `agent/pi/request-001.json` | Effective request to the owned model endpoint, including the four tool definitions |
| `agent/pi/sessions/*.jsonl` | pi's native append-only session, including tool observations and the final message |
| `agent/trajectory.json` | ATIF projection using the pinned Harbor controller’s pi session reader |
| `result.json` and `verifier/ctrf.json` | Independent verifier reward, [CTRF entries](README.md#verifier-case-counts) and phase timestamps |

Harbor's installed pi adapter places the client in the task environment. Here the client runs in a separate bubblewrap namespace with the immutable Node closure, staged dependencies, empty working directory and private session log. A private Unix socket carries model requests and tool operations. The agent-controlled shell has access only to the disposable task environment. Commands run as the Worker task user under the same descendant cleanup. The two environments share neither a mount nor a network. The bridge defaults to text. Earlier versions advertised images in the native read description even though MIME detection was disabled. Current runs describe the actual capability. Pi reads text files remotely, and its native edit tool computes replacements in the controller. Shell output arrives on command completion. Task-local extension discovery is disabled. [Upstream pi remote-operations example](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/examples/extensions/ssh.ts) · [Harbor pi adapter](https://github.com/harbor-framework/harbor/blob/main/src/harbor/agents/installed/pi.py)

## A hard task on both local models

All six scored attempts earned zero on `polyglot-rust-c` at seed 19550. The task asks for one source file that compiles as both Rust and C++ and calculates Fibonacci numbers. The independent verifier received only that source. Its oracle passed, its empty submission failed, and its scripted transfer control delivered the marker and failed grading as expected. The image contains rustc 1.75.0 and g++ 13.3.0. The brief names g++ 13.2.0.

| Model | Harness | Agent time | What reached the verifier |
| --- | --- | ---: | --- |
| Qwen3.8-27B | Worker | 776.0 s | Both compilers rejected the file. The agent used 65,536 generated tokens. |
| Qwen3.8-27B | Terminus-2 | 900.0 s | Both compilers rejected the file. The agent timed out. |
| Qwen3.8-27B | pi | 340.4 s | Rust passed the five upstream inputs. C++ compilation failed. |
| Inkling 2 Mini | Worker | 679.2 s | No source. One shell inspection, followed by three length-limited reasoning-only responses. |
| Inkling 2 Mini | Terminus-2 | 900.0 s | No source. The agent timed out. |
| Inkling 2 Mini | pi | 85.9 s | No source. The first response spent all 8,192 tokens reasoning without a tool call. |

Qwen/pi's last agent message ended at the context boundary. Pi successfully summarized the session and exited with code zero. The trace ended there, without a completed handoff. An earlier Qwen/pi attempt uncovered a bridge bug on the tool-free summary request. Its 353.9-second trace is retained as integration evidence and excluded from the table. A scripted CPU session exercised native compaction before the corrected run.

The Rust-only result is independently reproducible from the submitted file. Fresh, unprivileged recompilation succeeded and the binary also returned the correct values at inputs 46 and 47. Both language versions of the upstream oracle passed all five graded cases and failed the supplemental check at 46. The task's reward covers a smaller input range than unrestricted Fibonacci. [Receipts, clocks and independent checks](../../results/pi-comparison-121.json)

### What other evaluators saw

A pi user reported an unusually close analogue. On Terminal-Bench 2.0 with Sonnet 4.6 and pi 0.53.0, this same task consumed 34,048 tokens in a single response and produced zero tool calls. Our Inkling/pi ceiling was a Lab setting of 8,192. The recurrence makes tokens spent before the first action worth measuring. It leaves open whether more output, an earlier reasoning cutoff, or another turn would help. [Firsthand pi report](https://github.com/earendil-works/pi/discussions/1606)

Benchmark version matters here. The Terminal-Bench team reported a 74.3 percentage-point increase in pass rate for this task between 2.0 and 2.1 across its evaluated agent-model pairs. The earlier grader could reject builds that left ordinary compilation byproducts. A separate 2.1 report identified stale binaries as a source of false positives when compiler exit codes are ignored. Our separate verifier received only `main.rs`, and the supplemental audit checked each compiler's exit status. [Terminal-Bench 2.1 release analysis](https://www.tbench.ai/news/terminal-bench-2-1) · [Grader audit](https://github.com/harbor-framework/terminal-bench/issues/631) · [2.1 verifier report](https://github.com/harbor-framework/terminal-bench-2-1/issues/185)

These six losses give little leverage for ranking the harnesses. In a follow-up, Inkling/pi inspected the compilers with a smaller reasoning allowance, then stopped without a visible answer. Letting it continue once produced 12 more shell calls and compiler feedback. The verifier still received no source file. [Budget and continuation results](scheduling.md#what-happened-when-pi-could-continue-once)

### Can the same pi setup complete a terminal task?

Both pi runs on `openssl-selfsigned-cert` finished with a final handoff and passed all six upstream checks. The earlier Worker and Terminus-2 runs used the same prepared task checksum and the same agent and verifier images. Each cell is one observation. Times cover the agent phase.

| Model | Worker (earlier) | Terminus-2 (earlier) | pi |
| --- | ---: | ---: | ---: |
| Qwen3.8-27B | 92.0 s | 59.3 s | 54.0 s |
| Inkling 2 Mini | 36.3 s | 85.8 s | 49.3 s |

Inkling/pi made ten tool calls and Qwen/pi made eight. A separate offline check confirmed both self-signatures, key and certificate matches, 365-day validity periods, and the dates and fingerprints in the reports. Both submissions stored the key and combined PEM with mode `0600`. This establishes that both local models can use pi’s tools and finish a multi-step task under the tested configuration. [Earlier certificate comparison](../../results/harbor-cert-verifier-modes-085.json) · [New pi attempts and audits](../../results/pi-comparison-121.json)
