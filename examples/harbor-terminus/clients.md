# DSPy RLM and OpenCode on Harbor

These are **Lab variants**. We ran the upstream Python module and two Linux
CLIs under Harbor 0.30.0 with a shared transport. The comparison asks how
each loop uses local Glimmer and remote tools on two familiar tasks
and a [fresh pMARS build](build-pmars.md).
OpenCode's normal editor, search tools and workspace integration are absent.

## What runs where

The Linux controller owns the local endpoint, container IDs and traces.
[Harbor's external agent](harbor_clients.py) starts a second disposable
container for the [client](clients/guest.py), separate from the task and
verifier. It has no host mounts, network route, Docker socket or provider
credentials. Its filesystem is read-only except for temporary storage.
It runs as UID 65534 with two CPUs, 3 GiB of memory and 128 process slots.

| Selector | Client | What the model can do |
| --- | --- | --- |
| `rlm` | [DSPy RLM](https://dspy.ai/api/modules/RLM/) 3.5.1 | Run persistent Python inside the client, ask subqueries and call six functions operating on the task. Ordinary Python file access sees only the client. |
| `oc1` | OpenCode 1.19.6 | Call `task_bash` through [MCP](https://opencode.ai/docs/mcp-servers/). |
| `oc2` | OpenCode 2.6.6 | Same tool, using the standalone CLI and its own prompt and history management. |

The [relay](clients/relay.py) accepts bounded JSON over standard I/O. It
serializes text completions and Bash calls. Only the controller contacts
the owned model server. Commands run as UID 10001 in the existing task
container, with the same descendant checks as pi. Neither a successful
client exit nor an assertion from the client determines the reward.
Harbor transfers only the task's selected artifacts to a separate verifier.

Harbor's installed OpenCodes would put the provider in the task. Instead,
the CLIs connect to an in-client loopback service. We disable built-ins by
permission, check the advertised tool schema and reframe whole replies as
stream events. This preserves the CLI parser but changes streaming latency.
Both use the same model for auxiliary calls. DSPy uses Chat Completions,
`max_iters=20`, `max_llm_calls=50`, a 10,000-character REPL observation
limit and `LocalInterpreter` **inside the client container only**. Harbor's
adapter uses a different interpreter and passes `max_iterations`, which
doesn't match this DSPy release. Never run the guest on the host.

## Rehearse on CPU

Follow [task setup](README.md#set-up-a-task-by-name) for each task
you want to run in a fresh experiment root. To rehearse just the new
source build, replace the two task names in the loop with `build-pmars`.
Keep its oracle, unchanged workspace and Worker controls. From the Lab dev
shell with npm and Docker on Linux x86-64, build the client image once.
The [builder](clients/stage.py) checks both npm archive digests before
extracting the binaries and installs hash-locked Python wheels in Docker.

```bash
(
  set -eu
  root="$HARBOR_SMOKE_ROOT"
  profile=muse-glimmer-15-int4-b13494-32k-high-dflash7
  python3 -BS "$example/clients/stage.py" "$root"
  mkdir -p "$root/controller-home"
  for task in prove-plus-comm cancel-async-tasks; do
    mkdir -p "$root/client-prompts/$task"
    for runner in rlm oc1 oc2; do
      trial="hx-$task-$runner-control-01"
      env -i PATH="$PATH" HOME="$root/controller-home" \
        HARBOR_SMOKE_ROOT="$root" HARBOR_TELEMETRY=0 \
        LITELLM_LOCAL_MODEL_COST_MAP=True \
        "$root/.venv/bin/python" "$example/trial.py" "$task" \
        "$runner-control" "$trial" --profile "$profile" \
        --prepared-images --task-timeout
      cp "$root/trials/$trial/agent/$runner/client-001.json" \
        "$root/client-prompts/$task/$runner.json"
    done
  done
)
```

Expect three valid zero rewards per task. Each scripted client checks the task UID
and hidden paths, then finishes without solving the task. Inspect
`agent/<runner>/boundary.json` for removal. The copy takes **only the first
request**, before any scripted response. Freeze it alongside the task,
client image ID, guest code, model and sampler. Rebuild the controls after
changes. On the reference workstation, follow the
[supervised GPU instructions](README.md#run-one-warm-attempt-per-task).
Use a fresh label and end the command, for example, with
`prove-plus-comm oc2 --profile muse-glimmer-15-int4-b13494-32k-high-dflash7 --seed 55701`.

One generated token warms the backend before agent timing. The client
starts inside the 900-second agent budget. All three share the 32,768-token
context, 256 model requests, 256 workspace commands and 30 seconds per
command. RLM requests up to 16,000 generated tokens at once and OpenCode
up to 16,384. The relay applies the registry sampler and seed.

Harbor Observatory shows a projection of the relay traffic. A model reply
and the resulting task command are separate steps. Count model calls using
`request-*.json`, not the number of timeline entries. Compare
`client-*.json` with the scored requests and `response-*.bin` files.
`client.log` contains up to 16 MiB of CLI events or DSPy's final prediction
and diagnostics. Local Python operations need not yield a workspace call.

## What happened on the two tasks

These are development runs on familiar Terminal-Bench 2.1 tasks. The
[receipts](../../results/harbor-clients-549.json) include the runner
revisions, task and image identities, sampling settings, token totals and
timings. The [mini and Worker comparison](mini.md) used the same Glimmer
profile, seeds, tasks and time budgets. The runs were separate, with
different prompts and tools. The seed does not pair individual decisions.

| Task | Client | Calls | Generated tokens | Agent | Verifier | Reward | How it ended |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Coq | DSPy RLM | 10 | 3,236 | 32.0 s | 6.7 s | 1 | Submitted |
| Coq | OpenCode 1 | 5 | 1,165 | 13.1 s | 6.9 s | 1 | Stopped normally |
| Coq | OpenCode 2 | 6 | 1,744 | 17.7 s | 6.8 s | 1 | Stopped normally |
| Async | OpenCode 2 | 43 | 42,621 | 458.8 s | 20.0 s | 1 | Stopped normally |
| Async | OpenCode 1 | 21 | 21,439 | 244.3 s | 20.1 s | 1 | Stopped normally |
| Async | DSPy RLM | 21 | 29,478 | 319.2 s | 7.8 s | 0 | Extracted answer, missing file |

**Coq.** The submitted objects and independent source rebuilds passed
[the kernel and assumptions checks](check_proof.sh). OpenCode 1 described
the last rewrite incorrectly. Both sides still have a successor. The
proof itself closes by reflexivity.

**Async cancellation.** Both OpenCodes ran five jobs with a peak of two.
With one SIGINT under `asyncio.run`, the two active jobs finished awaited
cleanup and the three queued jobs never started. Both restored the signal
handler. The verifier gave full credit. [Additional probes](check_async_cleanup.py)
found differences that matter when integrating either answer.

| Caller or interruption | Worker | mini 3.1 at 90% | OpenCode 1 | OpenCode 2 |
| --- | --- | --- | --- | --- |
| Cancel the parent twice during the same run | Passed | Passed | Passed | Passed |
| One SIGINT under `asyncio.run` | Passed | Passed | Passed | Passed |
| One SIGINT under bare `run_until_complete` | Incomplete | Passed | Incomplete | Passed |
| Second SIGINT during cleanup under `asyncio.run` | Incomplete | Passed | Passed | Timed out |
| Second SIGINT during cleanup under bare `run_until_complete` | Incomplete | Passed | Incomplete | Passed |

Each probe used a fresh, offline task container with a five-second timeout,
the exported `run.py` and the diagnostic script. “Incomplete” means the
probe did not observe all required cleanup before the caller returned.
The public brief leaves the caller unspecified. Repeated interruption is
a stress test. Mini's graded artifact survived its context overflow, so it
can be tested even though the agent never handed it off.

- **OpenCode 1** polled the entire original set with `FIRST_COMPLETED`.
  Once any task finished, it kept waking up. In one replay with two sleeps
  of 1 ms and 100 ms, the implementation called `asyncio.wait` 10,263 times.
  The signal tests it reported did run. Its line references were stale.
- **OpenCode 2** reported double SIGINT among successful checks without
  distinguishing callers. Its test exercised that case only with a bare
  loop. Under `asyncio.run` the second interrupt sent the runner into
  shutdown, where the submitted loop repeatedly awaited a cancelled waiter.
  A stack sample and two bounded replays caught the hang.
- **DSPy RLM** investigated cancellation in its Python 3.11 scratch process.
  Its four task commands listed the workspace and probed temporary files.
  On reaching 20 iterations, DSPy made a final extraction call that returned
  code for the user to install. No `/app/run.py` reached the verifier.
  This was a normal client return with no successful REPL submission.

All four scored CLI endings matched the corresponding native final text and
stop event. The current bridge takes that text directly from the CLI so
that a later background request cannot stand in for the final answer.
The CPU controls also exercise a pair of DSPy subqueries. None of this
measures the value of parallel inference on a single serialized endpoint.

## Does identifying the scratch interpreter help?

We froze a separate DSPy diagnostic with the same tasks, images, seeds and
budgets. A short addition to the interpreter instructions describes the
separate scratch process, remote tools and shared backend. The public
task instructions stayed fixed.

- **Coq** passed again, including both independent proof checks. DSPy
  read the remote file immediately and submitted in five calls, using
  1,627 generated tokens, 16.2 seconds of agent time and 6.8 seconds
  of verifier time.
- **Async** started by inspecting scratch Python again, then checked
  Python 3.13.7 in the task and ran cancellation experiments there.
  Request 14 mixed an unexpected native `write_file` recipient with a
  text plan and REPL code. The server rejected the generation with HTTP
  500 before DSPy could act on it. The verifier received no file and
  returned zero. Agent time was 260.5 seconds and verifier time was
  8.0 seconds. The 13 successful replies used 13,927 generated tokens.
  The server separately logged 8,009 evaluation tokens in 89.6 seconds
  on the rejected turn. [Issue #559](https://github.com/othercriteria/harness-lab/issues/559)
  has the [parser diagnosis](#why-a-python-function-became-a-message-recipient).

In Harbor Observatory, select `harbor-external-559-001` for the original
panel or `harbor-remote-rlm-559-002` for the diagnostic on the reference
host. A recorded DSPy prediction can end with `SUBMIT` or extraction at the
iteration limit. The viewer checks the final history event against the
returned solution. A missing or clipped prediction may leave this unknown.
A rejected request has no completed trajectory step. Inspect the trace
note and the saved response for that request.

**Next use.** OpenCode 1 is the cheaper additional comparator to try first
on a text task. Use OpenCode 2 when checkpoint behavior is the question.
The async runs contained two and four summary requests respectively.
Keep DSPy for tasks where persistent scratch computation or subqueries
might help. Neither task establishes an advantage from recursion. No
scored run demonstrated a need for the batched subqueries we rehearsed.
The clients also admit `build-pmars` with this Glimmer profile. Extend
the allowlist after checking task access and scripted controls on any new
preparation.

## Why a Python function became a message recipient

The [follow-up to #559](../../results/harbor-rlm-559.json) isolates three
different meanings of “tool”. The original chat request offered **no
native tools**. Glimmer's template listed `self`, `commentary` and `user`
as valid recipients. DSPy described `write_file` in its text instructions
as an additional tool. The generated message addressed `write_file`
directly while its body contained text for DSPy's Python interpreter.

To isolate the failure we loaded only the target GGUF vocabulary and
template and linked the pinned server's `libllama-common`. The
[template dispatcher](https://github.com/ggml-org/llama.cpp/blob/22089e2be17c78565b3a63f3d3a2285ff008f83e/common/chat.cpp#L1495-L1505)
selects the [Muse Spark parser](https://github.com/ggml-org/llama.cpp/blob/22089e2be17c78565b3a63f3d3a2285ff008f83e/common/parsers/muse-spark.cpp)
for this Glimmer 1.5 template because it has a commentary channel.
For each case we fed synthetic text through `common_chat_input_tokenize`
and `common_chat_session::finish` with automatic reasoning extraction.
The results were identical with and without a preceding reasoning message.

| Synthetic reply | No native tools | Native `write_file` declared |
| --- | --- | --- |
| Plan and code addressed to the user | Text | Text |
| Commentary followed by a reply to the user | Text | Text |
| Plan and code addressed to `write_file` | Rejected | Rejected |
| Native ATEM invocation of `write_file` | Rejected | One parsed call |

No probe executed a call. The parser enforced a real distinction. Relaxing
it could turn a malformed reply into an action. A scan of 141 local
Glimmer Harbor session logs through the second panel found one
`unparsed peg-native output` warning. This is a count of recorded
warnings across heterogeneous runs, not a per-request rate.

The current Lab client keeps the native tool list empty. Its action
signature asks for one text reply, shows how to call a Python function in
the code field and makes delivering files in the remote workspace explicit.
It replaces DSPy's generic capacity and batching claims with the limits of
the local text backend. The scored follow-up kept all seven workspace
functions, the scratch interpreter, 20 iterations, 50 subqueries and the
original outer budgets. The CPU
controls still require the real remote identity probe and both batched
subqueries to succeed.

For one inert retry, we appended a format reminder to the original
request 14. The backend returned a text plan and code with zero native
calls in 57.5 seconds (4,875 generated tokens). We never ran either the
rejected output or the retry. This is evidence for format recovery only.
There is no automatic retry. DSPy itself can already ask for another
format when it gets a normal response it cannot parse. Both async runs
below switched from XML to JSON on their second request. The earlier
HTTP 500 stopped at the relay before that could happen.

## Can the file pass when DSPy fails?

Yes. Both new async trials wrote working files. Both then ran out of context
while testing and refining them. Harbor scored the artifacts even though
neither run returned a final answer. In Harbor Observatory the corresponding
HTTP 400 responses now count as limit stops when the last request has a
matching backend context error. Other HTTP failures stay distinct.

| Task and seed | Requests | Metered output tokens | Agent | Verifier | Reward | End |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Coq 55701 | 5 | 1,542 | 16.8 s | 7.0 s | 1 | Submitted |
| Async 55702 | 16 | 38,679 | 508.1 s | 20.1 s | 1 | Prompt needed 35,112 tokens |
| Async 55703 | 19 | 34,142 | 399.4 s | 20.0 s | 1 | Prompt needed 33,810 tokens |

Both Coq checks passed. Both async files completed five jobs with a
concurrency limit of two and passed all five interruption probes above.
A separate diagnostic used two jobs. One waited until the other had
started, then raised a known exception. The sibling awaited cleanup in
a `finally` block. Both cleaned up. Seed 55702 raised `CancelledError`
despite documenting that it would propagate the original exception.
Seed 55703 propagated it. The task leaves child failures unspecified.
The discrepancy matters to a caller relying on that docstring.

## Keeping room for another action

The Lab client now uses DSPy's `history_processor` before each action.
Over 64 KiB of serialized history it discards the oldest whole entries
until at most 40 KiB remain, always keeping the newest entry. The gap
allows several turns to reuse a prefix between trims. The original task
and file tree remain Python variables. The REPL, remote files, counters,
deadlines and outer trace persist. There is no model-written summary.
Some discarded observations may need to be checked again.

These are byte thresholds for this 32K profile. A single large entry,
dense text or a separate subquery can still exceed context. Look for
`RLM history:` in the client log. A scripted test in the pinned image
removed the first three entries, reused a variable set on turn one and
submitted on turn ten. All ten actions appeared in the trajectory and
seven remained in the prediction's history.

DSPy's final extraction is a separate path. At 20 iterations it asks
for an answer from **all** actions, even those dropped from the working
history. This can still overflow. Seed 55702 used 13,381 prompt tokens
for its last action and 24,050 for extraction. The latter returned an
answer and did no further workspace work.

To measure the space saved without comparing two different solutions,
we put each omitted user, assistant and REPL output triplet back in
iteration order in the recorded XML action requests. We checked the
retained suffix and recounted with the same template and vocabulary.
The counts on the actual requests matched the server. For seed 55702
the last action would have used 29,296 prompt tokens with full history.
That request would still have fit. Recounting cannot tell us what the
model would have done with those extra tokens.

Seed 55703 gives a stronger example. Its submission request used 16,784
prompt tokens. Restoring the ten omitted entries gives **33,348 tokens**,
already over capacity before generation. This file survived the five
interruption probes. The final answer correctly described a child failure
as an `ExceptionGroup` after sibling cleanup.

| Windowed async | Calls | Generated tokens | Agent | Verifier | Reward | End |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 55702 | 22 | 30,202 | 351.8 s | 20.0 s | 1 | Extracted after 20 iterations |
| 55703 | 20 | 35,709 | 455.4 s | 20.1 s | 1 | Submitted on iteration 19 |

Compare `harbor-rlm-559-003` and `harbor-rlm-window-559-004` in Harbor
Observatory. Both seeds diverged at request three, before any history
trim. These runs demonstrate that the window can make room for a
submission. They cannot establish an improvement in pass rate or speed.

### Caller behavior beyond the grader

Run each [diagnostic](check_async_cleanup.py) in a fresh offline task
container with the selected file. The three new modes probe claims
outside the benchmark. `child-error` looks for the **original** exception,
so a documented group also exits nonzero. `ignore` and `loop` check
whether a normal return preserves an ignored SIGINT and a previously
registered event-loop callback, respectively.

| Async file | Child failure seen by caller | Ignored SIGINT preserved | Loop callback fired |
| --- | --- | --- | --- |
| Original history 55702 | Unexpected cancellation | Yes | Yes |
| Original history 55703 | Original exception | Yes | Yes |
| Windowed 55702 | Original exception | No | No |
| Windowed 55703 | Documented exception group | Yes | Yes |

Windowed 55702 passed all five interruption probes too. Its extracted
answer claimed to restore the previous handler. The two caller tests
show why that claim needs qualification.

### Tool availability after the trials

Windowed 55703 tried `apply_patch` and received exit 127. It recovered by
rewriting the file. Neither of the original two images contains the `patch` executable.
All scored DSPy runs above offered seven functions. The current client
offers six and the CPU control checks their external commands in the
actual task. Regenerate the first request before warming a new run.

We repeated all six CPU controls after removing the function. Each
finished cleanly with the expected zero reward. The first scored use of
the six-function prompt was on [a different task](build-pmars.md).
