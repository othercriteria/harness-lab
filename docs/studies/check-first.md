# What did a second test author catch?

A local Maintainer wrote acceptance tests before a Worker changed the checkpoint renderer. Its tests caught four more planted faults than the implementer's suite. **Both suites accepted a patch that changed existing output.** Comparing old and new output on the same inputs exposed the difference.

## Two small assignments

In the [previous exercise](prospective-maintainer.md), the local adviser's most useful contribution came during planning. This time we asked for executable checks. We chose a termination fix and a routine coverage assignment where the production code could stay as it was.

We froze the briefs, source, budgets, seeds, sound controls and fault substitutions before dispatch. Two Swift-Inkling jobs acting as Maintainer wrote tests against the base files. We saved both submissions before dispatching two fresh Workers. They saw the same production files and behavior requirements, with no access to the earlier tests or hidden controls. All four jobs used `apprentice-swift-32k-dspark7-v2`, completed cleanly within budget and had one attempt each. These were internal assignments with experimental admission and no blind reference.

| Assignment | Local Maintainer | Worker | Both caught | Only Maintainer | Only Worker | Neither |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Historical evidence, 12 faults | 9 in 60 s | 5 in 45 s | 5 | 4 | 0 | 3 |
| Review diff, 15 faults | 10 in 82 s | 8 in 60 s | 7 | 3 | 1 | 4 |

Times cover dispatch through cleanup, including discovery on the submitted tree. The receiver then ran the original test suites in isolation on a sound implementation and on each single faulty variant. All four suites passed their sound control. For evidence, the Worker also had to implement the change and had a 300 s allowance. The other jobs had 210 s each. One of the five Worker detections required the evaluator's 4 s timeout.

## Where the tests helped

[Historical evidence](../../harness_lab/evidence/citations.py) has a 4,096 byte limit after JSON escaping. The renderer halves text fields until the payload fits. Oversized fixed metadata can leave it spinning after the last text disappears. The Maintainer bounded this regression by counting serialization calls. It correctly predicted the one failing test on the base. The Worker's equivalent test hung on the base despite an explicit request to bound it. The Maintainer also caught reordered observations, stale message hashes and two clipping flag faults the Worker missed.

Both authors used repeated characters for long excerpts. Taking the first 384 characters instead of the last 384 therefore escaped detection. Both also missed the exact excerpt boundary and a character count substituted for a byte count.

[Review diffs](../../harness_lab/bounded_diff.py) cover a single span between distant edits. Both suites had 15 tests. The Maintainer alone caught a wrong starting offset, CRLF normalization and rejection at the exact input limit. The Worker alone checked the coordinate for a zero-length side, via a helper. Neither caught dropping distant edits, accepting invalid UTF-8, charging characters against the byte budget or skipping later files after one omission. We kept production behavior unchanged.

## What the receiver still had to do

The submitted renderer set clipping flags only when a field started nonempty. Historically, an aggregate pass marks every command and excerpt as clipped, including an empty command. A receiver-written comparison against the base stopped on the first mismatch. A diagnostic rerun found the same flag difference in 26 of 336 synthetic cases. The grid repeats some inputs, including empty histories. That ratio says nothing about the frequency in live jobs.

We kept the Worker's progress guard and restored flag compatibility. The reviewed renderer matched all 336 serialized outputs without changing inputs and rejected three impossible payloads. The [four citation tests](../../tests/test_citation_render.py) and [nine diff tests](../../tests/test_bounded_diff.py) caught all 27 planted faults **after** we used the misses to revise them. The new citation suite also rejects the original proposal.

The two extra jobs cost 142.5 s of dispatch. They supplied a reusable bound on the failing test and several useful fixtures. The receiver still designed the controls, found the actual compatibility defect and consolidated overlapping tests. We have no measure of reviewer time saved. For the next compatibility change, ask the local author to compare two versions on the same input and name the differences the brief allows. The receiver can check that rule before trusting any resulting failures.

[Plan, original submissions, checks, review and application records](../../results/check-first-216.json) · [Follow-up comparing two decoders](compare-first.md) · [Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
