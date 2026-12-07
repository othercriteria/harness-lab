# Delegate a first change from another repository

Start in the repository that would take the patch. Read its contributor or agent instructions, pick a public commit and choose one observable behavior its maintainer cares about. The receiving maintainer owns the eventual PR decision. A Harness Lab operator can run the GPU job for them.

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

For example, at the linked nixos-config revision, `make check-unbound` can print success after a failure. A suitably small assignment covers exit status, call order and the success message. An independent check can run the target with GNU Make and a stand-in for `nix`. Exercise generation failure (skip validation), validation failure, and success (validate the generated path), including a nondefault `HOST`. Record exit status, calls and output. Run the same check on the base and the candidate. The default verifier's tool set lacks GNU Make. Arrange a separate isolated evaluator with Make for this check, or hand the plan back with verification pending. A candidate Makefile can execute code even during parsing. [Pinned Makefile](https://github.com/othercriteria/nixos-config/blob/f98b9a80acff89dd2dac8bbc20ef74234e8700d2/Makefile#L311) · [Evaluator boundary](isolation.md)

From the Lab root, set `receiver` to the absolute path of that clean nixos-config checkout and reuse `scratch` from above. This preview freezes one public file without running it. Substitute your own paths and brief for a different assignment.

```sh
git -C "$receiver" rev-parse HEAD
git -C "$receiver" status --short
python3 -S - "$receiver" "$scratch" <<'PY'
from pathlib import Path
import sys
from harness_lab.delegation.artifacts import create_snapshot
from harness_lab.delegation.package import public_contract_id, task_text

repo, out = map(Path, sys.argv[1:])
brief = ("Make check-unbound propagate generation and validation failures. Skip validation "
         "if generation fails. Keep the success message for successful checks and preserve "
         "HOST selection. Report which paths you exercised.")
snapshot = create_snapshot(repo, ["Makefile"], ["Makefile"], out / "source")
(out / "task.md").write_text(task_text(brief, snapshot))
(out / "brief.txt").write_text(brief)
print(snapshot["snapshot_id"], public_contract_id(snapshot["snapshot_id"], brief))
PY
cat "$scratch/task.md"
```

At the example commit the snapshot begins `8bb838cf` and the contract for the brief above begins `8f48a904`. Changing the brief changes the contract even when the input bytes stay the same. Check the complete edit scope in `task.md`. Send the operator the receiver URL/commit, brief, input and write lists, snapshot/contract IDs, proposed check, runtime it needs and any limits on what can be claimed. This is a useful stopping point for a receiving agent without a configured Lab host.

## Dispatch on a configured workstation

The supported live runner is the Lab's delegated-job runner. Once per workstation the operator needs the pinned Linux environment and Python dependencies, model weights and backend matching the recipe, a working networkless Worker sandbox and separate evaluator, and configured bulk storage. Run `./lab doctor` in the Lab dev shell to inspect local prerequisites. For each GPU session the operator supplies its active ID, exclusive GPU availability and a recorded service restoration plan. A receiver can do the CPU steps while the operator resolves a missing prerequisite. [Workstation setup and session operations](operations.md#environment)

1. On the operator host, reconstruct the preview from the pinned public source. Prepare a spec using the example's fields, the **exact** brief and new contract hash, the selected recipe and budgets, and the reviewer-owned private check files at local paths. Select checks the isolated runtime can execute. Record any additional acceptance check and where it will run. Record the actual admission decision under the project's policy. [Spec and admission practices](delegate-preparation.md)
2. Register from a Python process in the Lab root using its configured `.venv/bin/python` and `harness_lab.delegation.package.register(spec, source_project=source)`, where `spec` is the parsed spec dictionary and `source` is the Path to the reconstructed `source/public` directory. Save the returned `package_id`. The register CLI's default source is the Lab checkout.
3. Write a fresh request with that package ID, the operator's active session ID, a fresh idempotency key for the job, a seed and an end-to-end ceiling in seconds. Use `"classification": "useful_work"` for a real requested change. Submit with `.venv/bin/python scripts/delegate_job.py submit request.json`. Use the same script with `status JOB_ID` and `result JOB_ID`. Save the job ID and result location. [Request shape](../examples/preparing-worker-package/request.json) · [Job lifecycle](delegation-artifacts.md)

## Decide what to take

Stage the sealed proposal with `python3 -S scripts/delegate_stage.py JOB_ID ./candidate` on the Worker host. Inspect its diff, the model's handoff, the Verifier outputs and independent controls on the exact candidate. For the Make example, passing stubbed checks establish wrapper behavior. Real Nix evaluation resolves expressions, a build produces the configuration artifact, a disposable VM can exercise runtime behavior, and activation changes a live host. Record which level the evidence reaches. Live activation requires a separate receiving-side decision.

If accepted, the operator records the bound review with `harness_lab.delegation.apply.publish_review`. For reviewed application to a disposable receiving branch, pass the target checkout explicitly to `harness_lab.delegation.apply.apply(job_id, repo=receiver_path)` from the configured Lab process. The default target is the Lab itself. If selected base files have changed, reassess and check the new proposal. Record any maintainer repairs and reverify the exact tree offered in the PR. [Staging and landing](operations.md#stage-a-worker-submission-for-review) · [Application walkthrough work](https://github.com/othercriteria/harness-lab/issues/183)

### Hand off on the receiving PR

Put the evidence needed for the decision in the PR body. Give the exact reviewed commit, the requested behavior, the decisive comparison on the base and proposed tree, who ran it, and what it leaves open. Identify Worker contributions and maintainer repairs against that proposed revision. If several jobs contributed, include the role of each. Give the reproduction command if it runs from the checkout. Invite objections on the PR against a named revision. When the head changes, compare trees and record which checks the new head needs.

Add a pinned packet when the reviewer needs more than the PR and its tracked tests can carry, such as a separate probe and its original output, evidence from multiple runs, or offline replay. Link to it from the PR. For private or offline work, deliver it through a channel the recipient can access, with the base revision available locally, the exact patch, checks, outputs and a way to return a revision-specific objection. Keep sensitive material within the receiving project’s access boundary. [Worked packet](../examples/receiving-footsteps-243/README.md) · [Comparison of handoff placements](../results/receiving-footsteps-243.md)

A receiving repo can keep its own entry short: “For bounded local Worker assignments, start with [the Harness Lab receiving guide](https://github.com/othercriteria/harness-lab/blob/main/docs/receiving-repository.md). Contact our Lab operator for dispatch. Follow this repo's verification and PR rules.” Add the actual contact and any project-specific restrictions there.
