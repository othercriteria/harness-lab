# Which job actually ran the tests?

Glimmer read a log showing a Python import failure. It noticed the file had the wrong SHA-256 digest and still recommended reporting that the run failed. We gave it the same files with a short receiver-written key. This time it set the failure aside and asked what test count and outcome the pinned result recorded.

That changed a real decision. The mismatched log came from an earlier command. The target invocation **passed all four tests**. Both commands piped output through `tail` and returned zero.

[Issue #455](https://github.com/othercriteria/harness-lab/issues/455) · [Replay on CPU](../../examples/maintainer-decisions/README.md#audit-the-evidence-behind-a-review) · [Reports and decisions](../../results/evidence-references-455.json) · [Original records](../../results/maintainer-requests-453.json)

## Give the reviewer a reference

The [static reviewer](static-review.md) already saw a digest for each file. We kept those and added short keys to the brief. The receiver computed the relationships before dispatch. Glimmer had to cite at least one key and explain what followed from it.

- `Q` and `R` compare the supplied request and result with the historical subject’s pins. Each can match, differ or be absent.
- `I` identifies a projection containing only the command and return code. `O` covers stdout and stderr. The receiver rebuilt each excerpt from pinned original bytes and compared the serialized excerpt with the supplied file. The reviewer saw only approved files.
- `D` records what the receiver supplied or declined in response to a previous review. The receiver checked the previous job, package, snapshot, artifact, advice and exact change in files. Sending a request record can leave the question unanswered. A decline says nothing about whether a check passed.
- On the source question, `C` and `H` identify the pinned caller and helper.

## What changed

We compared ten packet pairs. Seven controls came from [the earlier static runs](../../results/static-review-410.json). Three new pairs tested a swapped log, excerpts without originals, and a return supplying just the request. The pairs held the files, Glimmer recipe, seed, Worker runtime and 105 s ceiling fixed. The new contract changed the brief and added a citations list. Returns replayed the original questions, independently of the new first reads.

| Evidence | Without the key | With the first key |
| --- | --- | --- |
| Passing invocation | Credited the passes but said an excerpt matched the original digest | Correctly separated the two |
| Failing invocation | Found the import error | Same |
| Two missing outputs | Withheld both judgments and asked for stronger evidence than existed | Asked for the recorded results, but overlooked one command link |
| Caller supplied | Traced the caller but called the request declined | Traced it and acknowledged receipt |
| Output withheld by decision | Left the claim unresolved | Same |
| Original request and result supplied on return | Credited the recorded passes | Attributed them to the requesting reviewer |
| Swapped log | Attributed the wrong failure | Asked for the right result |
| Excerpts alone | Reasonably asked for linkage | Asked again despite the intended link |
| Only the request supplied | Understood the partial answer | Kept the finding unknown but confused jobs and called it declined |

The two mistakes that motivated the exercise disappeared from the reports. Two new errors had the same cause. The key said the receiver supplied files **for** a review job. Glimmer took that job to be the one that produced the files. A correct citation can accompany a false attribution.

## Cost and audit

| Total across ten packets | Without key | First key |
| --- | ---: | ---: |
| Initial prompt tokens | 46,712 | 48,049 |
| File reads | 34 | 17 |
| Actual prefill tokens across all calls | 70,964 | 64,076 |
| Generated tokens | 14,927 | 12,835 |
| Ready-model task time | 168.3 s | 146.1 s |
| Dispatch time | 315.4 s | 292.5 s |
| Reports accepted on substance | 7 | 6 |

Some files were already in the initial context. A shorter investigation can also miss evidence. These are selected development cases, mostly about two commands, at one seed per pair. The historical controls ran separately. Neither timing nor acceptance establishes a general improvement.

The main saving for the receiver is a narrower audit. Across the ten cases, the replay accounts for 18 original file slots, 12 projections, two source pins and four returns. For the swapped log, reading `R` suffices to rule out using that file. For a partial return the receiver can see the exact addition and the earlier question together. This works even for reports written without the key. Someone still has to inspect the test summary or trace the caller, decide if a missing fact matters, and check the recommendation. We measured no human review time.

## Spell out which job the evidence belongs to

After seeing the excerpt and return failures, we repeated six selected cases with one change. The brief named the source job and tool together and explicitly tied the projections to the request and result pins in `case.json`. The source files, citations and checks stayed the same.

The excerpt reviewer now cited just `I` and `O`, credited the four named passes and limited the claim to those fields. On full disclosure the reviewer credited the right invocation without claiming to know the tested artifact version. On partial disclosure it correctly bound the command and left the outcome unknown, though it echoed the ambiguous phrase “for a different job.” The swapped log still prompted a request for the right result.

With the two outputs missing, one reviewer asked for the right invocation’s full output and separate process status, more than we kept. The other recognized that the outcome was unknown but selected `contradicted` and asked nothing. It cited filenames instead of keys. The [replay](../../examples/maintainer-decisions/references.py) flags those names as invalid. All 19 new jobs finished cleanly and passed the JSON structure check. Of the 16 reports that required citations, 15 used only known keys.

The longer explanation cost another 78 initial tokens per job. On these **six selected cases**, the receiver accepted five reports without references, two with the first key and five with explicit scope. The last six were a diagnostic follow-up selected after observing mistakes. Acceptance means the outer reviewer would use the report with the caveats in the receipt. It grants no application authority.

**What to reuse.** Show the receiver’s comparison even when the model never sees it. Name the historical source and requesting review separately. For a live reviewer, supply a scoped link when attribution matters, check citation membership before relying on it and inspect what the model says follows. We would keep these links local to the packet for now. Neither trial justifies requiring every assignment to carry a new evidence format.

## Can a reviewer correct a rejected citation?

In [#458](https://github.com/othercriteria/harness-lab/issues/458) we restricted `citations` to the public keys in each packet with [`item_enum`](../delegate-preparation.md#give-worker-a-checkable-json-deliverable). The write check and isolated Verifier both rejected the old three filenames. Both also rejected `D`, a valid key on the return but absent from the first packet. Substituting just `I` and `Q` passed both checks while leaving the incorrect `contradicted` judgment intact.

We repeated two scoped reviews with the same snapshots, briefs, recipe, seed and budgets. Glimmer used valid keys on its first write in each. Without the output it chose `unknown` and requested the pinned result. With the original request and result supplied it credited all four passes. The second packet still answers the historical question. We gave neither reviewer the old draft.

To exercise correction separately, we asked Glimmer to try the historical draft first. The harness rejected the batch before execution with `citations[0] must be one of Q, R, I`. Glimmer kept trying to satisfy the first-call instruction. Three rejections ended the run without a file. We clarified that one rejection fulfilled that instruction. This time Glimmer replaced the filenames with `I`, `Q` and `R`, changed the finding to `unknown` and requested the missing evidence.

These [four diagnostic runs](../../results/public-list-458.json) show that a correction turn can work. They give no estimate of spontaneous recovery or of how often a valid citation supports a sound conclusion.
