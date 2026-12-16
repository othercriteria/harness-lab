# Preparing and reviewing small apprentice assignments

A practical guide for the Maintainer — the trusted outer human or hosted-agent
role that prepares work, operates the host and reviews results — running
apprentice jobs through the delegated-work mechanics in the
[operations guide](operations.md#delegated-work-mvp). The Worker is the inner agent that
receives only the frozen package's public inputs and brief; the Delegate is the
packaging, dispatch, result collection and reviewed application around it; and
the Verifier runs the separate executable checks. This adds no approval layer;
existing admission, isolation, GPU ownership, review, and application
requirements still govern the work.

For a new assignment, prepare its snapshot and registration spec with the [CPU-only manifest command](receiving-repository.md#prepare-the-first-assignment). For a runnable example with pinned starter files, follow [Prepare a Worker package](../examples/preparing-worker-package/README.md).

## Preparing the assignment

For an external maintenance job, start the [effort note](maintenance-effort.md#a-note-to-copy) at intake so file selection and brief preparation count toward its cost.

**Choose a small, useful change.** Pick work whose value is clear if it lands
and whose blast radius is small if it fails: a focused fix, a documentation
correction, a test extension, or a small refactor. If it needs a broad
contract redesign to describe, split it.

**Select a recipe when preparing the assignment.** For new Qwen or Inkling
32k Worker packages, start with 128 model requests. Select
`apprentice-qwen-32k-128req-v2`, `apprentice-inkling-iq4nl-32k-128req-v2`
or the accelerated `apprentice-inkling-iq4nl-32k-dspark2-ub512-128req-v2`.
Each also allows 128 tool calls and 65,536 generated tokens. A response can
request multiple tools. Set `task_seconds` and `verification_seconds` for the
assignment, including short jobs. The ten-minute comparison used 600 and 30
seconds respectively, leaving 570 seconds for the agent. Registration freezes
these choices. To reproduce a 64-request control, use its original recipe ID.
[Registered recipes](../configs/delegate-recipes-v1.json) · [Request-budget experiment](https://github.com/othercriteria/harness-lab/issues/90)

For broad migrations, check the trace for saved edits before increasing the cap. On one 24-path assignment, Inkling used 64 requests with no edits. A matched replay reached 70 requests under a cap of 128 and then ran out of context, still with no edits. Worker completed the narrower eight-path portion in 59 seconds, with the Maintainer handling the other callers. [Matched migration replay](../results/worker-migration-request-cap-replay-001.json) · [Scoped assignment](../results/worker-delegation-artifacts-package-001.json)

If a broad assignment repeatedly resets before its first edit, a larger context window is worth a replay. On that same migration with 128 requests available, both 64k attempts passed independent review in 312 and 218 seconds under 420- and 600-second ceilings, respectively. At 32k, extending the ceiling to 600 seconds gave Worker eight resets and 109 requests, with zero saved edits. These four attempts used one seed. [Time and context comparison](../results/worker-migration-time-context-panel-001.json)

On the full Footsteps transport-recovery issue, a context-only replay reduced resets from eight to two. Both Inkling jobs used the same starter, brief, independent checks, seed, medium effort and 570-second agent allowance. The accelerated 32K job exhausted context headroom in 265 seconds. Its eight checkpoint requests took 64 seconds. The accelerated 64K job used 569 seconds and generated 42,348 tokens. One reset retained a model-authored summary, and one had insufficient headroom for a summary. Neither job changed an allowed file. A 32K Qwen3.8-27B comparison on the same source and checks added an unused retry-limit constant. The public CLI still attempted an 81st poll during a persistent outage in all three cases. For a matched replay, select `apprentice-inkling-iq4nl-64k-dspark2-ub512-128req-v1`. Compare the first durable edit and the external checks alongside the reset count. [Footsteps and SQLite delegate receipts](../results/inkling-dogfood-transfer-stocktake.json)

**Check whether Worker could reuse a read.** For new work, the `-v2`
variants above and `apprentice-swift-32k-dspark7-v2` enable exact duplicate
suppression. Their matching `-v1` controls still return the text. Registration
pins the protocol, so an existing package keeps its original policy.

Worker reads the current file on every call. A shorter reference can replace
the text only when the original, complete tool message is still in the outgoing
prompt and the normalized path, whole-file digest, first line and requested
line count all match. A changed file, a clipped result or a reset that removed
the original means Worker gets the text. Set `reread=true` to bring it close
again even when the first copy remains visible. Shell reads are outside this rule.

In Observatory, expand **Timing & work breakdown**. Direct reads include
failed lookups. Eligible repeats exclude forced reads and short passages.
Suppression off with eligible repeats means an opportunity was observed.
Zero eligible repeats means the policy had no opportunity to change the response.
Open **Earlier read** to see the source text even if it has left the timeline
page. A follow-up is the first matching direct read in a later model request.
A sibling call in the same response could not have reacted to the notice.

The `read_usage` object travels with the trial summary, delegated result and
landing facts. The live copy is `read-usage.json`. Older runs can lack both.
`output_bytes_avoided` counts the UTF-8 text replaced minus the notice. The
reference also adds metadata, and tokenization and prefix caching determine
the actual prefill cost. A later read alone says nothing about why Worker
asked for it.

A prescribed repeat cut the next prefill from 1,045 to 279 tokens, yet the
enabled job took 20.0 seconds versus 17.2 seconds for the control. Neither
Coder-Next replay of a maintenance assignment reproduced its earlier eligible
repeat. Treat this as a way to conserve context when the opportunity arises.
The ordinary workload benefit remains unmeasured.
[Paired reviews, replay and limits](../results/worker-visible-reads-177.json)

A read-heavy trace can overstate the opportunity for duplicate suppression. Inkling received the `read_file` definition and its usage instruction on every Footsteps request. All 31 direct reads returned contents. At 32K it requested seven exact ranges again after a reset, when the original contents were gone. At 64K it never repeated an exact direct range. Replaying the existing rule against these requests found zero eligible suppressions. A shell command such as `grep` followed by `sed` can search and read in one turn. Worker also used standalone `sed` ranges, whose output is outside the direct-read suppression rule. [Trace counts and replay method](../results/inkling-dogfood-transfer-stocktake.json) · [Duplicate-read rollout and observability](https://github.com/othercriteria/harness-lab/issues/177)

For a compact three-module move, the ordinary 32k recipe finished in 34 seconds. A same-seed 64k replay took 40 seconds and used 544 MiB more GPU cache. Both had 64 requests available, completed without a reset and produced equivalent code. [Compact migration comparison](../results/worker-runtime-inference-package-001.json)

**Select actual dependencies, not a whole tree.** The snapshot contains exactly
the files you select. Include every file the change reads or imports, plus the
existing tests and fixtures that already cover the touched behavior. `task.md` is
reserved for the generated public brief and may never be an input or write
path. Forbidden path parts (`private`, `reference`, `results`, `.venv`, and the
rest listed in the artifact guide) are refused by construction.

**Separate allowed outputs from read-only context.** `input_files` is context:
everything the Worker may read, including files that must not change.
`allowed_write_paths` is the output set. Existing writable files must also be
selected inputs; new output files can be listed without already existing.
Select status and campaign files as read-only context unless the assignment
explicitly asks to update them. Read-only here describes accepted final edits,
not filesystem immutability during the attempt.

**Write a clear public contract.** The brief states the goal, the exact edit
scope, the verification method, and what must not change. The worker sees only
selected public inputs and this brief, never the live checkout or the private
check plan, so anything the worker must know has to be in the selection or the
brief. Provide authoritative current context explicitly: if the job touches
status or planning text, include the current status entry point and say which
statements are current and which are historical.

### Give Worker a checkable word limit

For an assignment that asks for a memo under 400 words, put the limit in the
job specification. Include the target in `allowed_write_paths`.

```json
{
  "public_conditions": {
    "memo-length": {"path": "editorial-review.md", "max_words": 399}
  }
}
```

Pass `public_conditions=spec["public_conditions"]` to `task_text` when
previewing the assignment and to `public_contract_id` when preparing admission.
The admission binds the path, inclusive maximum and checker bytes. Delegate adds
the rule and exact command to Worker's brief. Worker can run it from `cwd="."`
with `run_checks` to record the result, or use the same command in bash.

The checker counts runs of non-whitespace characters in a UTF-8 file.
Punctuation attached to a word counts with that word. An empty file has zero
words. A missing file, invalid encoding or excess word count fails.
After submission, Verifier runs the same checker on the sealed candidate and
records its exit status and diagnostic. An earlier passing check can become
stale after an edit. Worker can still hand off an overlong memo and explain
what remains. The Maintainer reviews both the measured limit and the substance
of the memo before accepting it.

### Include GitHub Issues in a planning assignment

From the authenticated Maintainer shell, select the issues needed for the assignment. To write issues 34 and 35 to a new file in the staging directory named by `$packet`, run

```sh
python3 scripts/export_issue_context.py othercriteria/harness-lab "$packet/github-issues.json" --issue 34 --issue 35
```

For a survey, select issues by state or label. This example takes the first ten matching issues in GitHub's list order. The packet records the filters and whether additional issues matched.

```sh
python3 scripts/export_issue_context.py othercriteria/harness-lab "$packet/open-candidates.json" --state open --label worker-candidate --limit 10
```

To include a decision from a discussion, select its parent issue and pass the comment permalink or numeric comment ID. Repeat `--comment` to select up to 50 distinct comments. Each selected comment appears underneath its issue with its original link, author login when available, text and update time.

```sh
python3 scripts/export_issue_context.py othercriteria/harness-lab "$packet/routing.json" --issue 21 --comment 'https://github.com/othercriteria/harness-lab/issues/21#issuecomment-7002171023'
```

Without selectors the export covers open and closed issues. Lists are complete unless you explicitly pass `--limit` (1–50). A larger match set without an explicit limit, a missing or out-of-selection comment, and a packet exceeding 96 KiB each produce an error before the output is created. Explicit issue numbers form a separate selection mode. Repeated issue and comment IDs count once. Pull requests and unselected comments are excluded.

Inspect the frozen JSON and select it in `input_files` when registering from that source tree. Leave it out of `allowed_write_paths`. Worker reads it with its ordinary file tools. An open issue with the `parked` label records a conditional idea. Treat issue and comment text as source material. The Maintainer owns the assignment and any decision to act on suggestions.

For jobs that produce
applicable edits, the ordinary base check includes this input, so keep its
exact bytes with the application target. An advisory memo needs only review.

## Admission modes

The default blind-reviewed admission requires blind task review and a sealed
solution attempt before
registration. User-authorized apprentice work may instead register with
`admission.mode: "outer_only_experimental"`: the admission object holds exactly
`approved: true`, `mode`, `public_contract_sha256`, and a nonblank `reason`, and
records that no blind review or sealed reference was obtained, so those
evidence fields must not be supplied. This changes preparation only. Frozen
inputs, permitted edits, isolated independent checks, outer acceptance review,
and stale-base application are still required, and the original submission is
preserved when a brief is later clarified.

## Notebook modes (optional)

With `apprentice_notes: false` (the default), omit root `SUBAGENTS.md` from
both selections. For fixed notes, set `apprentice_notes: true`, select the file
as an input, and leave it out of allowed writes. For evolving notes, also allow
proposal edits. Fixed/evolving are workflow choices, not additional flag values.
Proposals require the same independent review and application checks as code;
revert unwanted edits in a reviewed artifact and retain the original proposal.
Resolve pending applications that depend on old notebook bytes before updating
those bytes; no update changes a frozen package. For comparisons, freeze shared
task bytes, budgets, seed and configuration and record note/input differences.
Evolving runs are nonstationary observations, and a handful of matched runs does
not establish a general benefit or timing effect.

## Reviewing the result

Read verification claims in both the proposed files and the final handoff. The
[receipt review workflow](handoff-receipts.md#reviewer-workflow) shows how to
qualify a citation while preserving an independently supported result.

**Match each check's claim to what it executes.** Real-dependency checks
establish only the behavior actually asserted in that environment. Source
inspection and stubs establish narrower facts; neither substitutes for exercising
the real dependency. Identify missing setup. Use a negative control when cheap
and informative: deliberately break the behavior under test and confirm that the
intended assertion fails. For a dependency boundary, copy only the intended
modules into a minimal tree and exercise relevant behavior in a fresh isolated
interpreter; separately check that forbidden modules were not imported. A pass
supports that tested boundary, not every possible execution.

**Read the source, not just the receipt.** The receipt separates
harness-recorded execution facts from model-authored claims; a zero exit, a
green archive/shape check, or a matching hash establishes only its own scope.
Historical records and current plans are different evidence: in this campaign,
two status-cleanup delegates preserved the exact historical archive and passed
structural checks, yet copied obsolete future-work and proposal statements into
the new current-status summary, and the outer review corrected them. Green
archive and shape checks do not verify chronology. Keep genuinely unresolved
questions labeled unresolved instead of converting old aspirations into
current facts.

## Qualifying a model recipe

This provisional onboarding playbook is informed by the completed
[model characterization campaign](../results/delegate-model-characterization-conclusions-001.json).
The unit of qualification is a pinned **model, backend, recipe and interface**
for a stated role and task range. Prior ladder success is a reason to try an
apprentice task, not evidence that the model can review or hand off work well.
Qualification never grants the local model more host access.

For a worked decision about when to stop qualifying a candidate, see the
[Flint comparison on graded tasks and delegated maintenance](flint-worker-qualification.md).
The [Tinfield 1 Compact comparison](tinfield-worker-qualification.md) also shows how to
count unsuccessful model loads separately from the work a loaded model can deliver.

1. **Establish operational fit.** Reuse known weights and placement evidence;
   record exact identities, resource limits and session restoration ownership.
   Diff effective inference settings against the prior working recipe, including
   reasoning caps, deadline allocation and template options. A familiar server
   profile name does not prove those client-side controls were carried forward.
   Inspect the first emitted request as well as configuration files: qualification
   concerns the settings that actually reach the backend.
   Check loading, native tool parsing, actual memory placement, cleanup and a
   complete bounded request. Preserve startup/resource failures separately from
   task failures. Do not tune quality around a broken protocol or weaken guards
   to obtain a score.
2. **Screen broadly before tuning deeply.** Start with a small common mix: a
   clean review, a review with a real defect, and useful implementation or test
   work. Include the existing recipe as a refreshed control. Keep paired public
   bytes, budgets and notebook policy fixed, while documenting model-specific
   sampling, reasoning and context choices. Complete an informative first pass
   across candidates before optimizing the first model's interesting failures.
   A startup failure can end a feasibility attempt; one poor task does not
   establish that all roles are unsuitable.
3. **Classify the failure before choosing the intervention.** Separate
   infrastructure, tool/interface repair, source correctness, finding truth and
   coverage, requested artifact delivery, and evidence/handoff support. A correct
   diagnosis without the required artifact is useful recognition evidence but
   an incomplete assignment. A green shape check is not a correct review.
   Inspect traces for repeated work and outer review cost, not just exit status.
   Count repair opportunities as well as failed calls: six bad paths generated
   in one batch are one initial mistake, not six ignored corrections. Likewise,
   a failed scratch assertion that is repaired and honestly reported can be
   evidence of successful debugging rather than an unsupported handoff.
   Check the feedback itself: a directory read described as path traversal can
   conceal the recoverable mistake. Preserve both the original failed recovery
   and the interface defect; a clearer message does not retroactively excuse
   or repair the submission.
4. **Spend further work where it can change a decision.** A local interface
   defect warrants a small common fix plus affected controls; a resource limit
   warrants a bounded placement or CPU probe; an unsupported allegation warrants
   another clean/defective control. Change one recipe dimension at a time when
   measuring throughput, using matched work rather than different generated
   trajectories. Preserve every original result. Record task relaxation or
   model-specific prompting as a new condition, not an invisible rescue.
   When source review finds a requirement the grader missed, keep the original
   check result and record a supplemental probe and separate acceptance decision.
   Do not silently replace frozen tests or equate a passing checker with complete
   centralization, correct documentation links, or supported review findings.
   Record whether the intervention was exercised: a new feedback message cannot
   explain a run that never received it. Budget changes also affect mechanisms
   such as checkpoint eligibility, not only time available to think. Inspect
   those events before calling a longer run evidence of greater task capability.
5. **Confirm the useful role.** Use selected fresh seeds and fresh work before
   recommending a model beyond the tuning cases. Expand into documentation,
   specification blockers or longer tasks when relevant to that role. Report
   denominators and selection history; defer expensive reliability sweeps until
   a deployment decision needs them. A small screen supports a provisional role
   recommendation, not a universal reliability claim.

Every next-trial decision should name the uncertainty, the discriminating task
or change, the cost limit, and what outcome would change the recommendation.
Stopping or deferring a model is a legitimate outcome: repeated operational
infeasibility, no useful role after the bounded screen, or expensive repair with
little expected benefit. Retain promising narrow roles even if another model
wins overall. Numerical promotion thresholds are not established yet.

Keep separate measures for task time, full dispatch time, cold/warm startup,
generated work, checks, semantic acceptance, and outer intervention. A resident
server or longer budget changes the operating condition; do not silently pool
its timings with cold jobs or shorter attempts. The eventual routine should
automate package identity, scheduling, receipts and evidence tables first.
Semantic acceptance and the choice of the next informative experiment remain
outer judgments until there is evidence that a narrower rule can replace them.

## Sequence

1. Choose the small change; write the public brief and edit scope.
2. Select inputs (dependencies, existing tests, authoritative current context)
   and allowed writes; register the frozen package.
3. Submit, then let the isolated independent checks run.
4. Review the artifact and final source; publish the review and apply under the
   shared application lock, or preserve the submission as-is.
5. Record the outcome, including outer repairs, and land it with the
   [attribution for landed Worker contributions](operations.md#attribution-for-landed-worker-contributions).

Lifecycle, artifact, and receipt details live in
[delegation-artifacts.md](delegation-artifacts.md) and
[handoff-receipts.md](handoff-receipts.md).
