# What does a Bash-only agent give up?

Worker and the Bash-only comparison now use the same
[mini-SWE-agent 3.1.0](https://pypi.org/project/mini-swe-agent/3.1.0/) loop.
They give control of the message history to different components.

- **Worker** selects upstream `full`. The Lab can still mask observations,
  checkpoint and reset the live history. There is no second summarizer.
- **Mini** selects upstream `compact`. At an estimated 70% of the 32,768-token
  window, it asks Glimmer for a summary with tools disabled. Any nonempty
  summary replaces earlier work in the next request, keeping the system
  prompt, task and workspace. Both summary and action calls count toward the
  same request and time limits.

Inspect `agent/mini/settings.json` for the context policy and
`agent/mini/outcome.json` for summary requests and installed replacements.
The native trajectory keeps the full history. The controller expands nested
summary exchanges for Harbor’s ATIF converter so their token use is visible.

### Did the summary finish?

Harbor Observatory shows summary requests and replacements separately.
Each new `summary_attempts` entry records the request number, the wire
`finish_reason` and whether upstream installed the replacement. An empty
answer can consume all remaining tokens. A clipped answer can replace
history. A normal stop says nothing about factual completeness.

For metered answers, `headroom_tokens` is the context window minus that
request’s prompt tokens. Compare it with `completion_tokens`, including
reasoning. A context rejection has no measured completion. The optional
`next_prompt_tokens` is the measured prompt size of the immediately
following action request. It can be absent even after a replacement,
for example when the last request was a summary. Older receipts without
this breakdown display unknown finishes.

We replayed stored model responses and tool observations through mini
with HTTP and command execution stubbed. The message lists matched every
original request. The new ATIF export reconciled with the sums of metered
responses. This CPU check leaves the original receipts unchanged.

| Trial | Summary request | Result | Replaced | Output / headroom | Next prompt | ATIF input / output |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| Async at 90% | 15 | Empty, length stop | No | 1,368 / 1,368 | 31,145 | 293,714 / 21,241 |
| Async at 70% | 15 | Clipped | Yes | 3,856 / 3,856 | 5,133 | 246,931 / 30,448 |
| [pMARS](../../results/harbor-build-pmars.json) at 70% | 12 | Normal stop | Yes | 5,840 / 6,459 | 6,783 | 289,719 / 10,624 |

The first run also had a rejected summary request at step 17. It contributes
one attempted request and no metered response. We kept the 70% threshold.
The pMARS run finished its summary with 619 tokens to spare.

## What changed with 3.1.0

Glimmer earned reward 1 on all four attempts in the paired panel.
Only three submitted. On `cancel-async-tasks`, mini already had a working
file when it ran out of room to summarize. [Panel and follow-up receipts](../../results/harbor-mini-31.json)
keep the original outcome and the later diagnostic separate.

| Task and seed | Runner | Requests | Output tokens | Agent | Verifier | Completion |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Coq, 55701 | mini | 7 | 1,886 | 19.3 s | 6.7 s | Submitted |
| Coq, 55701 | Worker | 8 | 1,462 | 15.0 s | 6.7 s | Submitted |
| Async, 55702 | Worker | 12 | 9,036 | 93.1 s | 20.0 s | Submitted |
| Async, 55702 | mini at 90% | 17 | 21,241 | 246.0 s | 20.1 s | Context overflow |

Both Coq objects and fresh builds passed the [kernel and assumptions checks](check_proof.sh).
On async, both used `TaskGroup`. Worker bounded the number of workers.
Mini created a task for each job behind a semaphore. We independently
confirmed that both ran five jobs with a peak of two. Under `asyncio.run`,
both finished awaited cleanup for the two active jobs on SIGINT without
starting the three waiting jobs.

Two exploratory checks exposed a tradeoff beyond the benchmark. With a
bare `run_until_complete` caller, mini’s temporary SIGINT handler allowed
cleanup to finish before control returned. Worker’s caller still had to
drain pending work. Mini also mistook a custom handler with a `main_task`
keyword for Python’s own handler and replaced it during the job. Both
restored the prior handler. The public brief leaves the caller unspecified.

At upstream’s 90% threshold, request 15 used 31,400 input tokens and
generated 1,368 tokens without returning a summary. Mini kept the history
and ran another command. Request 17 needed 33,299 input tokens and the
backend rejected it. The table counts all dispatches and sums 16 metered
responses, including the empty summary missing from that run’s ATIF.
Current traces preserve skipped summaries and identify explicit context
rejections as limit stops.

Replaying the original history through the upstream estimator puts the
70% trigger before request 9 instead of request 15. This leaves more room
for a summary, though a single long turn can still fill the window.

### Earlier compaction on the same task

We repeated only mini on async at 70%. It submitted and earned reward 1
in 380.4 s of agent time plus 20.1 s for verification. Its 21 requests
generated 30,448 tokens. A single 6,029-token response consumed much of
the reserve. The summary reached the length limit after 3,856 tokens,
partway through the final section. Upstream accepted the partial text.
The next prompt used 5,133 tokens. Mini then wrote a worker pool with
explicit cleanup waits and passed both exploratory checks as well.

Keep 70% for this profile as a working setting. Both attempts used seed
55702, but a directory timestamp differed in the first observation and
the actions diverged on request 2. This is evidence of a working recovery
path. It cannot isolate the threshold’s effect on the solution or establish
a reliable speed ranking. [Follow-up on truncated summaries](https://github.com/othercriteria/harness-lab/issues/557)

## Original 2.4.6 comparison

Glimmer solved both familiar Terminal-Bench 2.1 tasks with either harness.
Use mini as a cheap comparison on new text tasks, especially when Worker
spends time managing observations or preparing a handoff. Keep Worker for
assignments that need a reviewable account of the work. Both mini runs
finished with the submission marker alone.

| Task and seed | Runner | Requests | Output tokens | Agent | Verifier | Harbor trial | Client |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Coq, 54901 | mini | 8 | 1,949 | 19.1 s | 6.9 s | 33.2 s | 41.3 s |
| Coq, 54901 | Worker | 9 | 2,055 | 20.5 s | 6.8 s | 34.4 s | 40.7 s |
| Logs, 54902 | Worker | 11 | 3,725 | 33.8 s | 6.3 s | 48.8 s | 55.4 s |
| Logs, 54902 | mini | 8 | 2,925 | 28.0 s | 6.5 s | 43.5 s | 51.6 s |

The table follows execution order. Each attempt started a new backend and
warmed the prompt with one generated token. The client clock starts after
backend readiness and includes warmup, trial setup, grading and teardown.
The Harbor clock surrounds `trial.run()`. On Coq the small speed advantage
in the agent phase disappeared by client exit. One pair per task tells us
little about typical speed or reliability. Assume possible training exposure.

[Panel receipts](../../results/harbor-mini-549.json) include image and task
identities, model and draft revisions, the frozen adapter hashes and separate
reviews. The first launch stopped during warmup before any scored request.
The corrected launcher renders the same prompt before the task container
exists, with no execution method. All scored attempts used that correction.
The runner selector was consolidated after the panel and rehearsed again
with the CPU control.

### What the original scores miss

- **`prove-plus-comm`.** Both wrote proofs by induction using `plus_n_O`
  and `plus_n_Sm`. The [independent audit](check_proof.sh) checked the
  theorem type, kernel and assumptions on each submitted Coq object and on a
  clean rebuild from each source. All four checks passed. Worker cited the
  compile and assumptions checks accurately. Mini ran similar checks and
  submitted without a written report.
- **`log-summary-date-ranges`.** Mini's first listing produced 16,863
  characters. Its observation template omitted the middle 6,863. Both
  agents spotted that a warning could contain the word `ERROR` in its
  message. Mini printed counts from a separate grep beside the CSV.
  Worker cited an independent recount and a final structure check.
  We checked those observations and independently recounted the third
  field across all 164 files, using the specified reference date and
  filename dates. Both CSVs matched all 15 counts, header and row order.
  Neither Worker run needed a context reset. This panel exercised clipping,
  leaving long-context recovery an open comparison.

## Run the current comparison

Use the [Harbor setup](README.md#set-up-a-task-by-name) for
`prove-plus-comm` and `cancel-async-tasks`. Keep the Lab and Harbor
Python environments separate. With the setup variables still set, rehearse
mini on each task before committing GPU time. Use fresh trial names on repeat.

```sh
profile=muse-glimmer-15-int4-b13494-32k-high-dflash7
for task in prove-plus-comm cancel-async-tasks; do
  env -i PATH="$PATH" HOME="$HARBOR_SMOKE_ROOT/controller-home" \
    HARBOR_SMOKE_ROOT="$HARBOR_SMOKE_ROOT" HARBOR_TELEMETRY=0 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    "$HARBOR_SMOKE_ROOT/.venv/bin/python" "$example/trial.py" \
    "$task" mini-control "hx-$task-mini-control-01" \
    --profile "$profile" --prepared-images --task-timeout || break
done
```

Expect reward 0 on the unchanged workspace and no trial exception.
The script checks UID 10001 and hidden reference paths, times out a shell
with a child, verifies cleanup, clips a long result and submits. A second
script without valid tool calls must stop at `RepeatedFormatError` with no
commands executed. Inspect `agent/mini/outcome.json` and
`agent/mini/incomplete/outcome.json`. The ordinary Worker control still
checks transfer into the separate verifier.

In the [restoring launch](README.md#run-one-warm-attempt-per-task), replace
the final `prove-plus-comm worker` arguments with
`prove-plus-comm mini --profile "$profile" --seed 55701`. Use a new
label for each attempt. Substitute `worker` for the matched control and
use seed 55702 for the async pair. Only this text Glimmer profile is admitted
for mini. Observatory labels it **mini-SWE-agent (Lab)**. Inspect the
converted `agent/trajectory.json` and the original `agent/mini/native.json`.
Raw chat, timing, tool requests, pre-clipping outputs and completion status
are retained under `agent/mini/`.

## Harness boundary

To reproduce the original logs pair, use [the 2.4.6 checkout](https://github.com/othercriteria/harness-lab/tree/aff22b1/examples/harbor-terminus)
and its locked environment. Keep the two panels separate.

[The controller](harbor_mini.py) uses the same verified task container
as Worker. [The loop](mini_loop.py) runs upstream `DefaultAgent` with the
package's `mini.yaml` prompt, Bash schema, action parser, observation and
format repair templates. The prompt recommends reproducing an issue,
editing, testing edge cases and submitting via
`echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`. Upstream accepts a zero
exit with that marker on the first nonblank output line. Any remaining
lines are the submission. A missing submission remains an agent failure
even if the verifier awards credit.

The Lab supplies unattended execution, atomic trace publication, an owned
loopback transport with one HTTP attempt, no dollar budget, and unprivileged
Bash in a fresh shell per command. Files persist. The normal observation
template keeps 5,000 characters at each end for outputs of at least 10,000
characters. The outer shell supervisor stops a command above 128 KiB.
The Lab enforces 32,768 command bytes and a 30-second tool ceiling for mini.
Worker defaults to 10 seconds with extensions up to 120 seconds.

Both harnesses used a 32,768-token context, high reasoning effort, identical sampler
settings, a 900-second agent ceiling and a 256-request limit. Worker also
bounds tool calls at 256 and generated tokens at 196,608. Mini can issue
multiple commands per turn and has no additional cumulative token cap or
checkpoint recovery. The sampler receipts matched all scored requests and
warmups. The seed is a requested parameter, not a guarantee of replay.

## Why stop at mini?

A [later comparison](clients.md) runs all three other loops in separate
client containers. The constraints below explain that choice.

We inspected the [Harbor 0.30.0 adapters](https://pypi.org/project/harbor/0.30.0/)
before choosing the boundary. None of the following installed clients ran
in the panel.

- Harbor's installed mini, legacy OpenCode and OpenCode v2 run the model
  client inside the task. Our task cannot reach the controller's loopback
  endpoint. Even with preinstalled binaries and web search disabled, the
  provider configuration and file tools would live alongside untrusted
  commands. A controller-side OpenCode port would need to mediate every
  built-in file and shell operation, disable updates and web tools, and
  prove no local fallback for each CLI separately.
- Harbor's `dspy-rlm` bridges shell and file calls into the task but creates
  [DSPy's RLM](https://dspy.ai/current/api/modules/RLM/) in a controller
  executor thread, with a separate Deno-based Python sandbox. Its iteration
  and call limits alone do not establish that cancellation stops the
  interpreter and every nested or batched query. Before running it here,
  isolate that interpreter, serialize parent and child calls on the single
  GPU and account for all of them under one deadline and trace.
