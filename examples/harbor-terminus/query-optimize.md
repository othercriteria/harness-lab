# Optimizing the WordNet query

The Worker gets an Open English WordNet database and a slow SQLite query. It must produce a single, comment-free statement in `/app/sol.sql`, preserve the ordered output and leave the database unchanged. The upstream verifier compares column names and rows against an optimized reference, checks the database hash and requires the submission’s median time to be at most 1.05 times the reference median. A separate check caps the SQL at 2,000 characters. The public brief specifies neither that length cap nor the relative time threshold. [Pinned upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/query-optimize)

## Local results

| Worker recipe | Agent time | Submitted query median | Reference median in the same trial | Exact ordered output | Upstream reward |
| --- | ---: | ---: | ---: | --- | ---: |
| Swift Inkling, DSpark 7 | 163.9 s | 0.936 s | 0.653 s | Passed | 0 |
| Qwen4 35B, low effort, MTP2 | 294.3 s | 0.827 s | 0.666 s | Passed | 0 |

At seed 23940 both Workers submitted a comment-free query, retained the original database and returned all 500 rows with the expected names and order. Both missed only the runtime test. Their median queries took 43% and 24% longer than their respective optimized references. Against the single 502-second starter measurement below, each was over 500 times faster. That last comparison uses separate runs and is approximate. [Panel receipt](../../results/harbor-query-optimize.json)

Both Workers replaced correlated subqueries with grouping and a window function. Both computed the winning synset across all words before applying the final limit. The blind control below demonstrates a faster approach on this database. It selects the 500 qualifying words first, then ranks synsets for those words. The agents also chose different ways to verify equality after a 120-second command timeout interrupted the original query. Swift independently computed the rows in Python. Qwen4 compared the complete outputs using a full copy with an added index to accelerate the starter, and checked a reduced copy without the added index. The verifier timed both submissions against the untouched database.

The frozen rule called for a second paired seed if reviewed acceptance differed, or materially different plans separated by at least 25% in runtime. Both attempts had the same acceptance outcome and the slower submitted query took 1.13 times as long as the faster one. This is one observation per recipe. The campaign brings the count to 20 model-tested tasks out of the 89 in the pinned Terminal-Bench 2.1 release, with 69 remaining. [Previous inventory](arc-merge.md)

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
