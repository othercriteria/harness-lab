# Terminal pacing on a million-row Vim task

Terminal-Bench 2.1 asks for a Vim script that transforms a million-row CSV using three distinct macros with a combined length under 200 keystrokes. The reference workstation gives each agent 1 CPU in the task container and the upstream 1,200-second agent ceiling. Upstream labels the task medium and estimates 40 minutes of expert work. [Public task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/large-scale-text-editing)

## What the traces show

We used Inkling 2 Mini at IQ4_NL, low effort, 32k context and seed 19550 for each run. Each cell had a separate local server and a one-token warmup. The first paced attempt stopped before grading when the host-wide swap-out guard tripped. Its partial trace and artifact were retained. The retry used the same recipe and original guard. [Panel receipt](../../results/harbor-vim-pacing-260.json)

| Harness | Upstream checks | Agent time | Verifier time | Model calls | Backend time |
|---|---:|---:|---:|---:|---:|
| Stock Terminus-2 | 5/5 | 176.6 s | 97.1 s | 8 | 29.8 s |
| Completion-aware Terminus-2 | 5/5 | 112.8 s | 68.0 s | 7 | 36.9 s |
| Worker | 0/5 | 1,200.0 s | 7.7 s | 96 | 687.4 s |

Calls and backend time exclude the prefix warmup. Backend time sums the intervals when the inference server occupied its request slot, including interrupted calls. Each Terminus run finished normally. Worker reached the agent deadline.

The clearest saving came at the end of the paced run. Inkling requested 10 seconds for a full-file `diff -q` followed by `echo MATCH`. Bash returned to the primary prompt with `MATCH`, and the controller delivered that output in 0.32 seconds. The stock run requested 10 seconds for the equivalent `cmp` check. [Pacing receipt](../../results/harbor-vim-pacing-260.json)

The scripts also differed. Stock Terminus spent 67.2 seconds running its generated Vim macros and requested two 60-second waits, the second an empty poll. The paced run's macros took 44.7 seconds and fit inside a single 60-second wait. The pacing adapter honored that full wait. On the paced trajectory the final comparison saved 9.7 seconds against its own requested wait. The two agent times also reflect different scripts, model turns and polling decisions.

Worker spent its early turns testing whether whitespace determined the field order. After four reasoning-loop interruptions and a checkpoint, it tested the reverse-order rule on 1,004 sampled rows and matched them all. Four later Vim checks hit tool wall limits. The last used the remaining 42 seconds available to a command. Worker then requested a copy of its scratch script to the deliverable path. The controller declined the copy with about two seconds left, during the time reserved for handoff. Harbor recorded a valid zero with no submitted file. The exact script from Worker’s last scratch-file write passed all five checks in a separate offline replay. The upstream result stays zero. Writing the candidate to the requested path before starting the long check would have left that implementation available for grading. [Controller and verifier evidence](../../results/harbor-vim-pacing-260.json) · [Worker follow-up](https://github.com/othercriteria/harness-lab/issues/261)

Applied retrospectively to the four COBOL traces that motivated the experiment, the rule would have inspected three commands totaling 12 requested seconds out of 407.1. That is an upper bound on savings for those traces. Many of the long waits involved shell scripts, compound probes or earlier commands in a batch. Keep this variant opt-in. The stock Vim run suggests that detecting the end of an already-running foreground command during a later empty poll deserves a separate test. [COBOL trace eligibility](../../results/harbor-vim-pacing-260.json) · [Original COBOL timing investigation](cobol-modernization.md#why-the-gpu-went-idle-between-actions)

## Does Worker benefit from more context or reasoning effort?

On this task, medium effort delivered a working script at both context sizes. At 32k it finished almost four minutes earlier than at 64k. The four runs used one seed per configuration on a task selected after the original 32k/low failure. The 32k/low row is that historical run. All three new runs used the same task and image checksums, 1,200-second agent ceiling, 60-second maximum per shell command, and Worker instructions. Each used a fresh backend and a one-token warmup. All 49 target and four draft layers were on the GPU at both context sizes. [Comparison receipt](../../results/harbor-vim-worker-recipes.json)

| Context | Effort | Upstream checks | Agent time | Recorded tool time | Context resets | Interrupted loops |
|---|---|---:|---:|---:|---:|---:|
| 32k | Low | 0/5 | 1,200.0 s | 477.8 s | 4 | 4 |
| 64k | Low | 0/5 | 1,200.0 s | 931.1 s | 0 | 0 |
| 32k | Medium | 5/5 | 970.0 s | 408.1 s | 3 | 0 |
| 64k | Medium | 5/5 | 1,198.7 s | 659.5 s | 0 | 4 |

Both low-effort attempts reached the deadline with an empty deliverable path. Both medium-effort attempts submitted and passed the independent verifier on regenerated input. At 32k, one substitution did the transformation and the other macros moved the cursor. At 64k, two macros divided the transformation and the third pressed Escape. That run's full-file check took 58 seconds, just inside the tool limit. These runs make 32k/medium a candidate for a repeat on this task. Other tasks and seeds would be needed to choose a default.

The tool cards in Observatory show how much of the agent budget went into shell work. At 64k/low, eight calls spent a combined 462.5 seconds reaching their wall limits. At 32k/medium, `tool-027` printed a background PID and returned exit code zero. The supervisor recorded one reaped descendant. The model saw the PID and exit code. It then used two later calls to sleep and poll for that job. Reporting descendant cleanup in the same observation could save futile polls. An asynchronous interface would also need a case where Worker can do useful independent work during the wait. [Asynchronous tool proposal](https://github.com/othercriteria/harness-lab/issues/162)

A post-trial CPU replay tested the simpler intervention. The exact script created at `tool-013` in the 64k/low run hit the 60-second limit at `tool-014`. Given a 120-second cap on the same agent image and one CPU, Vim exited zero in 77.6 seconds and its million-row output matched byte for byte. This was a scratch-file replay. The original attempt still scored zero. It gives a concrete reason to try a longer *requested* synchronous wait while retaining a short default and the agent deadline. [Replay conditions and script digest](../../results/harbor-vim-worker-recipes.json)

## What counts as terminal completion

Stock Terminus-2 sends a batch of keystrokes to tmux and waits at least the model's requested duration after each send. The Lab variant can shorten the **last** wait in a batch. It considers previously unseen, complete foreground command lines from a short list, including file inspection and compilation. The threshold is one second. Editors, heredocs, explicit polls, control keys and earlier batch items keep their stock timing. [Adapter](terminus_pacing.py)

The observer runs inside the disposable agent environment. Bash consumes a fresh ticket when it accepts a complete command. When the primary prompt returns, it publishes that ticket and the Bash history entry. Both must match the current send. A delayed command can continue running after its requested wait expires. If the shell hooks or history are unavailable the controller waits the requested duration. These signals affect pacing only. Harbor scores the transferred Vim script in a separate offline verifier. [Adapter](terminus_pacing.py) · [Task preparation](prepare.py)

The CPU control uses Harbor's real tmux session and a pinned COBOL image. It compiles a program, blocks on a FIFO, sends shell-looking text to an interactive program, then checks that the same text works as a command at the shell. To reproduce it, use the Harbor controller's Python and the bulk root containing the prepared COBOL task.

```bash
"$HARBOR_SMOKE_ROOT/.venv/bin/python" examples/harbor-terminus/check_terminus_pacing.py "$COBOL_ROOT"
```

## Reproduce the scored comparison

Prepare the task and run the CPU admission controls with `poe harbor-setup "$HARBOR_SMOKE_ROOT" large-scale-text-editing`. The upstream reference passes, the empty workspace fails, and a scripted Worker transfers its edit and fails. The verifier regenerates clean input, runs the candidate in headless Vim, generates expected output and compares the full files. It also checks the script structure and register contents. The sealed independent submission passed all five tests.

Within the usual guarded GPU session, use `pair.py` with the same options for both Terminus runs and add `--completion-aware` only to the second. The examples below assume the registered local Inkling profile is available. [GPU session and Harbor setup](README.md#set-up-a-task-by-name)

```bash
profile=inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512-effort-low
python examples/harbor-terminus/pair.py "$HARBOR_SMOKE_ROOT" vim-stock large-scale-text-editing terminus-2 --profile "$profile" --seed 19550
python examples/harbor-terminus/pair.py "$HARBOR_SMOKE_ROOT" vim-paced large-scale-text-editing terminus-2 --profile "$profile" --seed 19550 --completion-aware
python examples/harbor-terminus/pair.py "$HARBOR_SMOKE_ROOT" vim-worker large-scale-text-editing worker --profile "$profile" --seed 19550
```

For the Worker context and effort comparison, use the exact `profile` for each row in the [comparison receipt](../../results/harbor-vim-worker-recipes.json) and a fresh session label per invocation. For example, this runs the 32k/medium configuration.

```bash
python examples/harbor-terminus/pair.py "$HARBOR_SMOKE_ROOT" vim-worker-32k-medium large-scale-text-editing worker --profile inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512 --seed 19550
```

Qwen4 later earned full reward on this task in 564.3 agent seconds with the longer per-command timeout. Its first byte-exact comparison came after 113.9 seconds. [Qwen4 trial and comparison limits](../../docs/december-model-intake.md#qwen4-on-the-million-row-vim-task)
