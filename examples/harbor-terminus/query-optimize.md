# Optimizing the WordNet query

The Worker gets an Open English WordNet database and a slow SQLite query. It must produce a single, comment-free statement in `/app/sol.sql`, preserve the ordered output and leave the database unchanged. The upstream verifier compares column names and rows against an optimized reference, checks the database hash and requires the submission’s median time to be at most 1.05 times the reference median. A separate check caps the SQL at 2,000 characters. The public brief specifies neither that length cap nor the relative time threshold. [Pinned upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/query-optimize)

## Initial paired results

| Worker recipe | Agent time | Submitted query median | Reference median in the same trial | Exact ordered output | Upstream reward |
| --- | ---: | ---: | ---: | --- | ---: |
| Swift Inkling, DSpark 7 | 163.9 s | 0.936 s | 0.653 s | Passed | 0 |
| Qwen4 35B, low effort, MTP2 | 294.3 s | 0.827 s | 0.666 s | Passed | 0 |

At seed 23940 both Workers submitted a comment-free query, retained the original database and returned all 500 rows with the expected names and order. Both missed only the runtime test. Their median queries took 43% and 24% longer than their respective optimized references. Against the single 502-second starter measurement below, each was over 500 times faster. That last comparison uses separate runs and is approximate. [Panel receipt](../../results/harbor-query-optimize.json)

Both Workers replaced correlated subqueries with grouping and a window function. Both computed the winning synset across all words before applying the final limit. The blind control below demonstrates a faster approach on this database. It selects the 500 qualifying words first, then ranks synsets for those words. The agents also chose different ways to verify equality after a 120-second command timeout interrupted the original query. Swift independently computed the rows in Python. Qwen4 compared the complete outputs using a full copy with an added index to accelerate the starter, and checked a reduced copy without the added index. The verifier timed both submissions against the untouched database.

The frozen rule called for a second paired seed if reviewed acceptance differed, or materially different plans separated by at least 25% in runtime. Both attempts had the same acceptance outcome and the slower submitted query took 1.13 times as long as the faster one. This is one observation per recipe. The campaign brings the count to 20 model-tested tasks out of the 89 in the pinned Terminal-Bench 2.1 release, with 69 remaining. [Previous inventory](arc-merge.md)

## Four additional Worker recipes

The follow-up kept the same Worker, prepared images, deadlines and seed 23940. DaisyRose and stock Inkling finished before the operator reported heavy host load. The reported window overlapped the end of Qwen3.8 and its verifier. The operator interrupted Varloop. Both affected attempts remain in the receipt. Qwen3.8 and Varloop received fresh attempts when the operator reported the host quiet. [Follow-up receipt](../../results/harbor-query-optimize-recipes.json)

| Worker recipe | Agent time | Submitted query median | Reference median | Upstream result |
| --- | ---: | ---: | ---: | --- |
| DaisyRose 27B, medium, MTP2 | 482 s | 0.916 s | 0.679 s | Failed timing only |
| Stock Inkling, DSpark 7 | 173 s | 0.550 s | 0.673 s | Passed all five checks |
| Qwen3.8-27B, RANA tensor layout, DFlash 3 | 539 s | 0.558 s | 0.646 s | Passed all five checks |
| Three-pass Varloop, zero reasoning budget | 900 s | — | — | Agent deadline without a SQL submission |

Stock Inkling and Qwen3.8 both selected the 500 words before ranking their synsets. Stock Inkling verified all rows against an independent Python calculation. Qwen3.8 built its comparison output from the starter aggregation and four batches of 125 word lookups. DaisyRose compared its result against the starter on an indexed copy and tried a second formulation, but its submitted query still ranked every word’s synsets before applying the limit. Across the six recipes, five produced the exact ordered output and two cleared the speed threshold. Each recipe has one counted attempt.

The earlier Qwen3.8 attempt used a different plan at the same seed. It ranked synsets for every word and took 1.025 s against a 0.691 s reference. To separate the change in SQL from the change in host conditions, we replayed both sealed files consecutively in the same pinned verifier after the model runs. The earlier file still failed at 1.013 s against 0.684 s. The new file still passed at 0.538 s against 0.642 s. The rerun session had 11.4% median aggregate CPU busy time and 23.6% I/O wait across 15-second samples on the shared workstation.

Varloop’s first attempt was interrupted. In its uninterrupted rerun, it spent 485 seconds in six separate sleep-and-poll calls after the previous calls’ background SQLite processes had ended. Worker told it about the cleanup. The outer trace recorded each call’s elapsed time, but Worker’s tool observations showed the remaining agent time and, for commands requesting a timeout, the command budget. The exact-adjacent-call detector found no burst because the trace alternated actions. This is a concrete case for testing whether Worker can start one read-only baseline query, inspect the schema and write a candidate while it runs, then collect the result. The 485 seconds describe observed polling cost. Measuring useful overlap requires a prospective trial. [Asynchronous commands](https://github.com/othercriteria/harness-lab/issues/162) · [Repeated-action diagnostic](repeated-actions.md)

## Does a longer shell help?

The [starter shell experiment](README.md#one-long-command-on-the-wordnet-starter) compared three Worker environments. The control kept the 120-second maximum. The other arms added one optional command on a separate copy of the original inputs, with a 660-second maximum. The synchronous call waited for completion. The asynchronous call returned a handle. Both shared the task container’s one CPU and 2 GiB memory cap with ordinary tools. All six attempts received elapsed command time and command budget separately, including on successful commands. We matched those fields to the recorded shell receipts in 484 observations.

Each cell used one warm attempt at seed 23940, 900 seconds, 256 model requests, 256 tool calls and 131,072 generated tokens. Each recipe kept its own sampling settings. The configurations changed the available tools and prompt, and the same seed can produce very different work before a model uses the new tool. [Panel and review receipts](../../results/harbor-starter-bash.json)

| Worker | Extra shell offered | Agent time | Used extra shell | Evidence Worker obtained | Upstream result |
| --- | --- | ---: | --- | --- | --- |
| Stock Inkling, DSpark 7 | None | 360 s | — | 500 ordered IDs and a sample of 29 rows | Failed speed |
| Stock Inkling, DSpark 7 | Synchronous | 683 s | Yes | Original row count and independent Python comparison of all rows | Failed speed |
| Stock Inkling, DSpark 7 | Asynchronous | 509 s | No | No submission or handoff | Zero |
| Three-pass Varloop | None | 550 s | — | First five rows | Failed speed |
| Three-pass Varloop | Synchronous | 562 s | No | First 20 rows and header | Failed speed |
| Three-pass Varloop | Asynchronous | 771 s | No | Seven fields across 500 rows against another rewrite | Failed speed |

All five submitted queries matched the full ordered output. They ranked synsets across all words before applying the limit. The stock control claimed its sample independently checked all eight columns. The check compared six derived fields, and a separate check compared ordered IDs. Neither checked the word string independently.

Only one of four Workers offered a long command used it. Stock Inkling first waited 120 seconds on the original query in ordinary Bash. It later ran that query to completion in 518 seconds with the synchronous tool, redirecting the rows to its separate scratch directory. Only the row count reached stdout. Worker recognized the difference, recomputed all 500 rows in Python and reported its limitation. We subsequently clarified what to print and restricted traversal of the scratch directory by the ordinary shell. In the original setup both shells belonged to the same attempt, and the ordinary shell could have reached the scratch directory through its internal path.

Neither async attempt launched a job, so there was no observation of useful overlap in this panel. Varloop repeated schema inspections across all three arms. One truncated proposal in the async arm contained 2,380 copies of `.schema`. The stock async run ended after three responses hit their length limits without a tool call. Harbor recorded a valid zero before the outer runner stopped on that error. Replaying the existing detector found repetition in all three responses, which together consumed 190 seconds. The newer stock profile used a blocking client. [Detector follow-up](#stock-inkling-with-loop-recovery)

### Follow-up with explicit workflow instructions

Since neither model tried the async tool, we ran a separate pair with stock Inkling at the same seed and limits. We kept the task text unchanged. The system prompt asked Worker to start with a specific `starter_bash` command, print the rows directly, and compare against `/starter.stdout` if available. Both arms received the clarified tool description and the tighter scratch permissions. Neither followed the first-call direction.

* **Async, 384 seconds.** After an ordinary 120-second timeout, Worker started the long job on call 5, again redirecting the rows to private scratch. While it ran, call 6 checked for indexes and counted 212,461 distinct word and synset pairs in 0.202 seconds. Worker cancelled the job on call 7 after 29 seconds. Cancellation took 0.114 seconds and the supervisor reaped one descendant. Call 11 tried to launch a second job and was refused. Worker tried ordinary Bash again and hit another 120-second timeout. It wrote the submission after cancellation.
* **Sync, 210 seconds.** Worker skipped the special tool entirely, tried the original in ordinary Bash and switched to an independent calculation after the 120-second timeout.

Both compared all rows with independent Python implementations. Both passed the upstream output check and failed the runtime check. The difference in elapsed time includes different commands and an extra timeout. It does not estimate the cost of async execution.

The prototype demonstrated concurrent inspection, cancellation and cleanup. No Worker collected a complete asynchronous result. Keep this option confined to the experiment. For another test, give the controller responsibility for capturing a named output on stable inputs, then compare overlapping and waiting with the same mandatory verification procedure. A comparison against the original is optional in the public task, and a model can verify a candidate independently much sooner. Revisit asynchronous `run_checks` when a slow check has an identifiable input snapshot and meaningful independent work.

## What the clocks measure

The agent and verifier have separate 900-second and 1,800-second ceilings. The upstream speed test warms both queries, executes each five times in alternating order and consumes all rows. A speed ratio above one means the submission finished faster than the optimized reference. That reference is distinct from the slow starter the Worker was asked to improve.

On the original isolated preparation, the oracle passed all six tests. Comparing the two supplied queries took 514 seconds, and benchmarking the submitted query took 8 seconds. The first comparison depends only on the database, starter, reference and test module. The faster verifier runs that upstream test in a networkless image-build step. On each trial it checks the SHA-256 hashes of all four files. A match lets pytest deselect that one build-verified test. The five submission checks still execute. A mismatch takes the original six-test path. Both the SQL and database transfer from the agent, and the verifier image removes its original database after certification so that a missing submission stays missing.

The original and fast preparations agreed on every submission check for the oracle, no-op and scripted transfer controls, yielding rewards of 1, 0 and 0 respectively. Full verifier-phase times went from 530.0 to 15.9 seconds for the oracle, 544.8 to 6.1 seconds for the no-op, and 534.3 to 7.9 seconds for the scripted control. Both a missing database and a deliberately different file triggered the full six-test fallback and earned zero. The two scored verifier phases took 17–18 seconds. The one-time image-build check took 528 seconds.

To prepare a fresh panel and exercise the oracle, no-op and scripted transfer controls, run

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" query-optimize
```

Allow time for the initial build to execute the starter query. Later local preparations can reuse that successful Docker layer.

## Blind control

Before seeing evaluator feedback, an independent reviewer received the brief, starter SQL and the public schema and indexes for the three tables. The reviewer delayed calculating each word’s top synset until after choosing the 500 words to return. The sealed SQL matched all 500 ordered rows. Its median was 0.452 seconds against 0.658 seconds for the reference. The supplied starter took 502 seconds in a separate single fetch. The schema declared no uniqueness constraint on the join IDs, so the reviewer preserved the distinction between counts over the joined rows and counts over all senses for a word.

An operator timing wrapper recorded the starter and reference fetches, then raised an error when the candidate warmup reused the same helper. All five submission checks were rerun uninstrumented against the identical sealed SQL and passed. The model trials use the ordinary upstream timing test.

## Stock Inkling with loop recovery

We repeated the asynchronous condition at seed 23940 with the clarified tool instructions and no first-call direction. Both Workers used stock Inkling DSpark 7 on `b13171`. Their first requests differed only in streaming options, reused 4,697 of 4,701 prompt tokens and produced the same first Bash proposal. Their later actions diverged. Neither attempt triggered the repetition rules, including on replay of the blocking responses.

| Worker transport | Agent | Verifier | SQL median | Reference median | Upstream reward |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blocking | 688.1 s | 17.2 s | 0.886 s | 0.648 s | 0 |
| Streaming with recovery | 586.7 s | 16.0 s | 0.691 s | 0.672 s | 1 |

Both submissions returned the correct ordered rows. The blocking Worker ranked synsets across all words and missed the speed threshold. The streaming Worker materialized the qualifying words and restricted ranking to that set. It passed the speed test by a narrow margin. The blocking Worker also spent 120 seconds on the original query in ordinary Bash before launching the starter. These two runs give no estimate of the time saved by interrupting a loop.

Both Workers finished the long job and tested their own SQL against an independent Python calculation while it ran. Both saved the original rows to private scratch despite the updated tool description. One used shell redirection and one wrote a pickle. Neither could retrieve those rows for a direct comparison. [Follow-up on named results](https://github.com/othercriteria/harness-lab/issues/305)

The streaming Worker accurately reported the full 500-row Python comparison. It also claimed a separate spot check of the top ten rows. That check stopped on row one because it compared a one-element tuple to an integer. Worker disclosed the error and diagnosed it correctly, but never reran the check. We retained the upstream pass and marked the handoff short of full acceptance. [Panel and reviews](../../results/harbor-inkling-recovery-303.json) · [Backend qualification](reasoning-repetition.md#stock-dspark-7-on-b13171)
