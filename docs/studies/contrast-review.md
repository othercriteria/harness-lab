# Does a second implementation help a local reviewer?

**It changed the proposed repair more than the decision.** Both solo reviewers found a reason to send the Worker patch back. Both also ran an example that exposed another mistake and explicitly endorsed the wrong answer. With the two implementations side by side, both reviewers explained why that answer was wrong.

## The example they had already tried

The Lab [checks for test classes below a script entry point](../../tests/test_unittest_order.py). Running a file directly can exit before Python reaches those classes, even though discovery finds them. The check intentionally recognizes only the literal spelling `unittest.TestCase`. It reads syntax without resolving imports. Consider this source.

```python
import unittest
from unittest import TestCase
if __name__ == "__main__":
    unittest.main()
class T(TestCase):
    def test_x(self): pass
```

Should the checker report line 5? No. Even when a human can see where the name came from, bare `TestCase` is outside the check's scope. Both solo reviewers saw a bare name flagged and treated it as intended. They reported `foo.TestCase` instead. Fixing only the qualifier check would still leave the bare name in scope.

The second implementation came from a local Maintainer's scratch work while [designing acceptance examples](compare-first.md#pairing-examples). It rejected the bare name correctly, but it treated `foo.main()` as a unittest entry point. It also failed to skip modules defining an asynchronous `load_tests` function. The latter distinction emerged during review. It concerns the requested syntax check, irrespective of whether such a hook works with unittest.

## What the reviewers returned

We removed tests, attribution and unrelated imports. Each fresh Swift-Inkling reviewer got the contract and either one anonymous implementation or both. Solo reviewers looked for small violations. Paired reviewers looked for small disagreements and had to judge each side. They could request repair of both, accept both or express uncertainty. Each report could include four examples. We checked the source strings in isolation against both originals and the merged checker, then judged the expected answers against the contract.

| Review | Known defects supporting repair | Bare base reported | Asynchronous hook reported | Dispatch by seed |
| --- | --- | --- | --- | --- |
| Worker alone | 2 of 2 | 0 of 2 | Not applicable | 72.3 s, 73.4 s |
| Scratch alone | 2 of 2 | Not applicable | 2 of 2 | 47.2 s, 49.2 s |
| Both together | Both in 2 of 2 | 2 of 2 | 2 of 2 | 50.2 s, 43.2 s |

The predeclared criterion required a repair recommendation with one reproducible, correctly attributed example of the known defect per candidate. **Every review met that bar.** All 15 reported examples replayed with the stated outputs. We rejected the two Worker-only handoffs as complete guidance because they expressly endorsed the bare name. One even supplied a correct observation of the bare name alongside the mistaken interpretation. Retaining the example and the judgment separately lets a receiver use one while correcting the other.

The paired jobs used 8,767 generated tokens in total, against 15,001 for the Worker-only jobs. Both paired reviews finished in four model requests. The Worker-only reviews used seven and eight. The paired jobs cost 93.4 s from dispatch through cleanup, compared with 145.6 s for the Worker alone and 242.1 s for the four solo jobs together. These totals exclude producing the second implementation, reviewing the evidence and running independent checks.

## Could the reviewer say yes?

We added a separate control after seeing the first seed. The same merged implementation came first each time. We showed it alone, alongside the faulty Worker, then alongside a corrected scratch function. We had checked both intended good versions on the 24 earlier receiver examples and the asynchronous hook. Agreement on that set leaves room for a reviewer to find something new.

- **Merged alone.** The reviewer accepted it and submitted no counterexample. One reasoning-only response hit its 19,855 token limit after 78.0 s. The reviewer recovered and finished in 161.2 s.
- **Merged and Worker.** The reviewer accepted the merged version, requested repair of the Worker and supplied an exact bare-name example in 46.2 s. It did not mention the qualifier variant.
- **Merged and corrected scratch.** No verdict. The first response hit its 26,580 token limit after 119.8 s. The reviewer then observed agreement on 12 probes but reached the agent deadline during its fourth request without submitting a report. Dispatch took 215.3 s including setup and cleanup. We cannot infer an acceptance decision from the probes.

Both slow controls ran the blocking Delegate recipe. We replayed the [Harbor detector](../../examples/harbor-terminus/worker-recovery.md) offline. It flagged repetition at byte 19,361 of 80,791 in the solo review and at byte 20,089 of 86,176 in the two-correct-versions review. Those offsets do not tell us how much time an interruption would save or whether a retry would recover. [Follow-up #399](https://github.com/othercriteria/harness-lab/issues/399) tracks this separately.

## When to try this

If a second implementation already exists, ask the reviewer for a small disagreement and the rule that settles it. In this case the second function made an existing observation easier to interpret. The two reviewers working on the Worker alone had already thought to try the decisive input. For a compatibility change, the previous implementation is often available at little cost. State which behavior may change so that a deliberate difference is distinguishable from a regression.

We would not routinely commission a second solution on this evidence. These were retrospective reviews of one selected case with complementary defects. Comparing code also changed the wording of the review request. A missing disagreement cannot certify correctness, especially when the implementations share a mistaken assumption.

All jobs used `apprentice-swift-32k-dspark7-v2` with a 210 s task limit including a 10 s verification allowance and a 420 s dispatch limit. The two primary blocks used seeds 34216 and 34217. We reversed the order of the candidates with the seed, so these effects cannot be separated. The follow-up used seed 34218. Each job started afresh, had access only to its supplied functions and brief as task material, and could write only a review for delivery. The outer receiver knew the original defects. The package check verified report format only. No advisory report was applied.

[Exact packets, reports, isolated observations, costs and judgments](../../results/contrast-review-216.json) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)
