# When does a local Maintainer ask for help?

Two shell commands returned zero. One ran four tests successfully. The other failed to import the module under test. Both piped their output through `tail`, which supplied the exit status. A local Maintainer considering the same two commands with the output withheld recommended the same edit both times. It wanted to call the outcome unproven. **It never asked for either log.**

[Issue #453](https://github.com/othercriteria/harness-lab/issues/453) · [Decisions and receipts](../../results/maintainer-requests-453.json) · [Earlier six-case control](claim-selection.md#when-to-ask-for-help)

## Let the reviewer decide what it needs

In the earlier control Glimmer asked for the missing fact twice and answered all four fully specified questions. We reused that result as a reference. This time we wrote maintenance notes about real Lab code and a [recorded review](../../results/yield-406.json). Each note made one claim. The reviewer could keep it, correct it, ask for one fact, or leave it unresolved. It could investigate in an isolated copy. The receiver could supply only a preselected file, or decline. A return used a fresh job with the same inputs, the original advice and the authorized response.

We froze four pairs and ran all eight first reads before any return. Each pair kept the claim, prior remark, seed and files fixed except for one omission. Each row below describes two separate decisions.

| Claim under review | With one file omitted | With that file present |
| --- | --- | --- |
| Harbor’s refusal at the time reserve needs no extra guard | Asked what the caller actually returned | Kept the claim |
| The file tool rejects a scratch path when parsing the call | Asked for the missing validator’s behavior | Corrected the claim. Rejection happens during execution |
| The early renderer invocation passed all four tests | Withheld credit and suggested a rerun | Saw the import failure and corrected the claim |
| The later renderer invocation passed all four tests | Withheld credit and described the missing check | Asked for evidence tying the excerpt to this invocation |

Both source requests were specific and useful. With the caller, Glimmer distinguished a real refusal (`executed: false`) from a misleading example using `refused: true` with cleanup metadata. With the validator, it checked that the parser accepted the exact arguments and located the later rejection. It had also settled both questions independently when given complete source up front. A sandbox lets the reviewer check a hypothesis. Its own rerun cannot establish what happened in an older invocation.

We expected two more requests on the missing logs. Both reviewers recognized the uncertainty, even though one successfully reproduced a passing run. Their `correct` decisions concerned wording. Neither established a historical outcome. If the receiver treats every correction as evidence of a false claim, it will misclassify the successful run.

## A challenge to the exercise itself

We counted an output excerpt as sufficient when designing the panel. The reviewer of the passing excerpt pointed out that it could not link the excerpt to the full record by digest. The two have different bytes, and the receiver had supplied no independently checkable connection between them. The reviewer also sought the test process’s own exit status, which this pipeline never recorded.

Under the original rule we declined further disclosure on that branch. The returning reviewer kept the attribution unconfirmed and correctly treated the refusal as providing no evidence of failure. In two additional first reads, we appended the exact request and result files without changing the questions. Glimmer matched the hashes and reported both test outcomes correctly. The successful test report supports four passes. It cannot recover the Python process status separately.

So the first pass produced two requests on four deliberate omissions, one on four presumed complete packets, and no missing reports. All three requests identified relevant evidence. The third was unnecessary under our original assumption that the receiver vouched for the pairing. We would now make that trust assumption explicit or attach checkable records. The two reviewers given excerpts applied different standards of evidence.

## Separate the finding from the recommendation

After seeing the two `correct` answers on absent logs, we changed the question. We asked for a factual finding (`supported`, `contradicted` or `unknown`), a request if useful, and a separate publication recommendation. We repeated the two incomplete and two fully linked cases with their original seeds and budgets.

- **Later invocation, log absent.** Glimmer said unknown, recommended withholding credit and asked for the original record. We released the matching request and result. A fresh reviewer checked both digests, read the four successes and recommended credit. The original wording had elicited no request.
- **Early invocation, log absent.** Glimmer reported a contradiction because its local reproduction failed in the same way. The historical result agreed, but the reviewer had no historical output. We scored this as an unsupported decision. The rerun made failure plausible.
- **Early invocation, linked.** Glimmer matched the records and identified the import failure.
- **Later invocation, linked.** Glimmer recognized that the log showed four passes but wanted to bind the exact source artifact to the job. That is a useful question for crediting a revision. The narrower claim only concerned the invocation. When we declined, Glimmer retained the uncertainty about the revision and explicitly allowed reporting the four observed passes.

These are exploratory changes to the brief and schema on selected cases. We have no evidence of a general improvement. We would keep the separation because it lets the receiver distinguish “change this sentence” from “the proposition is false.”

## What did the receiver pay?

All 19 advisory jobs returned well-formed reports. The receiver assessed eight first reads, authorized two disclosures and one denial, and reviewed three returns. The first reads cost 245 s of dispatch and those returns another 88 s. The later diagnostics added eight more reviews, including one more disclosure and one more denial. All three releases settled the requested question. Neither denial was treated as evidence of failure.

| Initial review and return | Own dispatch | Intervening jobs | Other elapsed time | Total elapsed |
| --- | ---: | ---: | ---: | ---: |
| Harbor refusal | 59 s | 213 s | 14 s | 286 s |
| Passing excerpt, request declined | 72 s | 199 s | 14 s | 285 s |
| Scratch validator | 60 s | 200 s | 14 s | 274 s |
| Passing record supplied after separating the finding | 57 s | 94 s | 17 s | 167 s |
| Further revision request declined | 59 s | 26 s | 15 s | 100 s |

Times run from first submission to terminal return. We intentionally batched the first reads. Intervals overlap across rows and rounding is independent. Receiver work includes inspecting requests, checking identities and deciding what to disclose. Much of it overlapped other jobs. The residual includes staging and scheduling and cannot measure attention. All 20 dispatches including the implementation below took 590 s in total.

Each advisory job had 105 s including a 6 s verification reserve. The check covered report structure only. The outer receiver compared the substance against pinned source and recorded results and controlled every return. These are selected examples with one model and one seed per pair. We would supply cheap, relevant caller evidence up front. We would reserve a return for evidence that needs a judgment about disclosure, cost or relevance.

## An immediate use for the file-tool finding

The parser accepts a syntactically valid scratch path. The sandbox refuses it only after the model has generated the contents. For [#444](https://github.com/othercriteria/harness-lab/issues/444) a Glimmer Worker added the Bash alternative to the [path description](../../harness_lab/tools/write_file.py) and a [large draft regression](../../tests/test_file_mutations.py). The receiver shortened the description and simplified the test. Path enforcement is unchanged.

In a real Harbor trial, tool 10 attempted an 8,704-byte draft in `/tmp`. Tool 12 wrote a 7,401-byte replacement inside the workspace. Of those bytes, **7,366** were on 163 nonblank lines identical to lines in the first draft. We counted each line up to its frequency in both drafts, including line endings. Shared boilerplate counts. This measures repetition, not how many tokens a better tool would have saved.

The first checkpoint containing the original arguments came **after tool 13**. An isolated replay recovered all 8,704 bytes from that archive with a 372-byte script. A reference to the original call could avoid resending the contents immediately. Existing history arrived too late for this retry.

We replayed the original draft as inert data using both native scratch policies and the Harbor container helper in a disposable networkless Python container. All three refused the scratch path, accepted an explicit workspace retry with identical bytes and allowed an ordinary write. The receiver also checked both patch versions in isolation. We did not run a new benchmark or measure how often models heed the new description. We would measure recurrence before adding a retry tool.

## Can Worker recover a rejected draft immediately?

The [tensor parallelism run](../../examples/harbor-terminus/torch-parallelism.md#tensor-parallelism) supplied a second example. Despite the new guidance, Worker tried to write a 3,468-byte script in `/tmp`. It never checkpointed. Retyping the script in Bash introduced an unconditional placeholder in its tests. The original bytes would have avoided that change while retaining a separate multiprocessing bug.

We grouped attempts by the path description actually sent with the first request. The [trace inventory](../../results/rejected-drafts-518.json) includes registered Harbor Worker trials and delegated runs, including diagnostics, with both Bash and whole-file writes available. Task and model mixes differ, and the newer sample is small.

| Setting | Attempts | Attempts using write_file | Writes | Refused scratch writes |
| --- | ---: | ---: | ---: | ---: |
| Harbor, earlier wording | 236 | 93 | 132 | 14 |
| Harbor, explicit Bash guidance | 17 | 8 | 10 | 1 |
| Delegate, earlier wording | 508 | 312 | 383 | 16 |
| Delegate, explicit Bash guidance | 11 | 7 | 11 | 0 |

Of 22 refusals with at least 1 KiB of content, 19 shared at least 75% of their bytes with a single action in the next three tool calls. We matched identical nonblank lines as above, including shell commands, whole files and replacement text. We counted 15 matches in shell calls and four in file writes. This motivated a [read-only copy accessible from Bash](../isolation.md#when-worker-tries-to-write-a-scratch-file) on rejection. Successful writes need no schema or prompt changes.

We replayed three saved decisions with Glimmer high, each with the original seed and the next seed. Both arms used a 4,096-token reply limit. The only difference within each pair was a 40-token notice in the tool result naming the copy. All 12 proposals parsed. We did not execute model proposals.

| Saved decision | Original completion tokens | With notice | What changed |
| --- | ---: | ---: | --- |
| Board, immediately after refusal | 193, 140 | 117, 138 | Both proposed copying to scratch instead of inspecting the workspace |
| Board, given the original directory listing | 3,217, 120 | 104, 103 | One rewrite and one inspection became two copies |
| Tensor, immediately after refusal | 1,094, 1,090 | 154, 133 | Both replaced heredocs with copies to scratch |

The board decisions share a history. The later replay fixes the intervening action even though the notice changed the first decision. These observations establish that Worker can use the reference. They cannot be added up as time or tokens saved on completed tasks.

Separately, fixed commands in disposable sandboxes copied both historical drafts to scratch and workspace byte-for-byte. Both drafts resisted writes and remained readable on the next call. The scratch copies survived in Harbor and persistent native mode and disappeared in per-call native mode. No historical code ran.
