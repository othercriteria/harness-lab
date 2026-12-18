"""Prepare one advisory step from an operator's plan. Never dispatch or apply it."""

import argparse
import json
import tempfile
from pathlib import Path

from harness_lab.delegation.artifacts import digest, load_snapshot, read_file
from harness_lab.delegation.contract import public_contract_id
from harness_lab.delegation.job import RUNS, STORE
from harness_lab.delegation.stage import stage

from .first_read import HERE, binding, prepare_step, project, resume


def sealed_opinion(job, package, *, store):
    """Accept only a clean, checked submission from the caller's pinned package."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "candidate"
        receipt = stage(job, target, store=store)
        closed = store / "jobs" / job
        result = json.loads(read_file(closed, "result.json"))["result"]
        if (
            receipt["package_id"] != package
            or json.loads(read_file(closed, "state.json"))["state"] != "completed"
            or receipt["paths"] != ["first.json"]
            or not all(
                result.get(k) is True
                for k in (
                    "clean_agent_completion",
                    "checks_passed",
                    "within_task_budget",
                )
            )
        ):
            raise ValueError("No usable first read from the requested package")
        root = store / "packages" / package
        snapshot, visible = load_snapshot(root / "source")
        admission = json.loads(read_file(root, "package.json", limit=4 * 1024 * 1024))[
            "admission"
        ]
        if (
            snapshot["contract"]["allowed_write_paths"] != ["first.json"]
            or any(snapshot["contract"]["executable_bits"].values())
            or snapshot["snapshot_id"] != receipt["snapshot_id"]
            or admission["public_contract_sha256"]
            != public_contract_id(
                snapshot["snapshot_id"], (HERE / "first.md").read_text()
            )
        ):
            raise ValueError("Unexpected first read scope")
        return (
            binding(visible),
            read_file(target, "first.json", limit=32768),
            receipt["artifact_sha256"],
        )


def prepare(
    direct, plan, output, *, recipe, reason, after=None, store=STORE, runs=RUNS
):
    """The plan and direct directory are private inputs supplied by the caller."""
    output = output.resolve()
    if any(output.is_relative_to(root.resolve()) for root in (store, runs, direct)):
        raise ValueError("Choose a new directory outside the stores and direct case")
    subject = json.loads(read_file(direct, "subject.json"))
    snapshot, files = load_snapshot(direct / "source")
    if "observation.txt" in files:
        raise ValueError(
            "Use a direct packet without an observation for a choice of checks"
        )
    if (
        not isinstance(plan, dict)
        or plan.keys() != {"review_snapshot_id", "menu", "withheld", "observations"}
        or not isinstance(plan["withheld"], list)
        or not all(
            isinstance(path, str) and path.startswith("candidate/") and path in files
            for path in plan["withheld"]
        )
        or len(set(plan["withheld"])) != len(plan["withheld"])
        or not isinstance(plan["menu"], dict)
        or not isinstance(plan["observations"], dict)
        or not all(
            isinstance(value, str) and value.strip()
            for value in plan["observations"].values()
        )
    ):
        raise ValueError("Invalid private observation plan")
    if (
        plan["review_snapshot_id"] != snapshot["snapshot_id"]
        or subject["review_snapshot_id"] != snapshot["snapshot_id"]
    ):
        raise ValueError("Plan concerns different review inputs")
    if any(snapshot["contract"]["executable_bits"].values()):
        raise ValueError("This text-only rehearsal does not preserve executable bits")
    options = dict(menu=plan["menu"], withheld=plan["withheld"])
    if set(plan["observations"]) != set(plan["menu"]):
        raise ValueError("Observation menu mismatch")
    link = {
        "subject": subject,
        "plan_sha256": digest(json.dumps(plan, sort_keys=True).encode()),
    }
    if after is None:
        packet = project(files, **options)
        menu = plan["menu"]
    else:
        job, package, expected_plan = after
        if link["plan_sha256"] != expected_plan:
            raise ValueError("Observation plan changed")
        expected, raw, artifact = sealed_opinion(job, package, store=store)
        packet = resume(
            files,
            **options,
            expected_binding=expected,
            response=raw,
            observations=plan["observations"],
        )
        link["first"] = dict(job=job, package=package, artifact_sha256=artifact)
        menu = None
    spec = prepare_step(
        output, packet, case=subject["case"], recipe=recipe, reason=reason, menu=menu
    )
    link["public_contract_sha256"] = spec["admission"]["public_contract_sha256"]
    link["snapshot_id"] = load_snapshot(output / "source")[0]["snapshot_id"]
    (output / "sequence.json").write_text(json.dumps(link, indent=2) + "\n")
    return link


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direct", type=Path, help="prepared direct review directory")
    parser.add_argument(
        "plan", type=Path, help="private observation plan from the receiver"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--recipe-id", required=True)
    parser.add_argument("--admit-experimental", required=True, metavar="REASON")
    parser.add_argument(
        "--after", nargs=3, metavar=("FIRST_JOB", "FIRST_PACKAGE", "PLAN_SHA256")
    )
    args = parser.parse_args()
    link = prepare(
        args.direct,
        json.loads(args.plan.read_bytes()),
        args.output,
        recipe=args.recipe_id,
        reason=args.admit_experimental,
        after=args.after,
    )
    print(json.dumps(link, indent=2))


if __name__ == "__main__":
    main()
