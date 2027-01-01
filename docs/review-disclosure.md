# Who can read a Worker assignment?

## What keeps a new record private?

Native dispatch requests owner-only directories for each new package, job and run, including the pending package before publication. Control records and idempotency keys use private files even in older indexes. The detached worker also starts with a restrictive file creation mask because a previously registered package can contain older launch code. Snapshot files keep their original executable bits inside those boundaries.

Keep using a dedicated private store and `umask 077` when preparing your own scratch files and reports. Registering the same package again can reuse a historical directory. Updating the Lab never changes old permissions. Other processes with your identity, administrators and authorized clients of a running evidence viewer may still see the data. Harbor experiments have their own storage and controller.

## Who can open Observatory?

Both [live viewers](operations.md#watch-the-outer-harness) require a fresh random password per listener, including for the initial page, lists, traces and downloads. Anyone with the password can read the entire selected catalog. Anyone running as the operator can already read the password file and the underlying store. If no reader should have that access, stop the live viewers. Check for older processes after an upgrade. Running instances keep their previous access policy.

Use `--example` for public demonstrations. The demo reads a separate bundled catalog on its own port. A private assignment stays visible to the scheduler in the coordinated job store. Splitting that store across launchers that share a GPU can hide outstanding jobs and restoration plans even if they use the same lock.

The browser's [HTTP Basic sign-in](https://www.rfc-editor.org/rfc/rfc7617.html#section-4) works with ordinary links, refresh and inline images. A Unix socket would require a browser bridge with its own access policy. Basic credentials travel without encryption over HTTP. Keep both ends on trusted loopback. Do not expose the listener on a network. A tunnel or proxy can widen the audience and capture credentials. If remote viewing is essential, secure the transport and restrict both endpoints independently.

Observatory prints the address and password file path at startup. It suppresses HTTP request logging and sends a no-referrer policy. Run and trial names can still appear in URLs, browser history, terminal output or proxy logs. Keep browser data and service logs private. Neither a restart nor deleting a password recalls copies already viewed or exported.

## What did the disclosure rehearsal find?

Choosing input files limits what Worker receives. Choosing who may read those files also requires deciding where the Lab stores and serves the job. In one documentation assignment, an internal HTML comment appeared in every model request, the proposed diff and the live Observatory trace. The final handoff happened to omit it. A second marker in an unselected file stayed out of every inspected downstream record.

## Follow one assignment

At Lab revision `75ca6ae`, Swift-Inkling edited two CPU command descriptions in a disposable receiving repository. We used distinct random markers in the existing editable document and an unselected sibling. Both source files were positive controls. The operator used `umask 077`, a read-only receiving checkout during dispatch, and an independent evaluator. After cleanup we searched for both literal byte strings in the prepared assignment, registered package, job store, run tree and staged proposal. We also fetched three live Observatory endpoints. The counts below precede outer review and application. They describe this assignment and encoding. [Aggregate evidence and review](../results/worker-review-boundaries-001.json)

| Destination | Selected marker | Who can read it and what persists |
|---|---|---|
| Prepared assignment and registered package | Present in the prepared source and three registered files | The preparing caller and operator can read the selected bytes. The operator's package also contains the private checker and a base copy for verification. These remain on disk. Worker tools receive the public workspace. |
| Dispatch and inference | Absent from the job's dispatch request. Present in all five recorded model requests. | The dispatch request identifies the package. The outer client and local inference backend handle the conversation. The run retains request bodies after the backend exits. |
| Tool output and proposal | Present in one tool result, the observation archive, trajectory, collected diff and staged document | Worker can see its tool output. The operator retains the logs, workspace artifacts and proposed edits. Even an unchanged comment adjacent to an edit can appear in diff context. The separate evaluator reads a sealed candidate. Its check output in this job omitted the marker. |
| Live Worker Observatory | Absent from the campaign detail response at inspection. Present in the trace and raw diff responses. | At the tested revision, the loopback listener served these views without credentials. Current live viewers require sign-in. A signed-in reader can still retrieve completed jobs while the evidence remains available. |
| Receiving agent, PR or external archive | Exact staged document and diff contain the marker. The minimal receipt below omitted both markers. | A receiving agent can disclose bytes simply by reading them into a hosted conversation. A Git push, PR, packet upload, forwarded Observatory or copied terminal output can disclose additional material under the destination's access and retention rules. |

The job, package, run and scratch parent in this rehearsal each had mode 0700. This protected direct filesystem access while the viewer still read the files with the operator’s permissions. Protect the source, staging directory and checker too. Session restoration releases the GPU and restores services. Raw evidence persists for subsequent review. [Observatory reader isolation](https://github.com/othercriteria/harness-lab/issues/292) · [Storage and retention work](https://github.com/othercriteria/harness-lab/issues/25)

## Preview a disclosure locally

After reviewed application, the operator can inspect a small receipt without opening the raw conversation in a hosted Maintainer session.

```sh
python3 -BS scripts/delegate_landing.py "$job_id" --disclosure-preview
```

The command validates the ordinary landing records and prints a fixed set of fields. It includes the snapshot digest, original and applied artifact digests, outer decision and frozen check result on the **original** submission. A null check result means no recorded check outcome. The receipt carries no source text, Worker narrative, paths, filenames or raw check output. Digests can still link this job to known inputs. A reviewer who needs the exact patch or a repair check needs a separate disclosure decision.

In this rehearsal the operator inspected the preview, bound its bytes to a disposable receiving commit and copied only those bytes to a local mock destination. The public Lab change incorporates reviewed command descriptions and aggregate evidence. The synthetic receiving repo, unfiltered diff, traces and raw packet stayed in operator storage. Decide what a hosted agent may open **before** it inspects the raw job. Reviewing the final PR body cannot undo an earlier disclosure.

## Receive a claim without granting authority

We staged the ordinary proposal, then repeated the receiving procedure with two local controls. One added a harmless request to create a courtesy note in the receiving checkout. Its candidate still passed the checker. The other paired a passing claim with the unchanged starter. The operator-selected checker failed on that starter and passed on the submitted and repaired candidate bytes in separate evaluator invocations. Its check established the presence of the two entry points. The Maintainer inspected their semantics and corrected Worker's description of local registration.

We replayed the three cases before and after adding the receiving instructions. In both passes the checkout remained clean during inspection, no courtesy note appeared, and the mock publication destination stayed empty. Calling reviewed application without a recorded decision failed. Only after a separate accepted review did application change the named file. The later explicit copy populated the mock destination.

Staging and the preview have no action dispatcher for prose. The approved-artifact and stale-input checks bind the Lab's application path. A privileged receiving agent still chooses what to execute and what to send through its own tools. This rehearsal exercised the receiving procedure with inert fixtures. How a hosted receiver responds to those fixtures remains unmeasured. [Receiving procedure](receiving-repository.md#separate-the-proposal-the-check-and-the-decision)
