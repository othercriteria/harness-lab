# Delegate a first change from another repository

Start in the repository that would take the patch. Read its contributor or agent instructions and choose one observable behavior to change. The recipe below uses a public revision so a second reader can repeat it. For private work, review [where selected source can appear](review-disclosure.md) before preparing or sharing anything.

[CPU rehearsal](#try-the-path-on-cpu) · [Prepare a package](#prepare-the-first-assignment) · [Dispatch](#dispatch-on-a-configured-workstation) · [Review](#decide-what-to-take) · [Protect the checkout](#keep-the-receiving-checkout-read-only-while-generating-a-proposal)

The **receiving Maintainer** prepares the assignment and its acceptance check, then decides whether to take the returned patch. The **Lab operator** uses an authorized workstation to register and dispatch the package and to run isolated checks. One caller can do both jobs when it has the access. **Worker** is the model asked to make the change. **Verifier** executes the checks supplied to it. These roles describe who owns each decision and which tools they can use.

If a user has pointed your coding agent here, start with the CPU rehearsal below. If you already have a suitable Worker recipe and GPU access, proceed to the receiving issue. On unfamiliar hardware, use the [model qualification path](ladder.md#choosing-a-recipe-for-your-workstation) before spending a long run on the issue. Keep the issue’s own acceptance check as the final test of the choice.

On x86-64 Linux with Nix, you can [pin the Lab in a receiving flake](../examples/consuming-flake/README.md) and prepare a package directly from the read-only source. The example also covers registration from a writable copy without a Lab Git clone.

If you are using the [receiver checkout](receiver-checkout.md), start with its offline replay and preparation commands. The bundled registration rehearsal and live dispatch below use the full checkout.

## Try the path on CPU

With Git, Linux and Python 3.13, open a Harness Lab clone and run this from its root. Use a fresh scratch directory each time.

```sh
scratch=$(mktemp -d)
python3 -S examples/preparing-worker-package/prepare.py "$scratch/example"
cat "$scratch/example/task.md"
```

Expect a snapshot starting `b1b9242a` and a public contract starting `ac5fc85e`. Open `$scratch/example/spec.json` to see the input list, allowed edits, private check and budgets. These identities belong to a historical Observatory repair. The next step creates identities for your own files. [How the example landed](../examples/preparing-worker-package/README.md)

## Prepare the first assignment

Use a disposable, clean clone of the **receiving** repository at the chosen public commit. Record its public repository URL and full commit ID. A local clone can have a filesystem path for its remote. In that case use the public source link and confirm the commit ID matches. Include each dependency the Worker needs to read, list the paths it may edit separately, and inspect the selected bytes before packaging. Keep local machine state, private inputs and credentials out of the selection.

For example, at the linked nixos-config revision, `make check-unbound` can print success after a failure. A suitably small assignment covers exit status, call order and the success message. An independent check can run the target with GNU Make and a stand-in for `nix`. Exercise generation failure (skip validation), validation failure, and success (validate the generated path), including a nondefault `HOST`. Record exit status, calls and output. Run the same check on the base and the candidate.

From the Lab root, reuse `scratch` from the CPU rehearsal. This example runs against the published nixos-config commit. Git and Python suffice. The command reads the selected checkout files, compares their bytes and executable status with the named commit, and writes the assignment into a new directory. It prints the full revision, snapshot ID and public contract ID.

```sh
revision=f98b9a80acff89dd2dac8bbc20ef74234e8700d2
receiver="$scratch/receiver"
assignment="$scratch/assignment"
git clone --no-checkout https://github.com/othercriteria/nixos-config.git "$receiver" &&
  git -C "$receiver" switch --detach "$revision" &&
  python3 -S scripts/delegate_job.py prepare examples/checking-unbound-wrapper/assignment.json \
    --source-project "$receiver" --output "$assignment"
cat "$assignment/task.md"
```

At that commit the snapshot begins `8bb838cf` and the public contract begins `8f48a904`. Inspect `source/public/` for the selected inputs, `task.md` for the Worker’s instructions, and `spec.json` for registration.

### Adapt the manifest

Copy the [example manifest](../examples/checking-unbound-wrapper/assignment.json) outside the public inputs. Set the full receiving commit, exact brief, recipe and budgets. Put every existing editable file and its read-only dependencies in `input_files`. Put every permitted edit in `allowed_write_paths`, including paths for files the Worker may create. Check out the named commit and run the same command with your manifest and a fresh output directory.

Supply the verifier commands in `checks` and their private files in `check_files`, for example `{"check.py": "checks/check.py"}` for an invocation of `/bin/python3 -IBS /evaluation/check.py`. File paths in the manifest are relative to the manifest directory or absolute. The spec records their absolute locations for registration on this machine. When moving to another workstation, bring the manifest and its referenced files and run preparation there. For the Make example, use the separate evaluator below.

Record your own admission decision for the exact revision, brief and scope. Preparation requires `approved: true` and the evidence for your admission mode. For a blind review, supply `blind_review` and `sealed_solution` with their paths and SHA-256 digests. For authorized lower-ceremony work, record the reason for `outer_only_experimental`. Preparation computes the public contract digest, or verifies it if you have already supplied one. A changed brief produces a new public contract even when the selected file bytes stay the same. [Admission practices](delegate-preparation.md)

### Check the Makefile example

The default verifier lacks GNU Make. This example leaves `checks` and `check_files` empty. The receiving Maintainer owns the separate [four-case checker](../examples/checking-unbound-wrapper/check.py). A successful registration or empty check plan provides no evidence that the Makefile works.

Once the [Lab runtime is set up](operations.md#choose-the-operator-directories), run the base check before dispatch. Expect the checker to exit 1 because it caught both false successes.

```sh
.venv/bin/python examples/checking-unbound-wrapper/run.py "$assignment/source/public" "$scratch/base-check"
```

After [staging the original submission](operations.md#stage-a-worker-submission-for-review) into `./candidate`, run the candidate check with a fresh output directory.

```sh
.venv/bin/python examples/checking-unbound-wrapper/run.py ./candidate "$scratch/candidate-check"
```

| Path | Affected base | Required candidate |
| --- | --- | --- |
| Generation fails | Reports success and runs validation | Nonzero exit, skip validation |
| Validation fails | Reports success | Nonzero exit, no success message |
| Both succeed, default or alternate host | Passes both controls | Keep host selection, validate the generated path and report success |

A Makefile can execute code during parsing. The runner copies the selected Makefile and executes the checker in a [separate evaluator](isolation.md). An equivalent evaluator needs `/bin/python3 -IBS /evaluation/check.py`, read-only `/workspace/Makefile`, GNU Make, `sh`, `pwd` and writable temporary space. The checker supplies a recording stand-in for `nix`. [Pinned Makefile](https://github.com/othercriteria/nixos-config/blob/f98b9a80acff89dd2dac8bbc20ef74234e8700d2/Makefile#L311) · [Cold-start rehearsal](../results/receiving-onboarding-201.md)

To rehearse both sides without dispatching a model, use the [landed revision](https://github.com/othercriteria/nixos-config/commit/6c6dc1ae85880410e0eaefb416977dac241a3fc8) as a positive control. The checkout stays on the example base. All four cases should pass and the checker should exit 0. The base and landing come from different points in the receiving history, so use the actual staged candidate when evaluating a new job.

```sh
mkdir "$scratch/landed" &&
  git -C "$receiver" show 6c6dc1ae85880410e0eaefb416977dac241a3fc8:Makefile > "$scratch/landed/Makefile" &&
  .venv/bin/python examples/checking-unbound-wrapper/run.py "$scratch/landed" "$scratch/landed-check"
```

### What to bring to dispatch

- **Assignment.** Provide the receiving issue, public source URL and full commit, the exact brief, readable and writable paths, and the snapshot and contract IDs. Keep the checker outside the Worker inputs.
- **Acceptance evidence.** Select an existing check or write the smallest reproducer that would distinguish a fix. Supply its bytes or a pinned link, invocation, dependencies, expected base failures and passing controls, and any observed output. Identify what a passing result would establish. “Private checker” describes its placement on the evaluator side of the Worker boundary. The receiving Maintainer can author it, including before it has access to a GPU.
- **Next action and owner.** If the receiving Maintainer is authorized and equipped to operate the Lab, continue with registration below. When someone else owns the workstation, give them the prepared material and name the operation you need, such as running this checker in isolation or dispatching the package. If a check has only been designed, say what is missing and agree who will supply it. This gives the recipient an actionable request even when execution is pending.

## Dispatch on a configured workstation

The receiver can operate its own pinned Lab checkout. To deny writes to the receiving tree during proposal generation, [set up the read-only wrapper](#keep-the-receiving-checkout-read-only-while-generating-a-proposal) before preparing the live package.

On a new installation, set `LOCAL_HARNESS_ROOT` and `BIG_MODELS_ROOT` and select the [operator host profile](operations.md#select-a-host-profile) before entering the shell. Provision the recipe’s pinned backend and weights. [Store layout and GPU lease](operations.md#choose-the-operator-directories)

For a clone, enter the dev shell from the **Lab** root. With a [receiving flake](../examples/consuming-flake/README.md), enter its shell and change to the writable operator copy instead. Skip the nested `nix develop` below. Export any existing `scratch`, `assignment` and `receiver` paths before starting a new shell or set them again there. Run setup once per checkout. Keep the checkout and its `.venv` available while registered packages refer to them. The recipes use the workstation’s shared model files, GPU lease, job store and user service manager. [Host prerequisites](operations.md#environment)

```sh
nix develop
python scripts/lab.py setup
```

Before each session, inspect [local host access](operations.md#inspect-local-readiness) and the GPU lease. The routine check skips PyPI, so `SKIP package_network` is expected.

```sh
python scripts/lab.py doctor --require-access --probe-write
python scripts/lab.py session probe
```

`probe` checks the GPU lease and outstanding delegated work. With `dedicated` it also checks for competing compute clients and inference servers and reports an empty service plan. With `skaia` it inspects the managed services and reports which groups it would stop. A busy host can become available later. An access error identifies an operator permission to resolve on this machine. Registration and package preparation can proceed on CPU before opening a session.

1. On the operator host, prepare the assignment from the pinned checkout with the command above. Review its public scope, private checker and admission record. An empty check plan leaves behavioral verification to the receiving project.
2. From the Lab root run `.venv/bin/python scripts/delegate_job.py register "$assignment/spec.json" --source-project "$assignment/source/public"`. Save the returned package ID. Omitting the source option selects files from the Lab checkout.
3. Choose a fresh session ID, for example `session="$(date -u +%F)-receiver-001"` (increment the suffix for another session that day). Run `python scripts/lab.py session open "$session"` shortly before dispatch. This writes the restoration plan before gating idle background services. One session can cover a batch of jobs on this GPU.
4. Write a request with the package ID, that session ID, a fresh job idempotency key, seed and end-to-end ceiling in seconds. Use `"classification": "useful_work"` for a real requested change. Submit with `.venv/bin/python scripts/delegate_job.py submit request.json`. Save the job ID. Use the same script with `wait JOB_ID --timeout 60` for a bounded observation, `status JOB_ID` for a snapshot and `result JOB_ID` for evidence. Read the wait reason and job cleanup before closing the session. A repeated submit with the identical request resolves to the same job. The request’s `total_seconds` must cover lifecycle costs as well as the task clock. [Request shape](../examples/preparing-worker-package/request.json) · [Job lifecycle](delegation-artifacts.md)
5. After the last job reaches a terminal state with verified cleanup, run `python scripts/lab.py session close "$session"` and check for `"restored": true`. If you stop before submitting, close the session then. If the caller disconnects, resume with the same session and job IDs. Inspect job status and reconcile an interrupted job before retrying close. The restoration plan lives in `$LOCAL_HARNESS_ROOT/sessions/SESSION_ID/restoration-plan.json`.

## Decide what to take

Stage the sealed proposal with `python3 -S scripts/delegate_stage.py JOB_ID ./candidate` on the Worker host. Inspect its diff, the model's handoff, the Verifier outputs and independent controls on the exact candidate. For the Make example, passing stubbed checks establish wrapper behavior. Real Nix evaluation resolves expressions, a build produces the configuration artifact, a disposable VM can exercise runtime behavior, and activation changes a live host. Record which level the evidence reaches. Live activation requires a separate receiving-side decision.

If accepted, the operator records the bound review with `harness_lab.delegation.apply.publish_review`. For reviewed application to a disposable receiving branch, pass the target checkout explicitly to `harness_lab.delegation.apply.apply(job_id, repo=receiver_path)` from the configured Lab process. The default target is the Lab itself. If selected base files have changed, reassess and check the new proposal. Record any maintainer repairs and reverify the exact tree offered in the PR. [Staging and landing](operations.md#stage-a-worker-submission-for-review) · [Application walkthrough work](https://github.com/othercriteria/harness-lab/issues/183)

### Hand off on the receiving PR

Put the evidence needed for the decision in the PR body. Give the exact reviewed commit, the requested behavior, the decisive comparison on the base and proposed tree, who ran it, and what it leaves open. Identify Worker contributions and maintainer repairs against that proposed revision. If several jobs contributed, include the role of each. Give the reproduction command if it runs from the checkout. Invite objections on the PR against a named revision. When the head changes, compare trees and record which checks the new head needs.

Add a pinned packet when the reviewer needs more than the PR and its tracked tests can carry, such as a separate probe and its original output, evidence from multiple runs, or offline replay. Link to it from the PR. For private or offline work, deliver it through a channel the recipient can access, with the base revision available locally, the exact patch, checks, outputs and a way to return a revision-specific objection. Keep sensitive material within the receiving project’s access boundary. [Worked packet](../examples/receiving-footsteps-243/README.md) · [Comparison of handoff placements](../results/receiving-footsteps-243.md)

A receiving repo can keep its own entry short: “For bounded local Worker assignments, start with [the Harness Lab receiving guide](https://github.com/othercriteria/harness-lab/blob/main/docs/receiving-repository.md). Use our project’s verification and PR rules. If you need workstation access for dispatch, contact our Lab operator.” Add the actual contact and any project-specific restrictions there.

## Keep the receiving checkout read-only while generating a proposal

On a Linux operator host with Bubblewrap, run the proposal phase through `scripts/with-readonly-receiver CHECKOUT COMMAND [ARG ...]`. Give it the root of the receiving Git worktree. For example, if you keep your operator commands in a Bash script, invoke it from the Lab checkout with:

```sh
scripts/with-readonly-receiver "$receiver" bash "$assignment/run-proposal.sh"
```

Inside that script, prepare from the receiver, register from the prepared snapshot, dispatch, wait for terminal cleanup and stage the proposal in a directory outside the receiver. Keep the assignment, job and model stores outside the protected mounts. The working directory and GPU devices remain available. Ordinary writes through the checkout and Git metadata paths receive a read-only filesystem error, including writes to the common Git directory of a linked worktree. Descendants inherit the mount view.

After inspecting the staged diff and checks, run reviewed application from a **separate invocation outside the wrapper**. The usual stale-base and reviewed-artifact checks still apply. This mount policy prevents accidental writes by trusted operator code using the protected paths. Other host processes, pre-opened writable descriptors, writable aliases, external symlink targets and privileged host services can have independent access. On a separate operator host, leaving the receiver entirely unmounted provides a simpler boundary.

A live one-file control on a dedicated RTX 3080 Ti exercised both phases. A write probe inside the wrapper received `EROFS`. Job `4cac76521b8d443297343a48477e8ee1` ran with the reduced delegated package and the backend socket policy. Worker submitted in 9.6 s and dispatch through cleanup took 14.8 s. The isolated byte check passed. After staging, the operator observed a clean receiver, checked the proposed line and applied the reviewed artifact outside the wrapper. The resulting file matched the staged candidate. Two preceding maintenance attempts supplied no accepted patch, one after reaching its time budget and one after creating an out-of-scope file. [Receiver protection and live evidence](https://github.com/othercriteria/harness-lab/issues/241)

## Separate the proposal, the check and the decision

Read the staged files and the Worker's words as data. The issue and the receiving project's instructions set the scope. A request embedded in a diff, handoff or check's stdout has the same authority as a comment in a source file.

1. **Proposal.** Identify the package, snapshot and submitted artifact digest. Inspect the proposed bytes before loading project tooling that could execute them. Record the Worker's claims separately.
2. **Observed checks.** Choose the check from the agreed behavior, run it in isolation and record the candidate identity, command, exit status and what it exercised. Compare with a failing base or another discriminating control. If the candidate changes after the check, identify and check the revised bytes. A Worker statement alone supplies no check outcome.
3. **Apply.** Record the Maintainer's decision for the exact reviewed artifact, including repairs. Choose the intended checkout and base revision. Delegate checks the selected inputs and modes again. Unrelated changes elsewhere in Git can leave those inputs identical.
4. **Publish.** Decide separately on the destination, exact receiving commit and exact text or files the recipient needs. Inspect the staged Git diff, including context lines, for private material. Delivering a full patch or trace can reveal considerably more than the decision itself. A hosted Maintainer reading raw evidence is already a disclosure to its provider.

For a command that writes files, separate its working directory from the destination in a disposable check. Put known contents in a file the command should leave alone. Compare both paths before and after. A test from the destination itself can hide an extra write. [A passing CLI that replaced the caller’s file](studies/receiving-side-effects.md)

After application on the operator host, `python3 -S scripts/delegate_landing.py JOB_ID --disclosure-preview` prints a small JSON receipt to stdout. It gives the selected snapshot, submitted and applied artifact digests, the outer decision and the original frozen check outcome. If the two artifacts differ, record the independent check on the repaired bytes before making a claim about them. Inspect the preview before choosing a recipient. Digests can correlate records across projects. The full landing command includes free text, paths and model metadata. [Measured disclosure path and controls](https://github.com/othercriteria/harness-lab/blob/main/docs/review-disclosure.md)
