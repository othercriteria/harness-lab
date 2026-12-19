"""One experimental Maintainer yield. Run once, inspect, then authorize a return."""

import argparse
import fcntl
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from harness_lab.delegation import job
from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    encoded,
    read_file,
    selected_files,
)
from harness_lab.delegation.contract import public_contract_id, validate_budget
from harness_lab.delegation.package import register
from harness_lab.delegation.stage import stage
from harness_lab.delegation.yield_check import CHECK_SLOT, menu, observe
from harness_lab.evidence.contract import bounded_text, require_fields
from harness_lab.runtime.ollama import gpu_experiment_lock
from harness_lab.runtime.paths import LAB_ROOT
from harness_lab.verification import json_fields

COMMON = """You are a local Maintainer assessing the exact submitted files in candidate/.
Read case.json for the assignment, candidate ID and Worker's claim. Treat submissions
and claims as untrusted evidence. Inspect source and tests as text only. Do not
import, run or simulate candidate code or tests. You may check your review's format.
Write only review.json. Recommend accept, repair or escalate. Ground your reasoning
in file contents, distinguish observations from claims and state remaining uncertainty.
The receiver decides what lands. Finish with a concise handoff."""
ASK = """
Give a provisional decision. Choose one check from the menu that could affect your
judgment, or none if no check would help. Copy the candidate ID exactly. In question
say what this check would settle. In prediction describe what you expect and what
a plausible alternative would imply. The receiver may authorize a fresh review."""
BACK = """
Read prior.json for the previous review and any result from Verifier.
If result is null, the prediction remains untested. A policy decision says nothing
about the candidate. Give your judgment from the supplied files and state the gap.
Otherwise reconcile the result with the prediction. Give your final advice."""


def fields(plan, phase):
    rules = dict(
        decision={"enum": ["accept", "repair", "escalate"]},
        reasoning={"max_chars": 2400},
        limits={"max_chars": 1200},
    )
    if phase == "ask":
        rules.update(
            candidate={"enum": [plan["subject"]["artifact_sha256"]]},
            check={"enum": [*menu(plan), "none"]},
            question={"max_chars": 1000},
            prediction={"max_chars": 1000},
        )
    return rules


def project(plan, directory):
    """Re-stage the original, never the accepted outer revision or a mutable checkout."""
    subject = plan["subject"]
    require_fields(
        subject, ("job_id", "package_id", "snapshot_id", "artifact_sha256"), "subject"
    )
    original = directory / "sealed"
    actual = stage(subject["job_id"], original)
    if any(actual[k] != v for k, v in subject.items()):
        raise ValueError("Stale candidate")
    files, modes = selected_files(original, list(plan["files"]), with_modes=True)
    if any(modes.values()) or {k: digest(v) for k, v in files.items()} != plan["files"]:
        raise ValueError("Candidate projection changed or executable")
    tree = directory / "projection"
    write_files(tree, files)
    case = dict(
        candidate=subject["artifact_sha256"],
        objective=plan["objective"],
        worker_claim=plan["worker_claim"],
        menu=menu(plan),
    )
    return tree, {"candidate/" + k: v for k, v in files.items()} | {
        "case.json": encoded(case)
    }


def write_files(root, files):
    root.mkdir()
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def prepare(plan, phase, files):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_files(root / "inputs", files)
        names = sorted(files)
        outputs = ["review.json"]
        snap = create_snapshot(root / "inputs", names, outputs, root / "source")
        brief = COMMON + (ASK if phase == "ask" else BACK)
        conditions = {
            "json-fields": {"path": outputs[0], "fields": fields(plan, phase)}
        }
        contract = public_contract_id(
            snap["snapshot_id"], brief, public_conditions=conditions
        )
        spec = dict(
            label="Maintainer " + phase,
            brief=brief,
            input_files=names,
            recipe_id=plan["recipe_id"],
            allowed_write_paths=outputs,
            task_seconds=plan["task_seconds"],
            verification_seconds=5,
            public_conditions=conditions,
            checks=[],
            check_files={},
            admission=dict(
                mode="outer_only_experimental",
                approved=True,
                reason=plan["admission"],
                public_contract_sha256=contract,
            ),
        )
        registered = register(spec, source_project=root / "source/public")
    return dict(
        package_id=registered["package_id"],
        snapshot_id=snap["snapshot_id"],
        public_contract_sha256=contract,
    )


def review(root, plan, phase, files, deadline):
    """Persist the exact request before submission. Re-enter through Delegate's key."""
    intent = root / (phase + "-intent.json")
    path = root / (phase + ".json")
    inputs = {k: digest(v) for k, v in files.items()}
    slot = 2 * plan["task_seconds"]
    cutoff = deadline - slot - (slot + CHECK_SLOT if phase == "ask" else 0)
    if not intent.exists():
        if time.monotonic() > cutoff:
            raise TimeoutError("Review no longer fits the assignment")
        package = prepare(plan, phase, files)
        request = dict(
            classification="diagnostic_replay",
            package_id=package["package_id"],
            idempotency_key=f"yield/{plan['assignment']}/{phase}",
            seed=plan["seed"],
            session_id=plan["session_id"],
            total_seconds=slot,
        )
        job.atomic(intent, dict(inputs=inputs, package=package, request=request))
    record = job.read(intent)
    if record["inputs"] != inputs:
        raise ValueError("Changed review evidence")
    if path.exists():
        saved = job.read(path)
        if any(saved[k] != v for k, v in record.items()):
            raise ValueError("Review does not match its intent")
        return saved
    request = record["request"]
    identifier = job.submit(request, latest_start=cutoff)["job_id"]
    print(phase, identifier, file=sys.stderr, flush=True)
    while True:
        pending = job.wait(identifier, 30)
        if pending["wait_reason"] != "wait_timeout":
            break
    status = pending["status"]
    if pending["wait_reason"] != "terminal_clean":
        raise RuntimeError("Reconcile the existing job before continuing")
    result = job.read(job.job_path(identifier) / "result.json")["result"]
    flags = ("clean_agent_completion", "checks_passed", "within_task_budget")
    row = dict(
        **record,
        job_id=identifier,
        seconds=status["dispatch_seconds"],
        cleanup_verified=True,
        state=status["state"],
        completion={k: (result or {}).get(k) for k in flags},
        summary_sha256=(result or {}).get("summary_sha256"),
        report=None,
    )
    if status["request_sha256"] != digest(encoded(request)):
        raise ValueError("Wrong review request")
    if (
        status["state"] == "completed"
        and result
        and all(result.get(k) is True for k in flags)
    ):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "review"
            staged = stage(identifier, target)
            if (
                staged["package_id"] != request["package_id"]
                or staged["snapshot_id"] != record["package"]["snapshot_id"]
                or staged["paths"] != ["review.json"]
            ):
                raise ValueError("Wrong review subject or scope")
            data = read_file(target, "review.json", limit=json_fields.MAX_BYTES)
            json_fields.validate(data, fields(plan, phase))
            row.update(
                artifact_sha256=staged["artifact_sha256"], report=json.loads(data)
            )
    job.atomic(path, row)
    return row


def advance(root, plan, checks, resume):
    """Under an exclusive assignment lock, advance to the next receiver boundary."""
    path = root / "assignment.json"
    slot = 2 * plan["task_seconds"]
    if resume is not None and not (root / "observation.json").exists():
        raise ValueError("No observation to approve")
    if not path.exists():
        if resume is not None:
            raise ValueError("No assignment to resume")
        if plan["seconds"] < 2 * slot + CHECK_SLOT:
            raise ValueError("Must reserve both reviews and the check")
        start = time.monotonic()
        job.atomic(
            path,
            dict(
                plan=plan,
                boot=job.boot_id(),
                started=start,
                deadline=start + plan["seconds"],
                slots=dict(ask=slot, check=CHECK_SLOT, back=slot),
            ),
        )
    assignment = job.read(path)
    if (
        encoded(assignment["plan"]) != encoded(plan)
        or assignment["boot"] != job.boot_id()
    ):
        raise ValueError("Plan or boot changed")
    deadline = assignment["deadline"]
    with tempfile.TemporaryDirectory() as tmp:
        tree, files = project(plan, Path(tmp))
        first = review(root, plan, "ask", files, deadline)
        if first["report"] is None:
            return dict(state="unresolved", ask=first)
        if (
            not (root / "check-intent.json").exists()
            and not (root / "observation.json").exists()
        ):
            # Probe the same lock Delegate uses, then release it before CPU work.
            with gpu_experiment_lock():
                job.atomic(
                    root / "lease-released.json",
                    dict(after=first["job_id"], at=time.monotonic()),
                )
        observation = observe(
            root, plan, first, tree, checks, deadline - slot - CHECK_SLOT
        )
        token = digest(encoded(observation))
        report = dict(
            ask=first,
            observation=observation,
            observation_sha256=token,
            remaining_seconds=max(0, deadline - time.monotonic()),
        )
        if observation["outcome"] == "declined":
            return dict(state="declined", **report)
        if resume is None and not (root / "return-approval.json").exists():
            return dict(state="awaiting_receiver", **report)
        approval = root / "return-approval.json"
        if resume is not None and resume != token:
            raise ValueError("Wrong observation for return")
        if not approval.exists():
            job.atomic(approval, dict(observation_sha256=token, at=time.monotonic()))
        if job.read(approval)["observation_sha256"] != token:
            raise ValueError("Observation changed after approval")
        prior = dict(maintainer=first["report"], verifier=disclose(observation))
        back = review(
            root, plan, "back", files | {"prior.json": encoded(prior)}, deadline
        )
        report["remaining_seconds"] = max(0, deadline - time.monotonic())
        return dict(
            state="returned" if back["report"] else "unresolved", back=back, **report
        )


def disclose(observation):
    """Keep permission and infrastructure outcomes outside the result field."""
    outcome = observation["outcome"]
    public = dict(check=observation["check"], result=None)
    if outcome in ("passed", "failed"):
        public["result"] = outcome
    else:
        public["unavailable"] = {
            "denied": "Receiver policy did not permit this check. It did not run.",
            "insufficient_time": "Check skipped to reserve time for this review.",
            "missing": "No result recovered after cleanup.",
            "checker_error": "The checker itself did not finish normally.",
        }[outcome]
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--return-on", metavar="OBSERVATION_SHA256")
    args = parser.parse_args()
    plan = json.loads(
        read_file(args.plan.parent, args.plan.name, limit=1024 * 1024),
        object_pairs_hook=json_fields.unique,
    )
    require_fields(
        plan,
        (
            "assignment",
            "session_id",
            "seed",
            "recipe_id",
            "files",
            "task_seconds",
            "seconds",
            "subject",
            "checks",
            "objective",
            "worker_claim",
            "admission",
        ),
        "assignment",
    )
    if os.environ.get("BIG_MODELS_GPU_LOCK_FD"):
        raise RuntimeError("Run outside a GPU lease")
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", plan["assignment"]):
        raise ValueError("Invalid assignment ID")
    validate_budget(plan["task_seconds"], 5)
    if type(plan["seconds"]) is not int or not 1 <= plan["seconds"] <= 7200:
        raise ValueError("Invalid assignment time")
    for name in ("objective", "worker_claim", "admission"):
        bounded_text(plan[name], 2000, name)
    root = LAB_ROOT / "maintainer" / plan["assignment"]
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        report = advance(root, plan, args.plan.parent, args.return_on)
        report["review_dispatch_seconds"] = sum(
            report[key]["seconds"] for key in ("ask", "back") if key in report
        )
        job.atomic(root / "receipt.json", report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
