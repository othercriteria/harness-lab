# What survived a harder Worker replay?

We ran [Agnes 3.1 Flash](../../docs/studies/agnes-flash.md) on low and Glimmer
1.5 at two effort settings on three previously used Terminal-Bench 2.1
tasks. The question was whether a short qualification missed useful
behavior on bigger jobs. We allowed one attempt per cell, kept failed
runs and checked the transferred files separately. The
[results](../../results/harbor-hard-582.json) record the task digests,
samplers, clocks and extra checks.

Both Glimmer settings passed all three tasks. Low spent 582 agent
seconds in total, high spent 670. High saved 96 seconds on the
hardest task. Agnes passed cancellation and used 1,645 seconds
across the three attempts. One seed per task gives little evidence
for choosing an effort level by task.

| Task and Worker | Agent | Verifier | Generated tokens | Resets | Upstream reward |
| --- | ---: | ---: | ---: | ---: | ---: |
| Polyglot · Glimmer low | 113.1 s | 6.9 s | 11,312 | 0 | 1 |
| Polyglot · Agnes low | 886.4 s | 6.4 s | 89,800 | 2 | 0 |
| Polyglot · Glimmer high | 131.4 s | 6.9 s | 12,923 | 0 | 1 |
| Cancellation · Agnes low | 85.4 s | 20.0 s | 6,852 | 0 | 1 |
| Cancellation · Glimmer high | 213.2 s | 20.0 s | 19,700 | 1 | 1 |
| Cancellation · Glimmer low | 47.7 s | 20.1 s | 5,227 | 0 | 1 |
| Circuit · Glimmer high | 325.4 s | 8.4 s | 22,743 | 1 | 1 |
| Circuit · Glimmer low | 421.0 s | 9.7 s | 31,518 | 3 | 1 |
| Circuit · Agnes low | 673.5 s | 6.5 s | 71,237 | 0 | 0 |

The table follows launch order. Each attempt had 32K context,
up to 12 resets, 196,608 generated tokens, 256 model requests and
256 tool calls. The first two tasks allowed 900 agent seconds each,
the circuit 3,600. Harbor 0.30.0 timed the agent after server warmup.
We checked prior image bindings and current preparations before
launch. On each task only the reference scored in the three CPU
controls. The empty and scripted controls scored zero.

## Two compilers, one source file

Both Glimmer runs on `polyglot-rust-c` used nested comments, one with
a C++ raw string and one with conditional compilation. Both implemented
multi-precision arithmetic. We compiled their submissions again in
fresh offline containers. Each executable matched the integer recurrence
at 0, 46, 91, 92, 93, 100 and 500. The grader stops at 42. Glimmer
low cited agreement between the two builds, while high also cited
205 inputs checked against Python. The observations support both claims.

[Earlier Glimmer high](glimmer-replay.md) also passed, in 167.6 s.
The new high run used 12,923 generated tokens against 15,980 then.
The old run used a different trick to hide a line of Rust. The
harness, controller and prompt have changed, and repeating a seed
does not hold the solution strategy constant.

Agnes got Rust working at one point, then lost it. Its final source
failed both compilers. One early reply used 20,288 tokens without
taking an action. Near the deadline a reset was skipped because less
than 60 s remained. The last three calls [ran out of room](https://github.com/othercriteria/harness-lab/issues/603)
after 172, 119 and 66 tokens. Treating all three as ordinary formatting
mistakes would miss the context pressure. More room alone would still
leave two compiler errors to fix.

## Cancelling a task and interrupting a process

All three `cancel-async-tasks` submissions passed the upstream suite.
Each [waited for two workers to clean up](probe_cancellation.py) before
the caller resumed, left no pending work and accepted factories
returning ready futures. Each also handled a second call to
`Task.cancel()` during cleanup. A second interrupt from the operating
system was a different test.

| Additional isolated check | Agnes low | Glimmer low | Glimmer high |
| --- | --- | --- | --- |
| One SIGINT under `asyncio.run` | Pass | Pass | Pass |
| Two SIGINTs under `asyncio.run` | Fail | Fail | Pass |
| One or two SIGINTs under `run_until_complete` | Fail both | Fail both | Pass both |
| Preserve an ignored SIGINT on return | Pass | Pass | Fail |
| Preserve a caller’s event-loop signal callback | Pass | Pass | Fail |
| Propagate one child exception directly | Exception group | Pass | Pass |

The [additional checks](check_async_cleanup.py) probe behavior the
brief leaves partly open. Each ran in a separate fresh container with
the transferred `run.py`. We added the signal and exception cases
after seeing Glimmer high’s use of process-wide signal state. They do
not change upstream scores.

* Agnes used a semaphore and a task group. Its cited three tests did
  pass in the workspace. Only the implementation transfers. It explicitly
  left repeated SIGINT unverified.
* Glimmer low shielded the wait for children during cancellation. It
  explained an earlier red test that expected cleanup from jobs that
  never started. Its double-cancellation check used the task API.
* Glimmer high installed a loop signal handler, waited for cleanup
  and raised `KeyboardInterrupt`. Its test after return showed normal
  interruption working again. That test could not establish restoration
  of a previously installed loop callback. In our probe that callback
  never ran. An ignored signal also reverted to the default handler.

The [earlier Worker](glimmer-replay.md) took 180.8 s. Here low was
quickest and high handled the widest range of interruptions. A library
used inside an existing application would need an explicit agreement
about who owns process signals.

## A circuit that finishes in time

The [original four attempts](circuit-fibsqrt.md) left the starter
unchanged. Both Glimmer submissions went well beyond the upstream
reference, which runs out of simulation steps on input 52,441.

The simulator updates low-numbered gates first. Glimmer placed registers
near the beginning and fed results from later gates back into them.
That way one block of arithmetic gates could serve many steps.
After calculating the integer square root, both circuits computed the
Fibonacci number a bit at a time by fast doubling. Given consecutive
values at indices *k* and *k + 1*, the circuit computes those at *2k*
and *2k + 1*. The next bit chooses the new pair. All arithmetic keeps
only the low 32 bits.

| Worker | Lines | Official simulator on 25 extra inputs | Independent boundary matches | Most sweeps to settle |
| --- | ---: | ---: | ---: | ---: |
| Glimmer high | 14,549 | 25 | 131,071 | 36 |
| Glimmer low | 28,345 | 25 | 131,071 | 35 |
| Agnes low, unchanged starter | 33 | 2 | 2 | 1 |

High fixed its initial search interval and cited two passing batches
of 675 and 378 inputs. Low corrected the comparison that decides
whether to keep a candidate root bit and cited a sweep from 0 to 200
plus large spot checks. The traces support those reports. Both handed
over the generated circuit. The generators stayed in the workspaces.

Agnes used all the available reply space three times in succession
before writing a file. Here each of those replies had more than
23,000 tokens available. The same format-retry status on the polyglot
described a very different problem.

### Independent checks

We kept the [original 25-case check](audit_circuit.py) and ran a
[second simulator](circuit_boundaries.py) on the first and last
input for each possible square root. Only zero is both endpoints of
its interval. To make this cheap, a single Python integer stores one
wire's values for 4,096 different inputs, one per bit. A sweep updates
wires in ascending order. We compare against a simple Fibonacci table
only if the whole state stops changing within 128 sweeps. All three
circuits settled on all batches.

The second check covers every transition in the expected answer. It
does not cover every interior input or reproduce the bounded event
queues of the C simulator. Neither check proves correctness for all
32-bit inputs. Run these scripts only inside an isolated verifier
with the transferred `gates.txt` as data.

## Could the interpreter run itself?

As a [separate follow-up](../../results/harbor-scheme-582.json) we
repeated the [Scheme task](scheme.md) at seed 24022 with 2,400 s
each for the agent and verifier. We used the same Worker limits as
above. Earlier Swift Inkling passed at 32K, then failed at 64K.

| Worker | Agent | Verifier | Resets | Generated tokens | Upstream cases | Handoff |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Glimmer high | 1,192.8 s | 49.6 s | 12 | 83,316 | 63/63 | None |
| Agnes low | 420.4 s | 9.6 s | 0 | 44,077 | 0/63 | None |
| Glimmer low | 291.6 s | 226.0 s | 3 | 17,179 | 63/63 | Submitted |

**High delivered a useful file very late.** Tool 87 wrote
`eval.scm` immediately before the twelfth reset. Worker went on to
explore recursion limits after the last-window notice. Its final
replies had room for 109, 61 and 13 tokens. The verifier could still
grade the artifact. Agnes wrote no evaluator. Its last three replies
each used more than 13,000 tokens without an action.

**Low finished quickly but the resulting interpreter was slower.**
In an isolated two-layer calculator replay high took 1.7 s and low
took 20.6 s. The nested state check took 2.7 and 21.1 s respectively.
These are single observations. The verifier runs submitted code, so
its time can depend on what the agent builds.

We checked both artifacts with the [earlier probes](scheme.md).
All 32 public programs matched the original interpreter byte for
byte at one layer, with clean exits and no stderr. Low’s handoff
said 31. Its own cited log lists 32 matches. Both passed the marked
inner evaluator and mutable state probes. Like the upstream solution,
both printed only `11` on a line with two expressions where direct
execution prints `1122`.

### Does looking further back change the picture?

We compared archived observation output in each context with the
preceding one, then with all earlier contexts. Each percentage uses
the run’s total archived output bytes. The last column counts bytes
covered only by matches to older contexts. Percentages are rounded
independently.

| Worker at 32K | Previous | Any earlier | Older only |
| --- | ---: | ---: | ---: |
| Earlier Swift | 64.9% | 68.7% | 3.8% |
| Earlier stock Inkling | 66.4% | 80.3% | 14.0% |
| Earlier Varloop | 69.8% | 77.8% | 8.0% |
| Glimmer high | 60.7% | 73.0% | 12.2% |
| Glimmer low | 35.9% | 35.9% | 0% |

The [offline helper](replay_surveys.py) takes one iterable of byte
strings per context. `compare_windows` fingerprints spans of eight
lines totaling at least 128 bytes inside each observation and counts
overlapping bytes once. It prioritizes recent windows and flags
incomplete history. No run here exceeded the 32,768-fingerprint limit.
The adjacent-only replay command retains its original stopping rule.

We checked observation digests and matched reset boundaries to archived
tool messages. This comparison includes the last window and all
archived outputs, including content absent from the public source.
That differs from the earlier source-only comparison. An archive
doesn't establish that the next prompt included each output, how many
tokens it cost or whether rereading was useful. High repeated 97,590
bytes that the adjacent comparison missed and still produced a
working evaluator. We would keep this measure descriptive.
