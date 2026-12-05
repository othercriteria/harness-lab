# Generation budgets and calendar scheduling

The previous six attempts on `polyglot-rust-c` earned zero. We revisited two that ended with time still available, changing one budget for each. On a fresh Terminal-Bench 2.1 calendar task we ran all six model and harness pairings under settings chosen before seeing any scheduling results. Each pairing had one warm attempt at seed 19550 on the same RTX 4090. [Original comparison](pi.md#a-hard-task-on-both-local-models) · [Calendar results](#what-the-scheduling-verifier-sees)

## What a tool call can tell us

Inkling/Worker’s only shell command in the earlier polyglot run established that the compilers were installed. Its next three generated responses explored macros and syntax shared by C++ and Rust. All three ended at the output boundary. Each retry saw the format-error message and the earlier shell observation. Its prompt omitted the previous response’s discarded reasoning, including the ideas it had already explored. No subsequent compiler result entered the conversation.

A compiler error can preserve a concrete counterexample for the next turn. An environment listing can establish what tools are available. Counting both as one action hides that difference. We retained the upstream verifier as the primary measure of correctness, and used first action, submitted files and independent compilation to describe how each run got there.

## What changing the budgets bought

| Model and harness | Budget change | Agent time | Verified outcome |
| --- | --- | ---: | --- |
| Qwen/Worker | 65,536 → 131,072 cumulative output tokens | 776.0 → 607.2 s | The earlier source failed both compilers. The new source passed both compilers and all five graded inputs. |
| Inkling/pi | Backend-default reasoning → 2,048 requested reasoning tokens per response | 85.9 → 46.7 s | The earlier run filled its first 8,192-token response without acting. The new run inspected the compilers, then ended with reasoning only. Neither run submitted a file. |

Qwen used 50,380 tokens in the passing run, all within the old budget. The first model request, generated reasoning and shell command matched across attempts. The next request incorporated a slightly different remaining time and a different timestamp from the directory listing. By request two the generated commands had diverged. A fixed seed cannot make this a counterfactual continuation of the original run.

The successful trace tested how nested comments are parsed, combined the difference with conditional compilation, and invoked both compilers on the final source. Separate builds gave the right Fibonacci values at the supplemental inputs 46, 47 and 92. Both implementations used 64-bit arithmetic and wrapped at 93. Keep the old ceiling available for reproductions. The higher allowance is useful when an operator deliberately wants wall time to be the limiting resource.

Inkling/pi’s first response used 2,125 output tokens including its tool call. The second used 2,052 and reported `stop`. Its native session contained reasoning as the only content in that message. The controller correctly recorded an incomplete attempt.

### What happened when pi could continue once?

In a separate polyglot experiment, the controller reopened pi's existing session once after a reasoning-only stop. It sent a short request to continue the original task or give a final handoff. The original deadline and model request allowance still applied. Three scripted CPU cases exercised a visible handoff on the next turn, another empty answer and an exhausted request allowance. Only the first finished cleanly.

Inkling/pi reached the stop after two requests, with 854.1 seconds left. It then made 12 more shell calls. Several scratch programs compiled and ran as Rust while the C++ compiler rejected them. Near the end, four differently named probes returned the same C++ error at the same line. The last assistant message ended at the length limit. Pi compacted its session and exited without a visible handoff. The verifier received no `main.rs` and scored zero. The agent phase took 305.9 seconds and the whole trial took 337.5 seconds. This run used a separate controller patch against revision `67c90d3`. [Scored prototype patch](../../configs/comparison-patches/harbor-pi-single-continuation.patch) · [Trial and CPU controls](../../results/harbor-budget-scheduling-124.json)

## Reproduce the budget choices

Prepare each task in a fresh bulk experiment directory using `poe harbor-setup`. Stage the pinned pi CLI as described in the [pi guide](pi.md#prepare-the-controller). The commands below are clients for the usual restoring GPU transaction. `$py` is the Lab interpreter. Each invocation requires a fresh session label.

```sh
pair=examples/harbor-terminus/pair.py
"$py" "$pair" "$HARBOR_SMOKE_ROOT" budget-qwen-worker polyglot-rust-c worker \
  --worker-request-limit 64 --worker-tool-limit 128 --worker-total-tokens 131072
"$py" "$pair" "$HARBOR_SMOKE_ROOT" budget-inkling-pi polyglot-rust-c pi \
  --profile inkling2-mini-b12966-32k-q8kv-fit1536 --pi-reasoning-tokens 2048
```

The Worker command selects the recorded 64-request allowance and the larger cumulative output budget. To reproduce the earlier Worker allowances, pass `--worker-request-limit 64 --worker-tool-limit 128 --worker-total-tokens 65536`. The pi override asks the backend to bound reasoning within each model response. Omit `--pi-reasoning-tokens` to use pi’s earlier backend-default reasoning setting. Pi’s 8,192-token output limit covers both reasoning and the visible answer or action. The upstream agent ceilings were 900 seconds on polyglot and 1,200 seconds on scheduling. Harbor timed verification separately.

## What the scheduling verifier sees

`constraints-scheduling` gives the agent three calendars and asks it to write the earliest compliant one-hour invitation. The brief also requires that the inputs remain intact. Harbor transfers the invitation **and all three final input calendars**. The separate verifier image has no pristine calendars in `/app` that could mask a missing input. Its original tests check the contents against the expected inputs. The reference earned full reward. The empty attempt and scripted transfer control both earned zero, and the verifier received the scripted marker intact.

An independent minute-by-minute enumeration of the shipped calendars finds Wednesday, January 17, 2024, 11:00–12:00 UTC. We also compare the three exported calendars byte for byte with the originals. Two supplemental format checks look for a UTC event timestamp (`DTSTAMP`) and CRLF line endings. Those details matter when another application consumes the invitation. The upstream reference output omits `DTSTAMP` and uses LF, and still passes its grader. The supplemental checks cover only these named properties of the format. [iCalendar event properties](https://www.rfc-editor.org/rfc/rfc5545.html#section-3.6.1) · [Content lines](https://www.rfc-editor.org/rfc/rfc5545.html#section-3.1)

All six attempts finished cleanly, passed the three upstream checks, selected the independently determined interval and named all three attendees. The other valid start was Thursday at 11:00. Every exported input matched its original bytes. As a separate control, the upstream integrity test passed the reference export and failed when one input was changed or removed.

| Model | Worker | Terminus-2 | pi |
| --- | ---: | ---: | ---: |
| Qwen3.8-27B | 72.8 s | 87.0 s | 62.5 s |
| Inkling 2 Mini | 57.8 s | 40.1 s | 55.2 s |

These are agent-phase times. Both Worker runs used the 131,072-token allowance and stayed below 8,000 generated tokens. Both pi runs requested the 2,048-token reasoning allowance. Terminus-2 used its established settings for each model. Five invitations included a UTC event timestamp. Inkling/pi’s invitation omitted it. All six used LF line endings. These details matter for calendar clients that enforce the iCalendar format even when the proposed time is correct. [Pinned images, trial timings, integrity replay and artifact checks](../../results/harbor-budget-scheduling-124.json)
