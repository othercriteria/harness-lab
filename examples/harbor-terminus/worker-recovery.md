# What carries over when Worker gets another turn?

A long attempt can stall in three different ways. Worker can spend a whole reply thinking, repeat a passage inside that reply, or use several contexts to inspect the same material. We tried a separate response to each on the [Scheme interpreter task](scheme.md). The original success matters as much as the failures. Swift at 32K hit the reply limit and read the same sources repeatedly before passing all 63 programs.

## When a reply runs out of tokens

Worker used to show the model an empty response excerpt when the server returned only reasoning with `finish_reason=length`. Worker now reports how many tokens were used out of the requested allowance and that no action ran. It asks for one small action. The checkpoint path names only the allowed exits. A truncated tool call never runs, even if its arguments happen to parse. Ordinary malformed responses keep their own repair. The raw response stays in the outer trace. No private reasoning goes into this repair and there is no refund or extra retry.

## When reasoning repeats inside a reply

For Swift Inkling DSpark 7 on `b13171`, Harbor Worker now streams by default at 32K and 64K. Use `--no-worker-reasoning-loop` to reproduce blocking behavior. The [stock detector](reasoning-repetition.md#stock-dspark-7-on-b13171) interrupts on a qualifying repeat, keeps as much reasoning through one copy as fits and returns a warning. This treatment includes both inline and paragraph detection. The 8,192-byte floor and three-copy paragraph threshold are unchanged.

On the single-slot 64K server, three completed probes had matching usage and counter deltas of 96, 96 and 64 tokens. Between the second and third probes we forced a disconnect. Worker charged 67 of the 1,024 reserved tokens using the owned server’s counter between idle snapshots. Settlement took 128 ms. This is an upper bound without per-request usage. The next request succeeded.

Blocking and streaming rendered the same initial prompt and returned the same Bash proposal and reasoning in 50 tokens. Both historical loops fit through one copy, keeping 80,872 and 62,260 bytes with room for 25,231 and 30,804 reply tokens. A live replay of request 5 proposed a tool in 2,610 tokens without looping. A separate retry with the first saved prefix and a 2,048-token ceiling hit that ceiling. These probes executed no tools. All measurements concern this specific model, backend and workload.

We also replayed 214 completed replies in eight earlier blocking Swift DSpark 7 attempts from the sample below. Five of the six length stops without tools matched, three on SQLite recovery and two on Scheme. None of the 208 replies with a tool proposal matched. This small retrospective screen and the live cuts below support enabling recovery on these profiles. They do not establish a speedup or a higher success rate.

## When the next context starts with another survey

In the experiment, at a pressure reset with shared evidence, Worker compared the last context’s archived tool output to the context immediately before it. It fingerprints runs of eight lines spanning at least 128 bytes within a single output, keeping at most 32,768 distinct fingerprints. Overlapping matches count once per byte in each new output. The comparison excludes the model’s checkpoint prose. A changed or unavailable file snapshot breaks the streak.

After two consecutive comparisons each matched at least 8,192 bytes and half the new output, Worker reported the overlap once and suggested a small implementation step or a test that can distinguish two possibilities. Every read remained available. The three boundary snapshots can agree even if a file changed temporarily. A matching output can be worth reading again after a reset. We deliberately avoid treating inferred intent in a checkpoint as evidence that work has stalled.

Of 138 earlier local Harbor attempts with a valid reward and compatible Worker settings, 16 reached three resets. The rule would have spoken up in four, all on Scheme, including the 32K Swift success. The other 122 could never have triggered it. Thirteen older records lacked a profile name and were excluded. These counts measure reach on a convenience sample. The historical runs did not receive the new prompt.

## One more turn from the same history

Each pair starts from an archived request at seed 24022. We changed just the recovery material and gave both arms the same reply allowance. The saved-loop pair had 8,192 tokens per arm. The other four pairs had 4,096. All ten probes used blocking transport. We parsed the replies without executing any proposals. One sample per condition can identify different actions but cannot estimate how often the model would take them.

| History | Ordinary repair or reset | Experimental treatment |
| --- | --- | --- |
| Swift 64K after the first loop | Read examples, 66 tokens | Proposed writing the evaluator, 2,982 tokens |
| Swift 32K after a length stop | Length again | Length again |
| DaisyRose after a length stop | Length again | Length again |
| Swift 32K after reset three | Inspect the workspace and interpreter | Check for an existing evaluator and list tests |
| Varloop after reset three | List tests and read the first 80 interpreter lines | Same reads in a different order |

## Full attempts

Each fresh workspace used the [original preparation](scheme.md#reproduction), disposition checks and budgets. We fixed seed 24022 again. The two Swift attempts used streaming with prefix retention. All four had length-aware repair and the experimental survey cue. None was a continuation of a probe. Tool arguments already differed by the second tool call on Swift and Varloop and the fifth on DaisyRose. These runs cannot isolate a treatment effect.

| Worker | Agent | Verifier | Requests | Resets | Upstream result |
| --- | ---: | ---: | ---: | ---: | --- |
| Varloop 32K | 268.2 s | 11.1 s | 132 | 8 | No file, context exhausted |
| Swift 64K | 1,204.9 s | 101.5 s | 133 | 3 | Submitted, 63 of 63 passed |
| Swift 32K | 511.5 s | 10.9 s | 9 | 0 | No file, repeated format failure |
| DaisyRose 32K | 1,152.5 s | 10.3 s | 28 | 2 | No file, repeated format failure |

**Swift 64K** wrote its first evaluator on request 10. The detector interrupted requests 79 and 81. Neither executed a call. The next replies each proposed one command, first to print the global environment and then to inspect the opening definitions. Worker later repeated the first diagnostic before repairing the evaluator. Returning to tools can still mean revisiting an old idea.

| Cut | Reply cap | Charged | Prefix kept | Next reply |
| --- | ---: | ---: | ---: | ---: |
| 79 | 25,453 | 4,515 | 5,387 bytes | 107 tokens |
| 81 | 23,178 | 5,121 | 6,905 bytes | 85 tokens |

The 114,257 tokens in completed replies plus the 9,636 charged for interruptions used 123,893 of 131,072 tokens. Actual interrupted usage is unknown. Pre-dispatch accounting probes took 3.15 seconds in total, which excludes other streaming overhead. A full-cap debit on the first interruption would already have left less budget than the rest of this trajectory required. The cap minus the charge does **not** measure tokens saved.

Swift’s handoff cited a shell comparison of 32 public examples and a separate three-way calculator comparison. The first merged stderr with stdout and stripped trailing newlines. A separate offline replay using the same inputs confirmed equal stdout bytes, empty stderr and zero exits for all 32. The submission also passed the marked inner evaluator and mutable state probes. Like the reference, it lost the second expression in the same-line probe.

**Swift 32K** spent 501 seconds on three ordinary reasoning-only length stops, using 15,241, 15,190 and 15,139 tokens. Both repairs reported the correct limit. No exact loop triggered. The original blocking success and this failure rule out treating the recovery machinery as a guarantee.

**DaisyRose** hit the 2,048-token allowance twice on each of two checkpoint boundaries, including repairs. Both resets proceeded without summaries. It inspected the archived history, then used another 53,334 tokens in three reasoning-only length stops. A smaller thinking budget for a checkpoint or repair is a separate [adaptive effort question](https://github.com/othercriteria/harness-lab/issues/144).

**Varloop** retained all eight summaries. It received the survey cue on request 30 and immediately asked for the interpreter again. It made 122 Bash calls without writing the evaluator. Public source seen in earlier contexts accounted for 367,192 of 473,172 output bytes (78%), compared with 76% previously. This broader source-based measure uses the [original panel method](scheme.md#what-happened-at-32k). The cue itself compares adjacent contexts only.

## What to use

Keep the factual length repair and enable the qualified Swift streaming path. Leave the survey prompt out of normal runs. Neither saved history produced a concrete implementation step in response to it, and the only full attempt that triggered it still ran out of context. To locate the first matching boundary in a trusted local trace, run the following offline command. It checks observation hashes, prints counts and never executes the recorded commands.

```sh
python3 -S examples/harbor-terminus/replay_surveys.py "$trial/agent/worker"
```

The [receipt](../../results/harbor-worker-recovery.json) records the frozen design, profiles, calibration, probes and reviews. An initial launch lacked the controller environment and stopped before dispatch. We retained the completed probes and reused the prior pinned controller. Both service plans restored. To reproduce the full experimental treatment, including the survey cue, use commit `f30f67b` with the [Scheme setup](scheme.md#reproduction) and explicitly add `--worker-reasoning-loop` on Swift. The normal defaults above apply after the experiment.
