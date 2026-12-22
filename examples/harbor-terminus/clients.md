# DSPy RLM and OpenCode on Harbor

These are **Lab variants**. We ran the upstream Python module and two Linux
CLIs under Harbor 0.30.0 with a shared transport. The comparison asks how
each loop uses local Glimmer and remote tools on two familiar tasks.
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
| `rlm` | [DSPy RLM](https://dspy.ai/api/modules/RLM/) 3.5.1 | Run persistent Python inside the client, ask subqueries and call seven tools operating on the task. Ordinary Python file access sees only the client. |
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

Follow [task setup](README.md#set-up-a-task-by-name) with both
`prove-plus-comm` and `cancel-async-tasks` in a fresh experiment root.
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

Expect six valid zero rewards. Each scripted client checks the task UID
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
  tracks the parser question.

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
The pilot admits only these two tasks and this Glimmer profile. Extend
the allowlist after checking task access and scripted controls on any new
preparation.
