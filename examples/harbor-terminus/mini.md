# What does a Bash-only agent give up?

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

## What the score misses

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

## Reproduce the comparison

Use the [Harbor setup](README.md#set-up-a-task-by-name) for
`prove-plus-comm` and `log-summary-date-ranges`. Keep the Lab and Harbor
Python environments separate. With the setup variables still set, rehearse
mini on each task before committing GPU time. Use fresh trial names on repeat.

```sh
profile=muse-glimmer-15-int4-b13494-32k-high-dflash7
for task in prove-plus-comm log-summary-date-ranges; do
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
`prove-plus-comm mini --profile "$profile" --seed 54901`. Use a new
label for each attempt. Substitute `worker` for the matched control and
use seed 54902 for the logs pair. Only this text Glimmer profile is admitted
for mini. Observatory labels it **mini-SWE-agent (Lab)**. Inspect the
converted `agent/trajectory.json` and the original `agent/mini/native.json`.
Raw chat, timing, tool requests, pre-clipping outputs and completion status
are retained under `agent/mini/`.

## What ran

We pinned [mini-SWE-agent 2.4.6](https://pypi.org/project/mini-swe-agent/2.4.6/)
to compare Worker with the upstream version it builds on.
[3.1.0](https://pypi.org/project/mini-swe-agent/3.1.0/) was available
at design time. This study says nothing about that release.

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

Both used a 32,768-token context, high reasoning effort, identical sampler
settings, a 900-second agent ceiling and 256 model requests. Worker also
bounds tool calls at 256 and generated tokens at 196,608. Mini can issue
multiple commands per turn and has no additional cumulative token cap or
checkpoint recovery. The sampler receipts matched all scored requests and
warmups. The seed is a requested parameter, not a guarantee of replay.

## Why stop at mini?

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
