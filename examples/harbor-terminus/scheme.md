# Can an interpreter run itself?

See also [the Glimmer and Agnes replay](harder-worker.md#could-the-interpreter-run-itself) for current Worker behavior with a 12-reset allowance.

In [Terminal-Bench 2.1’s Scheme task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/schemelike-metacircular-eval), Worker gets a Python interpreter and 32 example programs. It must write `eval.scm` in that same small language. The first input line names a program. The remaining input belongs to that program. If the first line names `eval.scm` itself, the inner interpreter must consume the next path and run the program it names.

## Does more context help?

This is the [22nd task](batching-scheduler.md#two-successful-artifacts-two-different-handoffs) with model runs out of 89 in the pinned release. Each row is one warm Worker attempt at seed 24022. Stock and Swift use Inkling 2 Mini with DSpark 7 at medium effort. Varloop uses three passes with zero reasoning budget. DaisyRose uses medium effort and MTP depth two. We first ran the four 32K profiles. After seeing the context failures, we added a 64K comparison for the three Inkling variants. Within each pair we changed only the configured server and Worker context capacity. The hardware, task images, backend, weights, sampling, reasoning settings, generation allowance and reset limit stayed fixed. The same seed does not guarantee a shared trajectory.

| Worker | Context | Agent | Verifier | Requests | Resets | Generated tokens | Programs passed | Stop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Swift | 32K | 860.9 s | 100.9 s | 67 | 7 | 93,917 | 63 of 63 | Submitted |
| Stock | 32K | 548.9 s | 9.5 s | 78 | 8 | 53,205 | 0 · no file | Context |
| Varloop | 32K | 229.9 s | 9.6 s | 126 | 8 | 10,329 | 0 · no file | Context |
| DaisyRose | 32K | 1,099.3 s | 14.3 s | 13 | 0 | 78,967 | 0 · no file | Format |
| Stock | 64K | 1,528.9 s | 11.5 s | 41 | 2 | 131,072 | 4 of 63 | Generation |
| Varloop | 64K | 577.3 s | 11.4 s | 256 | 5 | 20,023 | 0 · no file | Requests |
| Swift | 64K | 1,290.5 s | 13.7 s | 67 | 2 | 131,072 | 2 of 63 | Generation |

Agent and verifier times exclude loading and warmup. An absent file still goes to the verifier and earns zero. The eight-reset limit, 256 requests, 256 tool calls and 131,072 generated tokens apply across the entire attempt. Each fresh context preserves the workspace. A checkpoint can carry a short summary into the next context.

### What happened at 32K

**Swift Inkling** first wrote the evaluator on request 38 after four resets. Including the write request, it had generated 63,556 tokens. It instrumented the interpreter for debugging, restored it and compared it with its backup. The handoff disclosed that an additional deeply recursive example failed under two layers. Swift’s shell check of all 32 public programs merged stderr into stdout and stripped trailing newlines. A separate replay on the pinned image with the same inputs confirmed byte-identical stdout, empty stderr and successful exits for all 32 at one layer.

**Stock Inkling and Varloop** exhausted all eight resets before producing a file. Stock kept six checkpoint summaries. Varloop kept all eight and used just 10,329 generated tokens. It continued inspecting source despite a zero reasoning budget. Neither reached a time or generation limit.

How much were they rereading? In each archived tool output, mark spans of eight consecutive lines totaling at least 128 bytes that also occur verbatim in a public source file and in an observation from a previous context. Count overlapping bytes once per output. These spans covered **77%** of stock’s output bytes and **76%** of Varloop’s, compared with **62%** for Swift. This measures exposure to the same material. It cannot tell us which reads were necessary after losing earlier text. A rule that stopped after several contexts of exploration would also have lost Swift’s success. [Resumption experiment](https://github.com/othercriteria/harness-lab/issues/310)

**DaisyRose** never reached a reset. Five reasoning-only responses consumed 77,302 of its 78,967 generated tokens. Each stopped at exactly the length requested. After three consecutive misses, Worker stopped with a format error. Its repair showed empty content and asked for a tool call, without explaining that generation had hit a limit. [Length-aware repair](https://github.com/othercriteria/harness-lab/issues/311)

### What changed at 64K

The first requests matched their 32K counterparts except for the available reply length. At 32K the prompt and safety margin left 28,044 tokens. At 64K Worker could ask for its full per-response cap of 32,768. That extra space can change how much time a single turn consumes as well as how long observations remain available.

**Stock** used two resets. One reasoning-only response consumed all 32,768 tokens in 405 seconds. Stock wrote its first implementation after 99,140 generated tokens, rewrote it twice, and ran out of generation budget. The calculator worked through one layer. Through two, the interpreter printed a procedure error and exited zero.

A small diagnostic explains much of the 4 of 63 result. In the procedure dispatcher, the local variable `car` hid the list primitive of the same name. The expression `(car proc)` tried to call the operator it was meant to inspect. In a separate copy we renamed only that binding and its references. The same verifier then passed **44 of 63** programs. The one-layer state probe recovered, but the two-layer calculator now printed nothing. This was a Maintainer experiment. The submitted file and its zero reward are unchanged.

**Varloop** traded one limit for another. At 64K it reached the cap of 256 requests with five resets and no evaluator. After the first reset, 467,222 of 504,009 observation bytes (93%) matched public source already seen in earlier contexts. Each of the five resets had retained a summary. The model was still timing direct execution of example programs on its last two tool calls.

**Swift** spent half its generation budget on two consecutive reasoning-only responses. Replaying the stock repetition detector offline flagged both, at 88,552 of 109,043 reasoning bytes and 69,800 of 92,498 bytes respectively. Swift used the blocking client. These are opportunities to [test interruption and recovery](https://github.com/othercriteria/harness-lab/issues/312), with no measured savings yet.

Swift independently made a similar `car` shadowing error. It caught and repaired it after the second reset. The one-layer calculator then worked, but the two-layer run exceeded the recursion limit. Swift had allocated a fresh environment for each top-level expression, so the next expression lost the previous definitions. Moving that allocation outside the loop in a separate diagnostic copy improved the result from **2 to 48 of 63**. The two-layer calculator still failed. Neither 64K implementation reached a handoff.

**Keep 32K as the starting point here.** Stock progressed further at 64K, but none of the three larger-window attempts passed. Stock’s main and draft layers fit entirely on the GPU at 64K with only 254 MiB free at the lowest one-second sample during agent execution, compared with 1,133 MiB at 32K. The corresponding 64K minima for Swift and Varloop were 1,824 and 1,914 MiB. These single attempts are enough to motivate a recovery experiment. They do not establish how often either window succeeds.

## Reading the score

Harbor transfers only `/app/eval.scm`. A separate offline verifier runs 32 public and 31 additional programs against its own interpreter and fixtures. For each program it compares stdout from direct execution with stdout through the submission. Five programs must also agree through a second evaluator layer. These comparisons form **one pytest test**. The upstream reward is 1 only when all 63 programs pass.

The comparison trims whitespace and drops a final line containing `True`. It checks for a timeout in the first evaluator layer but discards the inner run’s exit status and stderr. For the supplemental checks we instead required a zero exit, empty stderr and exact stdout within 60 seconds. We also read the source and the handoff. These checks leave the upstream score intact.

* **Calculator.** Run the brief’s addition directly, once through the evaluator, then through two layers. All three must print the same three lines, including the answer 15.
* **Marked inner evaluator.** Prepend a line printing `inner-active` and a newline to a renamed copy of the submission. Give that copy to the original as the program to interpret, followed by the calculator path and input. Expect the marker exactly once before the calculator output. This tests whether the contents of the inner source matter.
* **State.** Create two closures over different mutable counters. Alternate updates to the first, second and first with inputs 2, 5 and 7. Expect 12, 25 and 19, each on its own line, through both depths.
* **Same-line forms.** Put `(display 11) (display 22)` on one line followed by `(newline)` on the next. Direct execution prints `1122`. The supplied `fread` primitive consumes the whole balanced line but returns only its first expression. An evaluator relying on it can print `11` and silently lose the second expression.

The upstream reference, a sealed independent solution and 32K Swift passed all 63 programs, the calculator, the marker and the state checks. All three dropped the second expression in the same-line probe. The blind reviewer identified this reader limitation before receiving any feedback. They had access only to the brief, interpreter and public examples. Their implementation compiled expressions into closures, binding names to stable cells. On the isolated calculator replay, two layers took 0.67 seconds with that solution, 8.50 seconds with Swift and 12.88 seconds with the reference. A passing implementation can still have a very different cost of self-interpretation.

## Reproduction

Use the [Harbor setup](README.md#set-up-a-task-by-name) in a fresh bulk directory.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" schemelike-metacircular-eval
```

The reference, empty workspace and scripted transfer controls earned 1, 0 and 0. We matched the public interpreter and example file hashes to the pinned agent image. For each [warm attempt](README.md#run-one-warm-attempt-per-task), use a fresh session label and append `schemelike-metacircular-eval worker --profile PROFILE --seed 24022` to the `pair.py` invocation. Each attempt has separate 2,400-second agent and verifier limits. Size the outer lease to include loading and cleanup. The [panel receipt](../../results/harbor-scheme.json) records the profiles, image bindings, timings and reviews.
