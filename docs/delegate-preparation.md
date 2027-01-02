# Design a Worker assignment

For the commands to prepare and dispatch a job, follow the [receiving guide](receiving-repository.md). Use this checklist before freezing the package. For recurring work, [start an effort note](maintenance-effort.md#a-note-to-copy) at intake.

For an advisory answer, make the memo a real deliverable. Supply the evidence as input, allow only a new `review.md` and set `memo-length` if useful. Stage the result, compare the input with the frozen copy and review the memo. Record acceptance without applying it. Use the [structured review](operations.md) with `review.json` when a downstream tool needs individual findings. Delegate requires a nonempty write list. Avoid a dummy path for a handoff-only answer. Neither route guarantees zero writes in the disposable workspace. [Eight memo reviews](studies/worker-evidence.md)

## Preparing the assignment

1. **Name the behavior and its caller.** Ask for one change with an observable outcome. For example, a polling helper can raise correctly while the CLI catches the error and keeps polling. Include the caller and test through it. [A real missed failure](../results/worker-long-request-replay-001.json)
2. **Select the smallest coherent set of files.** Put the dependencies, relevant tests, fixtures and every existing editable file in `input_files`. Put permitted edits and new files in `allowed_write_paths`. Delegate checks the final changes. Worker may temporarily change context files in its disposable copy. Reserve `task.md` for the generated brief. [Path rules](delegation-artifacts.md#snapshot-and-export)
3. **Make the public contract sufficient.** Give Worker the requirements needed to choose a correct implementation. Keep the independent checker and expected answers outside the public snapshot. Exercise the failing base and a success control before relying on the check.
4. **Choose an exact [recipe](../configs/delegate-recipes-v1.json).** Set `recipe_id`, `task_seconds` and `verification_seconds`. [Compare a ladder choice with Delegate](ladder.md#compare-a-rung-with-delegate) before carrying over a model choice. A 600 s task with 30 s reserved gives Worker 570 s. A recipe also limits requests, tool calls and generated tokens. One response can request multiple tools. [Choosing a candidate](ladder.md#choosing-a-recipe-for-your-workstation)
5. **Choose admission and review the frozen inputs.** Check the generated brief and public files for missing context and accidental disclosure. A change to the brief can change the public contract even if the file snapshot is identical.

For short, tightly specified Glimmer jobs, try `apprentice-glimmer15-32k-low-dflash7-v1`. When the Worker has to identify subtle regressions, start with `apprentice-glimmer15-32k-medium-dflash7-v1`. [Three matched replays and the review cost](studies/glimmer-effort.md) explain the trade-off.

For each proposed check, name who can run it and which files it needs. Try the imports in a reduced workspace before dispatch. Keep a checkout-wide suite with the receiver when Worker can run a focused check. In [one local planning trial](studies/scope-selection.md), the proposed files supported all 12 new tests but left 85 existing modules unable to load.

## Migrating a task selector

New assignments require `recipe_id`. Older specs may use `recipe_task`, which selected a [historical configuration](../configs/frontier-practical-recipes-v1.json) even after the ladder moved to a different model. To keep the old settings, replace that field using the table below and prepare a new package. For example, `recipe_task` set to `frame-decoder-focused` used Qwen. Check the [working ladder](ladder.md#working-ceilings) for the current choice.

| Old `recipe_task` | Equivalent `recipe_id` |
| --- | --- |
| `git-config-backport-smoke-basic` | `frontier-rana-24k-8resets-v1` |
| `tabreport-diff` | `frontier-rana-24k-8resets-v1` |
| `event-import-guided-v12` | `frontier-rana-24k-4resets-v1` |
| `contract-codec-a` | `frontier-coder-32k-cpu32-v1` |
| `contract-codec-b` | `frontier-coder-32k-cpu32-v1` |
| `frame-decoder-focused` | `frontier-qwen-24k-v1` |
| `sqlite-migrations-core-guided-v8` | `frontier-qwen-32k-xhigh-v1` |
| `git-config-backport-dual-public-tests` | `apprentice-qwen-32k-v1` |

At the same assignment budget these IDs preserve the server and delegated settings. A new package uses the checkout’s shared mini-SWE-agent runtime. Registration replaces only mini’s module hashes and version label in the older template. To rerun an old package, retain its matching Python environment. Some ladder templates become identical when registration sets the job clocks and removes task-specific grading. Existing sealed packages and landing receipts keep their original identities.

## Admission modes

The default blind-reviewed admission requires blind task review and a sealed
solution attempt before registration. User-authorized apprentice work may instead register with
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

## Optional inputs and checks

### Supply a private Python checker

Keep `check.py` beside your assignment manifest and outside `input_files`. Add these fields to the manifest.

```json
{
  "checks": [
    {"name": "check-py", "argv": ["/bin/python3", "-IBS", "/evaluation/check.py"], "timeout": 30}
  ],
  "check_files": {"check.py": "check.py"}
}
```

`check_files` maps each private filename to its source path relative to the manifest. Worker sees the public snapshot and brief. The private checker stays outside its workspace. In each fresh evaluator sandbox, the Verifier mounts the checker at `/evaluation/check.py` and the sealed candidate at `/workspace`, both read-only. Have the checker read the submitted files by path.

Each check must exit with status 0 within its time limit. Set `timeout` to an integer from 1 to 120 seconds. The remaining verification budget can shorten it. All checks must pass. An empty `checks` list can still gain checks from public conditions such as `memo-length`. If the final plan has no checks, `passed` is `null` and the submission remains unverified.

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

The [manifest preparer](../harness_lab/delegation/prepare.py) passes the condition to both `task_text` and `public_contract_id`.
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

### Give Worker a checkable JSON deliverable

For a flat report, declare the exact fields and one rule per field. For example, this assignment permits two decisions and requires one to four distinct evidence keys. Define what each key means in the public brief.

```json
{
  "public_conditions": {
    "json-fields": {
      "path": "decision.json",
      "fields": {
        "action": {"enum": ["take", "repair"]},
        "evidence": {"min_items": 1, "max_items": 4, "item_enum": ["Q", "R", "I", "O"]},
        "reason": {"max_chars": 1199}
      }
    }
  }
}
```

Include the path in `allowed_write_paths`. The file must be one UTF-8 JSON object of at most 16,384 bytes. Extra, missing and repeated fields fail. All limits are inclusive.

| Rule | Required value |
| --- | --- |
| `enum` | One of the listed strings, matching exactly. |
| `max_chars` | Nonblank text within the limit, counted in Unicode code points. |
| `min_items` and `max_items` | An array of distinct, nonblank strings within the count limits. |
| Both list bounds plus `item_enum` | Each entry must also match a listed identifier exactly. Order is free. The maximum count cannot exceed the number of choices. |

A declaration supports 1 to 32 fields and up to 4,096 bytes of canonical field rules. Use ASCII letters, digits, hyphens and underscores for field names (1 to 64 characters). Both `enum` and `item_enum` permit 1 to 32 distinct identifiers of up to 80 characters, also allowing periods. Text limits range from 1 to 16,384 and list bounds from 0 to 256. All values and rules are public. Keep private expectations out of them.

Worker can run `/bin/python3 -I -S /conditions/json_fields.py` with `run_checks` from `.`. For example, the checker reports `evidence has 5 entries, maximum 4`. Worker can revise the file and run it again. A pending write at a checkpoint requires a continuation. Worker can still report a supported blocker without a file. Verifier records the missing deliverable independently.

You can combine this condition with `memo-length`. Both count toward the verification plan's 16 checks and share its time allowance. The frozen checker and declaration run again on the sealed submission. If the receiver and operator use different checker revisions, prepare and review a new public contract before registration.

Build `item_enum` from the identifiers approved for this packet alone. For instance, omit `O` and lower the maximum to three if only `Q`, `R` and `I` are available. The contract pins the list and checker. A citation pass establishes membership only. The receiver still checks what the cited evidence supports. See the [Maintainer example](../examples/maintainer-decisions/README.md).

### Limit a review to supplied evidence

For a short advisory read, add these fields to the [receiving manifest](receiving-repository.md). Give the reviewer a precise question in `brief` and include the relevant files in `input_files`. Ask it to distinguish what the evidence shows from what it recommends doing.

```json
{
  "tool_profile": "static-review-v1",
  "allowed_write_paths": ["review.json"],
  "checks": [],
  "check_files": {},
  "public_conditions": {
    "json-fields": {
      "path": "review.json",
      "fields": {
        "finding": {"enum": ["supported", "contradicted", "unknown"]},
        "evidence": {"max_chars": 1300},
        "request": {"max_chars": 460},
        "recommendation": {"max_chars": 650}
      }
    }
  }
}
```

Choose your own fields. The output must be a **new** `review.json`. Leave apprentice notes and checkpoint progress off. The profile uses one context window. Omit `tool_profile` for ordinary sandbox work, including reviews that benefit from running a public test.

- Delegate lists SHA-256 digests of the complete input files in the brief. To review a recorded observation, include both the record and an independent reference that identifies the expected digest. A matching digest establishes identity only.
- The model can inspect bounded text with `read_file`, replace its answer with `write_file` and submit with `finish_attempt`. Each write must pass the public JSON shape check. A malformed batch is rejected before any call runs. No shell, imports of supplied code, test runner or alternate edit path is available to the reviewer.
- Verifier repeats the structure check on the submitted artifact. The receiver inspects the finding and decides whether to disclose more evidence, commission a separate check or stop. A request in the report grants no authority. A denial leaves the requested fact unknown.

The profile changes the contract hash. Pass `tool_profile` to both `public_contract_id` and `task_text` if building a package directly. Check the package, job status, trial summary (`limits.tool_profile`) and staging receipt before relying on the restriction. Older jobs without a profile carry no such assurance.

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

## Reviewing the result

Stage the submission, inspect the complete changed files and run the receiving check in an isolated evaluator. Compare the claim that matters most with the cited observation and the final file state. A check on a stub can establish the wrapper’s behavior. It leaves a real dependency or deployment untested. Record any repairs separately. [Receipt review](handoff-receipts.md#reviewer-workflow) · [Staging and application](operations.md#stage-a-worker-submission-for-review) · [Attribution](model-credit.md)

### If the job stalls

Look for a saved edit before increasing the request limit. On one 24-path migration, 128 requests and a longer clock still left no edits at 32K. Narrowing the assignment worked. A 64K replay also succeeded. On Footsteps, more context reduced resets but still produced no patch. [Migration trials](../results/worker-migration-time-context-panel-001.json) · [External comparison](../results/inkling-dogfood-transfer-stocktake.json)

For new Swift reviews on the qualified backend, use `apprentice-swift-32k-dspark7-v3`. It adds the [Harbor Worker recovery policy](../examples/harbor-terminus/worker-recovery.md) to v2. An interrupted response issues no tool calls. The next request can carry unverified working notes through one copy of the repeated passage, with a warning. The normal request, retry, deadline and token limits still apply. A new interruption can replace those notes.

In Observatory, compare interrupted request time with total model time. The token debit is an upper bound. Expand a cut for the original reasoning and the next request for the excerpt decision. A deadline can leave only partial frames. [Six review runs](studies/swift-recovery.md) illustrate why a tool call after a cut is weak evidence of progress. Select v2 for a blocking control. Existing jobs keep their registered recipe.

### Did the model reread the same text?

The frozen protocol determines whether a duplicate `read_file` result can be replaced by a reference. For example, `apprentice-swift-32k-dspark7-v2` enables suppression.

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
the actual prefill cost. A later read alone says nothing about why Worker asked for it.

The [paired read experiment](../results/worker-visible-reads-177.json) reduced the next prefill on a prescribed repeat. How often this helps on ordinary jobs remains [open](https://github.com/othercriteria/harness-lab/issues/308).
