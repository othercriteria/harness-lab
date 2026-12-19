# What did the tests rule out?

A local Maintainer recommended accepting a correct change. It also credited a test with checking rounding. When we changed the code to round each duration before adding it, **every example and test the local models supplied still passed**.

## One real change, three fresh jobs

The [offline reader](../../examples/harbor-terminus/repeated-actions.md#how-many-calls-repeated) reports overlapping patterns. We wanted a count of repeated shell exchanges across one attempt, with each repeat counted once. The old reader supplied a useful comparison for everything that should stay the same. It could say nothing about the new count.

We used `apprentice-swift-32k-dspark7-v3` for all three jobs. The receiving Maintainer chose the scope, controlled dispatch and retained application authority. Each job saw a separate snapshot. The returning Maintainer got the planner's work through files.

| Job | Evidence and output | Dispatch |
| --- | --- | ---: |
| Plan | Read the request and two files, wrote a brief, stopping rule and six predictions. | 51.4 s |
| Implement | Received the brief and original request. Added a linear scan and one test. All 19 reader tests passed in isolation. | 55.4 s |
| Review | Compared old and new code, the test diff, predicted and observed results, suite outcome and handoff. Recommended acceptance. | 34.1 s |

Dispatch totaled 140.9 s including startup and cleanup. The plan and review checks validated format only. All three jobs finished cleanly. Across 12 completed shell exchanges we saw no exact repeats within a job. No reasoning interruption or context reset fired.

The receiver checked the patch and recorded acceptance before reading the review. The reviewer never saw the ten receiver cases or the independent decision. All six planner predictions and ten receiver cases matched. One planner explanation misnumbered the missing call between tools 1 and 3. Both display modes preserved every old field on those cases and six [archived reviews](swift-recovery.md). Grouping the old reader's events independently confirmed all six archive totals. The earlier solo streaming review had one adjacent repeat and six revisits. The seven calls took 0.224 s in the shell. That excludes time spent deciding to repeat them.

## Challenge the evidence

After both decisions we introduced eight mistakes one at a time in isolated copies of the scan. The table shows which checks failed as a result. The unmodified code passed every set.

| Deliberate mistake | Planner examples | Worker suite | Receiver examples | Landed suite |
| --- | :---: | :---: | :---: | :---: |
| Compare to the first occurrence | Yes | Yes | Yes | Yes |
| Drop intervening unsigned records | Yes | Yes | Yes | Yes |
| Ignore numbering gaps | Yes | Yes | Yes | Yes |
| Treat a Boolean as a duration | — | Yes | Yes | Yes |
| Match requests regardless of result | — | — | Yes | Yes |
| Stop scanning at the report limit | — | — | Yes | Yes |
| Discard a measured zero | — | — | Yes | Yes |
| Round each duration separately | — | — | Yes | Yes |

The four misses have different causes. The planner could change the output of a command but never did. Our own input format limited each example to 20 events, exactly the report limit. It allowed only 0, 1, 2 or missing seconds. Zero appeared on first calls where its timing never counted. The Worker could write arbitrary Python tests but chose 0.1, 0.2 and 0.3 seconds. These can detect a missing final rounding step while leaving premature rounding invisible. Two repeats of 0.0004 s distinguish the rules. Their combined time rounds to 0.001 s.

We kept the counting logic and strengthened the repository tests. Both old and new outputs also replayed consistently on the three new job traces. The receipt preserves the original advice, the independent decision, the substitutions and the tests that detected each one.

## Next decision

On the next bounded assignment, give the local Maintainer a chance to challenge one specific claim before sign-off. Ask which plausible wrong implementation could still pass and for one input that distinguishes it. Let the verifier run that input. Leave room to say the available interface cannot express the check. Here the receiver designed the stronger cases and still read the code. One sound recommendation and eight selected faults give us no estimate of review time saved or false acceptance rates.

[Plans, original patches, judgments and replay results](../../results/repeat-total-216.json) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
