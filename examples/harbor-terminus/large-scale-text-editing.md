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
