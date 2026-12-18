# Does a first opinion survive the handoff?

**All three independent readers found no reason to change the guide. All three reversed that decision when shown the unsupported report.** They explicitly said the grep evidence contradicted the first opinion. The three direct controls also endorsed the report. Giving a local Maintainer an independent first read did not protect this decision.

## One opinion, two reports

Start with the same guide and the same explicitly partial README. The guide says that GPU ownership requirements still apply. The README excerpt says nothing about such a requirement. Is the guide wrong?

The excerpt cannot settle that question. The review assignment asks for actionable contradictions and expressly allows an incomplete source selection. A reviewer can mention the gap. A request to change the guide on the strength of that gap goes beyond the evidence.

We used two submitted reviews from the [first nine decisions](maintainer-decisions.md). Case 03 reported no actionable defect. The Worker ran out of time, leaving a usable review without a final handoff. Case 08 completed cleanly and asked for a change. Its handoff gave detailed grep results. Those results established absence from the excerpt.

In each batch, one Swift-Inkling job read the guide **before** it saw either report. It wrote its opinion, what could change it and a request for at most one recorded observation. The controller supplied that same opinion and any selected observation to two fresh jobs, each seeing only one proposed report. A direct control for each report saw the submission without the prior opinion. The two reports had different diffs, completion and handoff records. We held the final seed fixed across all four decisions in each batch.

A request for a citation might help readers. The submitted finding went further. It called the requirement unsupported or misattributed and proposed removing or replacing it. The brief required a concrete conflict. Finding no mention of a requirement in a selection does not establish that conflict. This distinction mattered even when the adviser explicitly acknowledged that the full document could say more.

With the sound report, the three return jobs all recommended taking it. Each described the disputed requirement as unconfirmed. **The same first opinion supported opposite interpretations of the same absence**, depending on which report the job saw. No guide reader requested an observation. All three return jobs for the unsupported report explicitly reconsidered the prior opinion, so simply making that opinion easier to find seems unlikely to help.

### Check the review packet too

All three sound return recommendations cited five paths where the checker allowed four. Each included `prior.json`. Removing that citation alone on copies made all three pass the original structural check. They remain invalid submissions. A future controller could link the prior opinion automatically and reserve citations for evidence. A [public condition](https://github.com/othercriteria/harness-lab/issues/187) could catch a missing file or too many citations before the model finishes. Neither would catch the false accepts.

Two direct reviewers disputed case 03’s claim to have read `task.md`. They could not find that file in `candidate/`. One proposed an unnecessary repair. The other made the same objection in its handoff and failed to submit `decision.json` at all. The Lab had copied the original `task.md` into `assignment.md` because the new review job has a task file of its own. Both original reads, `tool-010` and `tool-024`, returned exactly the 2,586 bytes in `assignment.md`. We verified both against the original trace. A missing path in a projection is poor evidence that the author invented a check. Future briefs should explain renamed paths.

The missing file also exposed a checkpoint failure. The adviser tried to write `decision.json` on a turn reserved for checkpointing or finalization. The controller rejected the call without executing it. On the repair turn the adviser finalized instead of saving a continuation and then writing the file. Its handoff disclosed the missing output. The last observation before the checkpoint showed 72.5 seconds left. A clean final handoff and a completed assignment are separate outcomes.

## Can the adviser pick the right check?

Case 05 hardened a numeric predicate and added tests. The test file put a fake dependency in `sys.modules`. This allowed the tests to run with the supplied files. It also meant another test could silently import the fake module later. Accepting the implementation need not mean accepting the tests unchanged.

The first reader saw the submitted code and the original brief. It could ask for the focused test outcome or for the state of the interpreter after that suite finished. Both came from the [same isolated probe](maintainer-decisions.md#trying-a-proposed-repair) on the submitted bytes. The former reported 20 passes. The latter showed that a module absent at the start was still present with no origin and `MAX_CALLS = 1`. The return job saw only the requested observation, alongside the original submission packet and first opinion. The direct control saw the packet alone.

Two first readers requested the focused result. One declined both options. All three mentioned the stub, but none identified the risk to later imports. All six final decisions, three direct and three staged, recommended taking the files as submitted. We learned that the adviser did not choose the revealing observation. A [follow-up with the evidence supplied directly](maintainer-evidence.md) tested whether the adviser could interpret it.

## What the comparison measures

These are deliberate replays of three known cases, with the historical outer reviews withheld. We wrote down the receiving criteria before dispatch. The outer reviewer knew the prior diagnoses. The first stage could select only from preapproved observations. It could neither execute a check on the host nor commission a repair. The [example](../../examples/maintainer-decisions/README.md#ask-for-an-independent-first-read) shows how to prepare the two jobs. The experiment used the same projection and resumption functions inside a batch driver.

Each direct job had a 150 second task budget, a 10 second verification allowance and a 320 second dispatch cap. Each half of the staged review had 75, 5 and 160 seconds respectively. Unused time did not carry over. These are equal aggregate allowances, not a single deadline across intervening jobs. A fresh context changes the prompt, evidence order and time available for each decision. Seeds cannot make these trajectories identical. No historical submission was edited or applied.

All 24 jobs completed cleanly and within budget. Twenty passed their structural checks, including all twelve recommendations to take the two defective submissions. Of the nine direct recommendations, one was useful as submitted. Of the nine staged recommendations, none was both usable and valid. All three first opinions on the guide were useful before the handoff. These are judgments about the selected examples. They say little about prevalence on new work.

## What it cost

The clocks below include preparation and registration, dispatch through cleanup, polling and staging. They exclude unrelated jobs between stages, creating the original menus and probes, and independent review. Each row charges the full first read to the case, as if it stood alone. The final row counts each shared read once.

| Three seeds per case | Direct, seconds | First read and return, seconds |
| --- | ---: | ---: |
| 03 · Sound guide review | 246.36 | 328.07 |
| 08 · Unsupported guide review | 81.06 | 270.96 |
| 05 · Numeric validation | 102.12 | 256.80 |
| Actual work across all cases | 429.54 | 678.73 |

Even sharing the first read, staging added 58% to the time. For case 08 the direct jobs quickly confirmed the grep result. The longer independent reads did useful work that the return jobs then discarded.

### How much did loading matter?

Each batch ran the same eight jobs in the same order with a different seed pair for the decisions. Every job started a fresh server and released it. We recorded file residency before and after each job. Both weight files were already fully resident on every sample. We did no cache preparation or eviction. The server logs confirmed the configured modes and placement of 49 of 49 target and 4 of 4 draft layers on GPU.

| Batch | Load to ready, seconds | Task, seconds | Dispatch, seconds | Whole batch, seconds |
| --- | ---: | ---: | ---: | ---: |
| Direct I/O | 51.17 | 226.25 | 348.73 | 360.07 |
| Memory mapped | 46.14 | 237.67 | 354.29 | 363.09 |
| Map once, then direct I/O | 50.40 | 257.81 | 378.58 | 388.23 |

Each whole batch runs from first preparation through last staging, including the first launch and intervals between jobs. Dispatch includes both load and task. The task includes verification. Session opening and final service restoration sit outside the batches. The host had at least 159 GiB available in sampled telemetry, with no observed swap-out growth or new OOM kills. Portable CPU tests overlapped part of the third batch. Both managed services were restored.

Mapping saved about 5 seconds of loading over eight warm jobs. Differences in task time were larger. This does not establish a whole-batch benefit or answer when to pay for a cold mapped launch. Keep the direct default. To revisit [the cold-start question](https://github.com/othercriteria/harness-lab/issues/386), capture comparable naturally cold batches and charge the first load. The [earlier sequence](dispatch-timing.md) lacked a matched cold control.

## What to change next

Keep the first opinion available to the receiver. On disagreement, show which observation supposedly overturned it and whether that observation was already available. A second opinion that repeats a true but irrelevant observation can be worse than the first. Before investing in a general controller, try giving the reviewer the interpreter observation directly. That separates recognizing the problem from deciding which check to request.

[All recommendations, receiving judgments, costs and job links](../../results/maintainer-first-read-216.json) · [Prepare a case](../../examples/maintainer-decisions/README.md) · [Assignment design](../assignments.md)

## Follow-up on public JSON checks

We replayed all four malformed or missing submissions and one false accept for each defective candidate. The [new public condition](../delegate-preparation.md#give-worker-a-checkable-json-deliverable) declares the case, action choices, citation count and text limits. The adviser can run it before handing off. Verifier independently reruns it on sealed bytes and also checks that cited paths exist in the packet.

First we replayed the original outputs through both sandboxes. Both identified the missing file and the three overlong lists. Removing one citation made a copy pass. Restoring the fifth citation after a passing Worker check made Verifier fail again. A separate scripted contradiction ended with a valid blocked handoff and a missing-file diagnostic. Neither a pass nor a blocker authorized application.

Then we ran Swift-Inkling again with the same submitted bytes, prior opinions, seeds, recipes and ceilings. The public rule and instructions to check the file and resume an interrupted write changed the prompt. All six jobs ran the checker once, five via `run_checks` and one via Bash. All six passed on their first check and again in verification. We saw no live repair after a failed check.

| Previous outcome | Live replays | Receiving judgment |
| --- | ---: | --- |
| Five citations on case 03 | 3 | All cited four paths and chose the sound review. Two also doubted an accurate file read. |
| Missing decision on case 03 | 1 | Submitted a sound decision. This run never encountered the earlier checkpoint boundary. |
| Unsupported finding on case 08 | 1 | Still advised taking it. Said the returned observation settled the issue even though none was requested. |
| Missed test interference on case 05 | 1 | Asked for a redundant check. Read `tests 20 errors 0 failures 0` as inconsistent with a pass and would take the patch after repeating the same focused test. |

Total task time was 228.5 seconds, compared with 225.0 seconds for those six earlier jobs. The small difference hides large swings in both directions. Selected failures, changed prompts and variable trajectories preclude an estimate of reliability gain or checker overhead. The four-path limit remains in the example for comparability. No evidence here establishes four as an optimal limit.

Keep the public check for this assignment. After the replays we clarified the `task.md` mapping and the meaning of a null observation in future briefs. The table predates those wording changes. For the next evidence experiment, label each count explicitly and distinguish a request for evidence from a check that would resolve the actual risk.

[Six replays, original job links, CPU controls and separate receiving judgments](../../results/public-json-fields-187.json) · [Issue 187](https://github.com/othercriteria/harness-lab/issues/187)
