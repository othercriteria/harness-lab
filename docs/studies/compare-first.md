# Can a local Maintainer specify a compatibility check?

**Yes, on this change.** Before seeing an implementation, a local Maintainer supplied two inputs that exposed a regression in the incoming patch. The Worker had passed all seven of its tests. The local comparison also had its own failure mode, which mattered when evaluating a repair.

## One input with two problems

The [tool argument decoder](../../harness_lab/tools/arguments.py) already rejected literal `Infinity`. It accepted `1e999` because Python's JSON decoder converted it to an infinite float. We wanted to reject newly detected overflow while preserving the exact class and message of every existing error. This was a decoder contract change. We did not establish that any particular tool would have executed with an infinite argument.

| Input | Original decoder | Worker proposal | Reviewed change |
| --- | --- | --- | --- |
| `1e999` | Positive infinity | Overflow error | Overflow error |
| `{"a": 1e999, "a": 2}` | Duplicate field | Overflow error | Duplicate field |
| `1e999 garbage` | Extra data at column 7 | Overflow error | Extra data at column 7 |

The two lower rows were in the local author's suite. The Worker tested duplicate keys and overflow separately. Its new float hook raised during parsing, before either the duplicate check or the trailing data check could run.

## Separate the examples from the judgment

The receiver supplied a function interface and the requested behavior. The local author wrote a function selecting raw strings and a second function deciding whether an observed transition was allowed. It chose 31 inputs. Its rule compared prior errors exactly, inspected successful values for nonfinite floats and checked types, key order and signed zeros on successes that should stay unchanged.

We sealed this submission before dispatching a fresh Worker. The receiver ran each decoder in its own sandbox. Another sandbox ran the author's rule on paired observations, without revision names. The receiver independently compared serialized results, allowing only successful decodes containing infinity to become the specified error. Both approaches used the same underlying observations.

- **Input selection.** The local samples exposed 10 of 12 faulty variants reachable through strings, counting the unchanged base as one. They missed rejection of the largest finite float and sorting object keys. The author's multi-key example was already sorted.
- **Judgment.** The rule agreed with the receiver on every original string transition, including both missed faults once we supplied the right inputs. The 24 preselected receiver strings overlapped the local set on eight inputs. Neither judge rejected the sound control.
- **Scope.** A thirteenth fault affected only `bytearray`. The receiver had limited the author to strings. We checked 12 binary inputs independently. The initial proposal reproduced one preselected failure mechanism, so it adds a real instance of the failure, not a new class of fault.

## Commissioning a repair

After scoring the original submissions, we gave a fresh local adviser the submitted patch, handoff, test result and just the two discrepancies from the local comparison. It correctly diagnosed premature rejection and proposed checking the decoded tree recursively. A new Worker applied that advice and added tests. The repair passed every original comparison.

Then we varied nesting depth. Three observations mattered.

1. With 508 nested arrays, the local comparison raised `RecursionError` on both the repaired and expected outcomes. Treating this as evidence against the candidate would have been a false accusation.
2. A separate probe decoded arrays without sending the resulting trees through the comparison. It inspected the leaf iteratively. The repair itself failed starting at 997 levels on this runtime. The base still accepted the finite example at 1,004 levels, the deepest we tried in this sweep. Exact thresholds depend on the runtime and call stack.
3. Discovery ran nine repair tests. Running the file as a script ran seven. The Worker had appended two tests below `unittest.main()`, as in the [split assignment](sequential-assignments.md).

The receiver kept the float hook, recorded overflow during parsing and deferred the error until decoding succeeded. This avoids traversing the tree again. The [five reviewed tests](../../tests/test_tool_arguments.py) ran through both entry points. They caught the original proposal, the repair and all 13 known faults after revision. These are regression tests informed by the faults.

## What did this buy?

| Fresh Swift-Inkling job | Dispatch through cleanup |
| --- | ---: |
| Design comparison | 65.2 s |
| Implement | 35.3 s |
| Advise on discrepancies | 31.3 s |
| Repair | 32.3 s |

This internal exercise used `apprentice-swift-32k-dspark7-v2` with experimental admission and no blind reference. All four jobs completed cleanly. The first two were planned in advance. The last two were an exploratory extension. The receiver selected the contract, froze controls, approved the repair request and retained application authority.

The local comparison would have prevented accepting the first patch on the strength of its tests. The receiver had independently anticipated the failure, so we cannot claim a new discovery or a saving in review time. The next useful question is whether a small set of local examples suffices when the receiver has **not** already specified a detailed comparison rule. Keep the checker outcome separate from the candidate outcome, and retain the actual input and both observations when a check fails.

[Briefs, samples, comparison rule, controls, sealed submissions and application](../../results/compare-first-216.json) · [Previous tests-first exercise](check-first.md) · [Local Maintainer investigation](https://github.com/othercriteria/harness-lab/issues/216)

## Six examples for Observatory

We tried a less prescriptive request. A binary file in a delegated patch made Observatory abandon compaction of neighboring text. We asked for compact text alongside binary notices, keeping the stored patch and the conservative fallback for incomplete or unrecognized input.

This time the local Maintainer could choose up to six examples and specify the exact display and label for each. We ran its generator against the original code in isolation and saved the resulting data before dispatching a separate Worker. Both used the same Swift-Inkling recipe as the decoder study under experimental admission. The author cost 84.0 s of dispatch and the implementer 48.8 s. Both completed cleanly.

**The useful idea was to reuse an existing answer.** Compact a text patch alone with the old code. Prefix the input and expected output with the same binary notice. The notice should survive verbatim, and the text should compact exactly as before. The author also surfaced a judgment call. Does the notice itself make the view mixed? Before seeing the patch, the receiver chose the author's proposed interpretation. The UI says “Compact and recorded hunks,” so only text hunks count.

| Check | Base | Submitted | Reviewed |
| --- | ---: | ---: | ---: |
| Local examples, two affected and four unchanged | 4/6 | 6/6 | 6/6 |
| Receiver examples, shared budget and malformed input | 5/6 | 4/6 | 6/6 |

The positive examples exposed the original problem and made the desired change easy to inspect. The author's negative examples used plain text. None tested a malformed binary notice. The submitted pattern accepted almost anything in braces, including empty metadata and a negative file size. The receiver limited recognition to the producer's quoted name and flat metadata format, and replaced the Worker's abbreviated test hashes with real notices from the producer.

Both implementations gave identical displays on 16 complete archived delegated previews with binary notices. Three became compact, ten mixed and three stayed recorded. Total displayed size fell from 312,765 to 223,624 bytes. Every notice and its position relative to file headers survived. This private sample established usefulness on actual records. It missed both parser defects.

The receiver avoided writing a second compactor. Reviewing the six predictions still took judgment, and the receiver supplied six further checks. A useful next request would ask for one near miss for each proposed change, such as a valid notice with one field damaged. There is no evidence yet of a net saving in review time.

[Original examples, receiver additions, reviewed application and replay totals](../../results/mixed-preview-216.json) · [Inspect a review diff](../delegation-artifacts.md#reviewing-separated-edits-in-observatory)

## Pairing examples

Three Worker submissions appended test classes below `unittest.main()`. Discovery found the new tests. Running the file as a script missed them. We asked a local Maintainer to design up to five pairs for a [static check](../../tests/test_unittest_order.py). Each pair needed a source file that should trigger a diagnostic and a nearby one that should stay quiet.

We sealed the examples before dispatching the Worker. The receiver reviewed the patch and recorded a repair decision before seeing the pairs or their author's handoff. Both jobs used Swift-Inkling under the same experimental admission as the Observatory exercise. The author took 52.8 s and the implementer 45.8 s from dispatch through cleanup.

**The quiet cases helped, but the decision stayed the same.** The positive halves detected three of eight preselected faulty behaviors. Adding the quiet halves raised that to six. They caught an ignored custom suite, a helper mistaken for a test and an overly broad inheritance check. The pairs still missed a checker that reports only the first late class and one that treats calls with arguments such as `exit=False` as conventional exits. The receiver's 21 cases caught all eight by design. We did not compare the pairs with ten independently chosen examples.

The Worker passed its six tests and all ten local examples. Its mistake was narrower than our planted inheritance fault. The local author had contrasted `class C(unittest.TestCase)` with `class C(Base)`. The Worker correctly ignored `Base` but flagged anything named `TestCase`. The receiver's `class C(TestCase)` exposed that error. Three later checks confirmed it for differently qualified names, including `u.TestCase` despite the Worker's claim about aliases.

The author had also tried its examples against a temporary checker in the sandbox. After the decision, we extracted that function and replayed it in isolation. **Each implementation understood a distinction the other missed.** For a late test class, only the literal pair in the first row should trigger our diagnostic.

| Guard call | Class base | Author's scratch check | Worker | Reviewed |
| --- | --- | --- | --- | --- |
| `unittest.main()` | `unittest.TestCase` | Flag | Flag | Flag |
| `unittest.main()` | `TestCase` | Quiet | Flag | Quiet |
| `other.main()` | `unittest.TestCase` | Flag | Quiet | Quiet |

Neither local function could stand in for the receiver. In the [follow-up review](contrast-review.md), we gave local reviewers the two implementations and asked for small inputs that made them disagree. The receiver judged the expected result from the contract.

We added the check to the Lab's portable suite. The initial audit found 25 conventional guards in 88 test files and no violations, so the suite scans the whole flat `tests/test_*.py` set without needing Git history. The check found all three original omissions when supplied their source. It only parses the files. It skips custom `load_tests` suites and makes no attempt to resolve imports or establish that arbitrary script and discovery runs agree.

[Paired examples, original submissions, scratch replay, fault controls and receiving decision](../../results/paired-order-216.json) · [Issue #394](https://github.com/othercriteria/harness-lab/issues/394)
