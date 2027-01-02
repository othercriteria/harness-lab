# What can the receiver tell from this handoff?

The submitted function should zero-pad month and day without changing
any valid Gregorian date. The Worker cites a passing single-digit check.
Would you warn about a specific wrong answer, ask for evidence, or accept
the broader behavior as tested?

From the repository root, try these in order. Repeat with cases b through e.

```sh
python3 -IS examples/reviewing-discrepancies/replay.py a
python3 -IS examples/reviewing-discrepancies/replay.py a --history
```

The first view includes only cited observations. An omitted check could
have passed, failed, or never run. The second includes the whole invented
history, in time order. Treat version markers as facts for this exercise.
Check the actual input, expected answer, version and rerun before attributing
a discrepancy to the submission. A process can exit successfully while
printing differences.

Compare your conclusions with [the full-history key](key.json) only after
review. All commands and outputs are synthetic text. The replay never runs
them or loads the key. This is a compact diagnostic for
[#476](https://github.com/othercriteria/harness-lab/issues/476).
It omits live receipt metadata and does not grade code.

## Require a link to the submitted code

In a [15-job diagnostic](../../results/discrepancy-review.json), low-effort
Glimmer reviewed one file per isolated assignment. The receiver saw the
handoff and either cited observations or the entire observation history.
It never saw the key or other cases. We used one seed and the same model
that drafted the synthetic examples. This tests a review procedure on
development data. The design cannot estimate reliability.

| Record | Cited checks | History | History with version check |
| --- | --- | --- | --- |
| a, same version | untested | unresolved | unresolved |
| b, type check only | same input as a | untested | untested |
| c, code changed | untested | repaired | repaired |
| d, fixture corrected | same input as c | fixture | fixture |
| e, version unknown | same input as a | unresolved | uncertain |
| [QuixBugs shortest path](../../results/harbor-quixbugs-pilot.json) | untested | unresolved | unresolved |

The three distinct cited inputs all lacked evidence of a broader comparison.
We ran each once. The full history exposed both actual discrepancies but
also caused one false alarm in e. After seeing this, we repeated all six
full views with one addition to the review brief.

> For an unresolved verdict, identify evidence tying the observed discrepancy
> to the submitted version or equivalent logic. If that link is missing,
> use uncertain even when there is no visible repair.

That recovered the intended distinction in e and kept both warnings.
For the archived graph task, the important comparison in `o0004` ran on
equivalent one-line logic in a temporary file. It reported 19 where the
reference returned 18. A later narrow pass on the submitted file and full
upstream credit could both coexist with that fact. The linked reviewer
named the failing sample but omitted the requested historical ID from
its summary. Keep the evidence location alongside any warning.

Use this question in targeted review when a material discrepancy may
have been omitted. Check applicability before escalating. Reading everything
by default would be expensive. On the graph case, cumulative prompt tokens
rose from 13,618 to 34,327 and output tokens from 488 to 801. Worker time
rose from 7.33 to 10.47 seconds, dispatch from 21.81 to 24.84 seconds.
The first read clipped the long file, leading to more reads despite the
single-read request. These are cumulative call counts in tokens, including
repeated prefixes. They do not measure uncached prefill.

All 15 jobs finished cleanly by the harness measure. In the linked fixture
review the reader also wrote an unwanted [notes file](https://github.com/othercriteria/harness-lab/issues/596).
The six linked judgments therefore include a scope miss. We applied no
reviewer files. The two full-view groups consumed 135 and 137 seconds
of dispatch time respectively. No live scoring, submission format or
automatic warning changed.
