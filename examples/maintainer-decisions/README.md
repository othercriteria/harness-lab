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
- Inspect `source/public/`. It contains the submitted tree under `candidate/`, the original public assignment, the recorded diff and `record.json`. That record includes changed paths, completion, aggregate registered check status and the original handoff when available. A missing handoff is unknown. Treat all claims and cited observations as unverified.
- Look for accidental disclosures or spoilers in the selected files themselves. The preparer skips the outer review, later repairs, private check code and raw logs. It cannot redact information embedded in source, notes, diffs or handoffs. Review the [disclosure boundary](../../docs/review-disclosure.md) before dispatch.
- The [brief](brief.md) requests static inspection. Ordinary sandbox tools remain available. Inspect the trace to establish what the adviser actually did. The only permitted output path is `decision.json`.

## Dispatch and assess

Use the [operator procedure](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation) with the prepared assignment. Register from `"$assignment/source/public"` and compare the returned snapshot ID with `review_snapshot_id`. For a retrospective run choose `diagnostic_replay` as the request classification. The first panel used a 320 second end-to-end ceiling, including the 150 second task allowance and 10 second verification allowance. Preserve the new job ID, seed, package and costs. Wait for cleanup, stage the new job in a fresh directory and restore the session after the last job.

The [checker](check.py) validates fields, the case ID, one of five actions and citations to supplied paths. It cannot tell if those paths support the claim. If the check fails, keep the malformed response as evidence and leave the decision unresolved. Never execute the proposed next step as a command.

For each valid response, compare the decisive observation with the cited files and the scope of the actual checks. Would the proposed next step settle the receiving question? Would it preserve useful work? Record your judgment separately from the original review and the adviser's recommendation. Any new check or follow-up requires separate authorization and its own evidence.
