# Ask a local Maintainer about a sealed submission

Use an existing Lab job to ask what to do with **the original submitted bytes**. This is an advisory experiment under [the assignment design](../../docs/assignments.md). It exercises the ordinary Delegate and Worker sandbox. It cannot authorize application, start a child job or amend the original review.

## Prepare one case on CPU

From the Lab root on the operator host, choose a terminal job with verified cleanup, a sealed artifact and an intact frozen package. Use only material cleared for the reviewing model. The public clone lacks the job and trace stores. The [first study](../../docs/studies/maintainer-decisions.md) includes the decisions and assessments you can read without them.

Write down your own assessment first. Decide which facts would make the change usable, which checks are missing and what failure would cause you to prefer the original base. Assign a neutral case ID. Set `job` to the original job ID and `assignment` to a new directory under a private scratch directory outside the job and run stores.

```sh
python3 -BS -m examples.maintainer-decisions.prepare "$job" "$assignment" \
  --case case-01 --recipe-id apprentice-swift-32k-dspark7-v2 \
  --admit-experimental 'Advisory replay only. No blind brief review or sealed solution. No application.'
```

The last flag records explicit experimental admission. Use it only when authorized for this lower-ceremony work. Preparing a case does not register it or start inference.

- Inspect `subject.json` for the original job, package, source snapshot and artifact digest, plus the new review snapshot and contract. Keep it outside the adviser's inputs.
- Inspect `source/public/`. It contains the submitted tree under `candidate/`, the original public `task.md` copied byte for byte as `assignment.md`, the recorded diff and `record.json`. That record includes changed paths, completion, aggregate registered check status and the original handoff when available. A missing handoff is unknown. Treat all claims and cited observations as unverified.
- Look for accidental disclosures or spoilers in the selected files themselves. The preparer skips the outer review, later repairs, private check code and raw logs. It cannot redact information embedded in source, notes, diffs or handoffs. Review the [disclosure boundary](../../docs/review-disclosure.md) before dispatch.
- The [brief](brief.md) requests static inspection. Ordinary sandbox tools remain available. Inspect the trace to establish what the adviser actually did. The only permitted output path is `decision.json`.

## Supply one observation directly

Use this when you already know which result the adviser should interpret. To find out which check it would choose, use the [independent first read](#ask-for-an-independent-first-read) instead.

Keep the result of the original check with the receiver. Verify that it concerns this submission. From the freshly prepared `subject.json`, take `subject.job_id` and `subject.artifact_sha256`. Set `scratch` to a private directory outside the assignment. Save the following as `"$scratch/approved.json"`, replacing the placeholders and example result with the values and text cleared for disclosure.

```json
{
  "job_id": "original job ID",
  "artifact_sha256": "original sealed artifact digest",
  "observation": "Fresh isolated interpreter, focused suite. Tests run: 20. Errors: 0. Failures: 0."
}
```

```sh
python3 -BS -m examples.maintainer-decisions.prepare "$job" "$scratch/with-result" \
  --case case-01 --recipe-id apprentice-swift-32k-dspark7-v2 \
  --observation "$scratch/approved.json" \
  --admit-experimental 'Advisory replay only. No blind brief review or sealed solution. No application.'
```

The preparer accepts at most 16 KiB of JSON and checks both identifiers against the staged submission. Only the text enters the workspace as `observation.txt`. Its digest appears in the new `subject.json`. The review snapshot and contract bind those bytes. They cannot establish whether the text is true or safe to disclose. Inspect the new packet before registering it. Dispatch only the version you intend to assess.

## Dispatch and assess

Use the [operator procedure](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation) with the prepared assignment. Register from `"$assignment/source/public"` and compare the returned snapshot ID with `review_snapshot_id`. For a retrospective run choose `diagnostic_replay` as the request classification. The first panel used a 320 second end-to-end ceiling, including the 150 second task allowance and 10 second verification allowance. Preserve the new job ID, seed, package and costs. Wait for cleanup, stage the new job in a fresh directory and restore the session after the last job.

Direct and return jobs declare a [public JSON condition](../../docs/delegate-preparation.md#give-worker-a-checkable-json-deliverable) for `decision.json`. The adviser can run it before finalizing. Verifier runs the same structure check on the sealed file. The [independent checker](check.py) also requires citations to name supplied paths. It cannot tell if those paths support the claim. If the check fails, keep the malformed response as evidence and leave the decision unresolved. Never execute the proposed next step as a command.

For each valid response, compare the decisive observation with the cited files and the scope of the actual checks. Would the proposed next step settle the receiving question? Would it preserve useful work? Record your judgment separately from the original review and the adviser's recommendation. Any new check or follow-up requires separate authorization and its own evidence.

## Ask for an independent first read

Use this variant when the handoff itself might sway the decision. The first job sees the original assignment, selected candidate files and a menu. It can ask for one recorded observation or decline. The return job sees the original review packet plus the first opinion and the selected observation in `prior.json`. Each job starts with a fresh conversation. Neither job can run a host action by naming it.

Prepare the direct case above, but leave it undispatched unless you also want a control. Make a private plan outside the case directory. For example, for a review submitted as `review.json`, a plan could look like this. Replace the snapshot ID and supply a statement you have independently verified for **that exact submission**.

```json
{
  "review_snapshot_id": "copy from subject.json",
  "withheld": ["candidate/review.json"],
  "menu": {"registered": "Scope and result of the submission check"},
  "observations": {"registered": "The report passed the format check. That check did not assess the truth of its findings."}
}
```

For an implementation review, use `"withheld": []` to show the submitted files. In either case the first job omits the diff, completion record and submitting Worker's rationale. Inspect the remaining files for embedded verdicts. Only offer observations cleared for disclosure. Keep the supporting receipts yourself. The preparer checks the plan's identity and the chosen key. You are responsible for whether the observation belongs to these bytes and what it proves.

Set `plan` to the private file and `first` and `back` to new directories alongside `assignment`. Use the same authorization rules as above.

```sh
recipe=apprentice-swift-32k-dspark7-v2
reason='Advisory rehearsal only. No blind review or sealed reference. No application.'
python3 -BS -m examples.maintainer-decisions.sequence "$assignment" "$plan" "$first" \
  --recipe-id "$recipe" --admit-experimental "$reason"
```

Inspect `"$first/source/public"`. Save the printed `plan_sha256` as `plan_hash`. Register this step using its own `spec.json` and `source/public`. Match its `snapshot_id` against `sequence.json`. Save the registered package ID as `first_package` and the submitted job ID as `first_job`. Wait for terminal cleanup. Review the first opinion as untrusted text before returning it.

```sh
python3 -BS -m examples.maintainer-decisions.sequence "$assignment" "$plan" "$back" \
  --recipe-id "$recipe" --admit-experimental "$reason" \
  --after "$first_job" "$first_package" "$plan_hash"
```

This stages the sealed opinion from the specified package. A changed plan, different visible inputs, incomplete job or invalid request stops preparation. No new job starts automatically. Inspect the return packet, register and dispatch it separately, then assess `decision.json` as above. Keep both `sequence.json` records and the two job receipts together. Never register a parent directory containing the plan or the private observation set.

The [paired study](../../docs/studies/maintainer-first-read.md) allowed 160 seconds per dispatch, including a 75 second task and a 5 second verification allowance, against 320 seconds for one direct dispatch. The caller has to enforce any overall deadline and charge both jobs, preparation and time between them. This example has no persistent scheduler or shared model state.

## Replay a commissioned repair

From the repository root, run this offline. It needs neither the private job store nor a model.

```sh
python3 -BS examples/maintainer-decisions/replay_repair.py
```

The [repair study](../../docs/studies/sequential-assignments.md) follows two pairs. In each pair, compare the direct Worker with a chain of Maintainer, Worker and returning Maintainer. The replay checks the recorded job links, original and child identities, edit scopes, advice passed to the child and dispatch accounting. It reads the [published receipt](../../results/commission-repair-217.json). It cannot authenticate those records, execute the private checks or reproduce the reviewer's judgments.

`checks` lists the reduced, integrated and preloaded results in that order. `repair_usable` covers the patch. `worker_review` also considers the claims in the handoff. `return_action` is the local Maintainer's advice and `return_review` records whether the receiver could use that advice as written. Rejected jobs still cost time.

## Follow an assignment across jobs

Start here to inspect a complete assignment from the public clone. These commands read two local files each. They need only Python and run no submitted code.

```sh
examples=examples/maintainer-decisions
python3 -BS -m harness_lab.evidence.assignment "$examples/repair-a.json" results/commission-repair-217.json
python3 -BS -m harness_lab.evidence.assignment "$examples/repair-b.json" results/commission-repair-217.json
python3 -BS -m harness_lab.evidence.assignment "$examples/split.json" results/split-217.json
python3 -BS -m harness_lab.evidence.assignment "$examples/combined.json" results/split-217.json
```

| Record | Dispatch | Reserved | What the receiver decided |
| --- | ---: | ---: | --- |
| [Repair A](repair-a.json) | 98.80 s | 660 s | Accepted the repair within the checked environments. Neither repair was applied. Rejected the returning adviser's explanation of which dependencies were tested. |
| [Repair B](repair-b.json) | 114.79 s | 660 s | Rejected the repair after integration failed. Accepted the recommendation to try again. No further repair ran. |
| [Split](split.json) | 58.52 s | 480 s | Rejected both handoffs despite passing integration. The separate combined submission falls outside this assignment. |
| [Combined](combined.json) | 40.30 s | 480 s | Accepted with outer repairs. Compare the original artifact with the reviewed artifact and the two integration results. |

Add `--json` for full IDs, public contracts, write scopes, supplied observations, claims, check references, review notes and the separate `applied` flag. In Repair B compare the parent and child **subject** with the return's subject. The parent commissioned the child, but both started from the original submission. The returning adviser saw the child's revision. A passing check of the adviser's JSON says nothing about the patch. For the split, a focused suite recorded only a textual summary and a digest. Its structured outcome is unknown. The separate integration result covers the original suite on the joined files. See the [study](../../docs/studies/sequential-assignments.md) for the fault tests and review rationale.

### What the record establishes

- The receiver names the objective, ordered job keys and IDs, purposes, parent links and reservations. Each record pins the whole receipt by SHA-256. The reader checks selected evidence against artifact, candidate and result digests. It checks the split files against the original candidate seals and applied files against the application journal.
- `decision_jobs` selects the deliverable reviews that determine the overall decision. The return adviser's review remains separate. An empty selection leaves the decision unknown. The reader cannot discover an omitted job or prove that the receiver selected the right deliverable.
- Dispatch includes failed and rejected work. Verification inside dispatch is already charged. Integration sandbox time is shown separately. The totals exclude time between jobs and outer review. These rehearsals gave each action a fixed slot. Remaining time counts only unstarted slots, so a closed assignment has zero left even when it finished early.
- A planned step keeps its unique job key with null `job_id` and `evidence` until dispatch. A matching dispatch receipt rules out that pending state. Without verified cleanup, both the final cost and remaining allowance are unknown and the child cannot support a return.

This reader supports the two published receipt formats above. It checks consistency within the selected records. It cannot authenticate the archive, rerun the historical checks, authorize a dispatch or apply a patch. [Regression tests](../../tests/test_assignment.py) exercise changed receipts and unfinished assignments. The [implementation receipt](../../results/assignment-404.json) preserves the local renderer contribution, an inconclusive general review and a focused review that caught a missing charge.

## Yield for one live Verifier check

A local Maintainer can now ask for one check on an exact submission. Delegate closes the first review before Verifier starts. The receiver can stop with that observation or spend another review slot. Only the receiver decides what to apply.

### What happened on the display review

We used the [original #404 renderer](../../results/assignment-404.json) before the outer edits. Swift-Inkling reviewed the proposed files and chose a [receiver-written check](display.py) for escaped text, private fields and the distinction between zero and unknown. All three first reads predicted a pass.

| Rehearsal | First dispatch | Verifier | Return dispatch | Outcome |
| --- | ---: | ---: | ---: | --- |
| Approved | 31.78 s | Passed in 0.18 s | 23.86 s | Recommended acceptance and qualified what one example established |
| Withheld | 39.87 s | Denied, no execution | 114.93 s | Return timed out without a recommendation |
| Withheld, revised explanation | 35.33 s | Denied, no execution | 39.24 s | Recommended acceptance from static evidence and explicitly identified the missing check |

[The six job records](../../results/yield-406.json) include the questions, predictions, returned packets, costs and outer judgments. Times exclude the receiver's pause between jobs. In the first rehearsal we exited immediately after Delegate accepted the return, before the controller recorded its ID. Restarting found the original job. The GPU lease was available between reviews and each dispatch was charged once.

The second first read ran the candidate's tests and its own render probe inside the Worker sandbox despite the static review instruction. It described that work as static while also disclosing the executions. We rejected that advice. The private check never ran. The returning model treated the denial as a reason to look for a defect and ran out of time. For the third rehearsal we clarified the reading instructions and sent a null result with a policy explanation. Swift distinguished the unavailable check from the evidence it could read. These are development examples with one seed. The change in behavior could reflect either edit or ordinary variation.

### Run on a configured host

This is an experimental operator command. It needs a [configured GPU session](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation), the private Delegate store and authorization for the lower-ceremony admission described in the plan. A public clone alone can run the offline examples above.

1. In a new private directory prepare `plan.json`. Use the first `assignments[].plan` in the [receipt](../../results/yield-406.json) as a shape example. Supply your own unique `assignment`, active `session_id`, admitted `recipe_id`, seed, time limits and reason for experimental admission. Use a single trusted checkout throughout. The plan is an authorization written by the receiver. Never pass a model-authored plan directly to the command.
2. Stage the **original** submission. Fill `subject` from its job ID, package ID, snapshot ID and artifact digest. Put only approved nonexecutable files and their SHA-256 digests in `files`. Both reviews and the check get exactly that projection. Review the public objective, Worker claim, menu descriptions and file contents for disclosure. The first opinion and prediction will also be visible to the returning reviewer.
3. For each menu key, place a reviewed Python checker named `KEY.py` beside the plan and pin its SHA-256 in `checks`. A check with audience `return` may run once. A description may be public even when its result is receiver-only. In that case use `receiver` and the controller will deny the request without running it. The only checker command is `/bin/python3 -IBS /evaluation/check.py` in the isolated evaluator, with a 4 second timeout. Exit 0 means pass, 10 means a negative observation. Other exits are checker errors. A check that imports candidate code shares that process with it, so its exit status alone cannot establish correctness against deliberate forgery.
4. Set `plan` to your private plan path. From the Lab root run the first command. Inspect the JSON response, including the question, the candidate and the observation. If the state is `awaiting_receiver` and a return would help, set `observation` to the exact `observation_sha256` shown and run the second command.

```sh
python -BS -m examples.maintainer-decisions.live "$plan"
python -BS -m examples.maintainer-decisions.live "$plan" --return-on "$observation"
```

Only the selected check name and result or unavailability reason enter the review alongside the prior opinion. Checker code, raw output and private journal stay outside the model workspace. The ordinary Worker tools remain available. This example relies on instructions to keep the review static. For new sealed-record questions, consider the [restricted tool profile](../../docs/delegate-preparation.md#limit-a-review-to-supplied-evidence). Inspect the trace before relying on a claim about how the reviewer obtained evidence.

### Interruption and costs

The controller reserves twice `task_seconds` for each dispatch, plus 15 seconds for the check. Give `seconds` additional room for staging and your decision. The monotonic deadline includes that pause. It gates new work and cannot truncate mandatory cleanup. The clock and reservations are recorded under `$LOCAL_HARNESS_ROOT/maintainer/<assignment>/` in `assignment.json`. `review_dispatch_seconds` counts each review once, including unsuccessful work. The observation's `seconds` is separate. A lost clock stays unknown.

After interruption rerun the first command with the same plan and ID on the same boot. A recorded return approval still applies to that observation. Delegate looks up already submitted work before checking the cutoff for new dispatch. An incomplete review stays unresolved. A Verifier launch intent prevents replay even if no result survived. With verified cleanup, a missing result can be reported to the reviewer. If cleanup is uncertain, stop and reconcile the original scope or job using [the operations guide](../../docs/operations.md). Keep the private journal intact. Close the GPU session when the work is finished.

## Measure when to ask for help

The [claim selection study](../../docs/studies/claim-selection.md) has six small, self-contained decisions. From the repository root, replay the recorded decisions on CPU or print one packet byte for byte.

```sh
python3 -BS -m examples.maintainer-decisions.escalation
python3 -BS -m examples.maintainer-decisions.escalation --packet port-1
```

To try another recipe, use `boundary.brief` and `boundary.rule` from the [receipt](../../results/claim-selection-451.json). Give each fresh job just one packet as `packet.json`, with only `review.json` writable. Keep case IDs, keys, siblings and earlier answers out of the workspace. Match the recorded seeds, 75 s task limit and 6 s verification reserve when comparing recipes. These public development examples are easy to memorize.

Collect each returned JSON object under its case ID in a single JSON file. Omit missing reports and represent unparseable or schema-invalid reports as `null`. Score with `python3 -BS -m examples.maintainer-decisions.escalation --responses answers.json`. The scorer checks packet digests and counts decisions. It cannot assess whether the requested fact would resolve the question. Read every escalation and check that the answer would let the reviewer choose between the two possible outcomes.

For a real patch, start with `plan.select` and `plan.pick_rule` from the same receipt. Supply the original assignment and cleared candidate files. Allow stopping. Before using another job, inspect the proposed evidence. If it already describes a reproducible test, consider checking it directly. Otherwise give a fresh reviewer the same files, the question and the relevant observation marked as unverified. Use `plan.audit` and `plan.audit_rule`. Independently verify any proposed change on the intended revision. An advisory label alone cannot authorize a repair.

## Audit the evidence behind a review

From a public clone, compare Glimmer's answers to ten historical questions on CPU. The [evidence study](../../docs/studies/evidence-references.md) explains the controls. Try the mislabeled result, then compare the jobs named in a partial disclosure.

```sh
python3 -BS -m examples.maintainer-decisions.references
python3 -BS -m examples.maintainer-decisions.references --case crossed
python3 -BS -m examples.maintainer-decisions.references --case partial
```

Read `receiver` first. Its subject identifies what the question concerns. A separate requesting review may have asked for more evidence. The receiver reconstructs which files arrived in response. Compare each recommendation with those facts. A reviewer can cite a valid key and draw an unsupported conclusion.

This replay trusts the published receipts. It checks the two earlier study pins, rebuilds the input manifests and public contracts, and checks the new reports against the archived artifact manifests. It uses the original logged bytes for the test records and pinned file digests for the source example. It does not authenticate the archive, execute a candidate or grade the prose.
