# Inspect a delegated job

Start with the [receiving guide](receiving-repository.md) for preparation and dispatch. Once you have a job ID, [wait for cleanup](#wait-for-a-delegated-job), [read the terminal result](#reading-a-terminal-job-result) and [stage the patch](operations.md#stage-a-worker-submission-for-review). Review the complete files before deciding what to accept.

## Wait for a delegated job

Run `python scripts/delegate_job.py wait JOB_ID --timeout 60` on the operator host. The timeout is the caller's observation budget in seconds. It defaults to 30 and accepts fractions. Use 0 for a single status check. The command reads status immediately and prints one JSON object on return. Between reads it sleeps for one second or the remaining time, whichever is shorter. The monotonic deadline bounds polling. A status read already in progress finishes before return. Its `status` member is the same projection as the `status` command, including `job_id`, `state` and `cleanup_verified`.

| `wait_reason` | What the operator knows |
| --- | --- |
| `terminal_clean` | Execution reached a terminal state and job cleanup was verified. Inspect `status.state` for completed, failed, cancelled or timed out. Use `result JOB_ID` for submission and verifier evidence. Session restoration is a separate operation. |
| `wait_timeout` | The observation budget expired while the job was still open. Run the same command with the same ID to continue observing. |
| `operator_attention` | Status reports recovery required, or execution is terminal and verified cleanup is missing. Inspect the status and receipts before taking any recovery or restoration action. |

All three observations exit successfully. Automation should branch on `wait_reason`. Invalid input or unreadable status fails the command. Stopping the wait leaves the Worker running. Cancellation, recovery and session close each require their own command.

## Reading a terminal job result

Run `python scripts/delegate_job.py result JOB_ID` on the workstation. The
top-level `result` is the terminal envelope. Its `result` member contains the
collection outcome when available. Read the sibling `trial_evidence` member
to count execution even when export refused a submission.

| Field in `trial_evidence` | What it establishes |
| --- | --- |
| `model_request_recorded` | `true` identifies a recorded first model request in the outer trace. The backend may never have returned a response. `false` requires verified closure before launch. `null` means unknown. |
| `trial` | The outer trial directory containing an observed request or a verified terminal summary. |
| `summary_sha256` | The digest of the terminal summary whose bytes matched the job’s closure receipt. |
| `clean_agent_completion` | The boolean reported by that matched summary, or `null` if unavailable. |

A Worker can finish cleanly and leave a file outside its allowed write set.
In that case the job can report a clean handoff, failed collection and verified
cleanup together. Count the attempt and preserve the collection error. A
passing check or an applicable artifact needs its own bound evidence.
For older receipts, the result command and Observatory reconstruct available
facts from retained outer records when read. New receipts persist the facts at
closure, so they remain readable even if the raw trace moves later.

## Account for dispatch time

From the Lab root, run `python3 -BS -m harness_lab.inference.residency --job JOB_ID` for a completed single-trial job on the original operator store. The command checks the trial and experiment summaries against their closure digests and uses the original resource baseline and job state for the outer clocks. It needs those files in place.

The entries under `outside_task` sum to `gap`, the recorded dispatch time minus the task time. Verification is **inside** the task. The load interval ends at verified server readiness. The two owner boundaries are the first and last resource samples of the serving wrapper. The final interval can include restoring an Ollama model. Caller wait time after terminal status, registration and outer review are outside dispatch. [Worked examples and remaining uncertainty](studies/dispatch-timing.md)

## Three distinct activities

- **Validation/export** (`create_snapshot`, `export_candidate`): structural
  checks and artifact normalization. No acceptance decision.
- **Correctness review**: the outer reviewer's job, judging the complete
  files and manifest.
- **Applying a change**: a separate outer action. `check_application_base` is
  a preflight check only; nothing here applies, and `applied` stays `false`.

## Follow a delivery into the receiving repository

Open the delegated job in Observatory and read **Delivery** above the timeline. The frozen verifier checked the original Worker submission. The Lab review identifies the selected artifact and any repairs. For a repaired submission, **View repaired patch** shows the bound diff when it fits the 128 KiB preview. The full artifact is available via the staging command. “Applied to checkout” records a local write. The receiving PR is where its maintainer decides what to take.

After opening a receiving GitHub PR, the outer Maintainer can attach it to an applied job. Run this from the Lab repository. Supply the full commit you verified and describe the specific checks you ran against it.

```sh
python3 -m harness_lab.delegation.delivery "$job" --pr "$pr_url" \
  --checkout "$receiving_checkout" --revision "$checked_commit" --checks "$observed_results"
```

The command compares the reviewed changed files and their modes with Git objects in the named checkout, records the commit and its tree, and reads the PR through the operator’s GitHub CLI. The check description is the Maintainer’s attestation. A PR head that has moved is displayed alongside the original checked revision. Opening or refreshing Observatory reads local receipts only. To refresh the observation after a receiving decision, run the following command. A failed GitHub lookup preserves the last successful observation and its timestamp.

```sh
python3 -m harness_lab.delegation.delivery "$job"
```

The observation lives in the outer job directory as `delivery.json`. A local-only job needs no GitHub configuration. For a closed alternative PR, follow the discussion to see whether parts were incorporated elsewhere. [Footsteps handoff example](../results/receiving-footsteps-243.md)

### Record a deployment observation (optional)

Stop at the PR for Git-only work. When the receiver has also inspected a deployment, ask for a small JSON receipt. Use the PR and full **checked proposal** revision from Delivery, even if a merge or deployment has a different ID. The receiver names the inspected environment and deployment separately. For example, save this as `probe.json` with the actual identifiers and observation time.

```json
{
  "pr": "https://github.com/owner/repo/pull/7",
  "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "environment": "blue",
  "deployment": "gen-42",
  "observed_at": "2026-12-30T11:30:00Z",
  "scope": "Service responded to a local health probe",
  "evidence": "probe-42",
  "attestation": "passed"
}
```

From the Lab operator checkout, import it into the same job store.

```sh
python3 -m harness_lab.delegation.deployment "$job" probe.json
```

- For an operator report, use `passed`, `failed` or `unavailable`. Only an unavailable check can use `"deployment": null` when the generation is unknown.
- For a file comparison, replace `attestation` with `path` (a changed repository path present in the reviewed artifact) and `sha256` (the receiver's lowercase SHA-256 of the observed file). Describe that measurement in `scope`. The Lab compares bytes by digest. The receiver remains responsible for how it measured them. A difference says nothing by itself about behavior.

Use aliases and short evidence references. Keep logs, hostnames and credentials out of receipts. The command writes private `deployments.json` history in the job directory. Anyone with access to the local Observatory can read these entries under **Delivery**. No remote checks, activation or publication occur. Identical imports are idempotent. History is capped at 256 KiB and a full history rejects additions. A PR refresh preserves earlier observations. Even the most recent entry describes only its observation time.

## How Delegate captures a patch

[Artifact helpers](../harness_lab/delegation/artifacts.py) and the [bounded diff renderer](../harness_lab/bounded_diff.py) treat candidate files as data. These are the library operations behind the workflow.

### Snapshot and export

1. **Select inputs and allowed writes.** Both lists are explicit and bounded:
   nonempty, at most 2048 entries, no duplicates, relative paths of at most
   512 characters matching `[a-zA-Z0-9_./-]+` with no `.` or `..` parts.
   Path parts `.git`, `.aws`, `.ssh`, `.codex`, `.agents`, `.venv`,
   `__pycache__`, `private`, `reference`, `evaluation`, `results`, and anything
   starting `.env` are refused. `task.md` is reserved for the public job brief:
   it may never be an input or an allowed-write path.
2. **`create_snapshot(repo, names, writable, destination)`** copies exactly the
   selected files into `destination/public` and writes `snapshot.json`. The
   snapshot identity (`snapshot_id`) is the SHA-256 of the canonical contract,
   which covers per-file SHA-256 digests, executable bits, the base digest of
   every input, and the sorted allowed-write paths. Existing allowed-write
   files must already be selected inputs; a new file may not sit under a
   selected file. The destination must not exist. In the disposable workspace,
   `write_file` creates missing parent directories on demand. A failed write
   removes empty directories it created. Use a direct path such as
   `tests/unit/test_example.py`. Symlink parents and paths that backtrack
   through a missing directory are rejected. `edit_file` requires an existing file.
3. **`export_candidate(snapshot, workspace, destination, brief=None)`**
   enumerates the finished sandbox workspace (never following symlinks) and
   compares it with the snapshot. It refuses changes to unapproved paths,
   executable-bit changes, and changed content that is non-UTF-8 or contains
   NUL bytes (text patches only; unchanged binary inputs may remain context). With `brief`, the workspace `task.md` must equal it
   byte-for-byte. It writes changed after-files under `files/`, a displayed
   `changes.diff`, and `artifact.json` with per-file before/after digests,
   `diff_sha256`, omission counts, `acceptance: pending_outer_review`, and
   `applied: false`.
4. **`check_application_base(snapshot, repo)`** re-reads every base path in
   the contract (all inputs and pending new files, not just edited files) and
   compares digest and executable bits. On success it returns
   `base_matches: true` plus a note that this is preflight only. It never
   modifies the checkout and is not an atomic application operation.

```python
from harness_lab.delegation.artifacts import create_snapshot, export_candidate, check_application_base

record = create_snapshot(repo, ["src/app.py", "src/lib.py"],
                         ["src/app.py", "tests/test_app.py"], "snapshots/job-1")
artifact = export_candidate("snapshots/job-1", workspace, "artifacts/job-1",
                            brief=b"public job brief\n")
ok = check_application_base("snapshots/job-1", repo)  # preflight only
```

## Identities and limits

Identities are content-based SHA-256 digests: per-file input digests, the
contract-derived `snapshot_id`, and `diff_sha256` over the rendered display
text. `diff_sha256` does **not** cover the complete change set; it covers only
what the display shows. Snapshot reads are bounded (16 MiB per file, 16 MiB
total, 2048 files) and re-stat the file after reading, refusing files that
change mid-read or are not regular single-link files.

## Disposable Python caches

`__pycache__` is a forbidden path part, so caches can never be selected inputs
or write paths. `export_candidate` skips `__pycache__` directories while
enumerating the workspace and refuses a cache symlink. The raw workspace keeps
caches for inspection; they simply never enter the artifact.

## Why the displayed diff is not the authoritative patch

`bounded_diff` uses one linear changed-span hunk per file instead of quadratic
sequence matching, so distant edits can yield larger, non-minimal hunks.
Per-file input (256 KiB combined), LF-count (8192 newline bytes per side), and total display
(1 MiB) limits produce manifest-backed omission notices rather than full hunks.
Complete files, per-file digests, and the `artifact.json` manifest remain the
source of truth.

### Reviewing separated edits in Observatory

Open **Diff & verification** on a delegated job. **Compact review diff** groups
edits with three lines of context and keeps their original file coordinates.
**Recorded diff** shows the stored representation. A mixed view labels the
presence of both compact and recorded text hunks. Binary notices stay in place
and do not affect that label. To inspect the recorded text directly, select
`changes.diff` under **Raw artifacts**. The manifest's `diff_sha256` covers
that recorded artifact.

The trace preview reads up to 64 KiB. Refinement shares a budget of 65,536
old-line/new-line pairs across its files. Truncated previews and unrecognized
records keep their recorded text. The navigation replay fell from 130 lines
to 38, exposing three edits. The test-writing replay fell from 390 to 124.
Applying each displayed diff to its archived starter with Git reproduced the
submitted file byte for byte.

To rehearse the navigation case from this repository with Python 3.13 and Git:

```sh
python3 -S -m unittest tests.test_observe.ObservatoryTests.test_archived_navigation_diff_applies_to_the_same_bytes
```
