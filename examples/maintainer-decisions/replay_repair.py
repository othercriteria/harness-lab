"""Read the published #217 rehearsal offline. Never execute a submitted patch."""

import json
from datetime import datetime
from pathlib import Path

RESULT = Path(__file__).resolve().parents[2] / "results/commission-repair-217.json"
ADVICE = (
    "\nLocal Maintainer suggestion for the original candidate, subject to your own "
    "inspection. Keep the scope above. The original packet prefix candidate/ is absent here.\n"
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(report):
    """Check the recorded links and account for all jobs, including rejected ones."""
    plan, jobs = report["plan"], report["jobs"]
    roles = ("parent", "child", "return")
    require(
        {f"{p}-{role}" for p in ("a", "b") for role in (*roles, "direct")} == set(jobs)
        and len({job["job_id"] for job in jobs.values()}) == len(jobs),
        "Missing or reused job",
    )
    limits = plan["limits"]
    require(
        [sum(limits[role][i] for role in roles) for i in range(3)] == limits["direct"],
        "Unequal branch allowances",
    )
    summaries = []
    for pair in ("a", "b"):
        parent, child, back, direct = (
            jobs[f"{pair}-{role}"] for role in (*roles, "direct")
        )
        require(
            parent["subject"] == plan["source"]
            and parent["decision"]["action"] == "repair"
            and child["commissioned_by"] == parent["job_id"]
            and child["commission_sha256"] == parent["artifact_sha256"]
            and child["brief"]
            == direct["brief"] + ADVICE + parent["decision"]["next"] + "\n"
            and parent["decision"]["next"] in back["observation"],
            "Commission does not match the original decision",
        )
        start = report["work_snapshot"]
        require(child["seed"] == direct["seed"], "Unpaired Worker seeds")
        for worker in (direct, child):
            require(
                worker["starting_job"] == plan["source"]["job_id"]
                and worker["starting_artifact_sha256"]
                == plan["source"]["artifact_sha256"]
                and worker["snapshot_id"] == start["snapshot_id"]
                and worker["allowed_write_paths"]
                == start["contract"]["allowed_write_paths"],
                "Worker start or edit scope changed",
            )
        require(
            back["resumes_job"] == parent["job_id"]
            and back["subject"]
            == {
                key: child[key]
                for key in ("job_id", "package_id", "snapshot_id", "artifact_sha256")
            },
            "Return does not concern the commissioned revision",
        )
        for route, path, worker in (
            ("direct", ("direct",), direct),
            ("commission", roles, child),
        ):
            steps = [jobs[f"{pair}-{role}"] for role in path]
            elapsed = 0
            verification = 0
            gap = 0
            end = None
            for role, step in zip(path, steps, strict=True):
                duration = step["seconds"]["dispatch"]
                check_time = step["seconds"]["verification_within_task"]
                task_time = step["seconds"]["task"]
                require(
                    step["cleanup"] is True
                    and 0 <= check_time <= task_time <= duration <= limits[role][0]
                    and task_time <= limits[role][1]
                    and check_time <= limits[role][2],
                    "Unclosed or over-budget step",
                )
                if end is not None:
                    interval = (
                        datetime.fromisoformat(step["submitted_at"]) - end
                    ).total_seconds()
                    require(interval >= 0, "Overlapping steps")
                    gap += interval
                end = datetime.fromisoformat(step["completed_at"])
                elapsed += duration
                verification += check_time
            summaries.append(
                {
                    "pair": pair,
                    "route": route,
                    "checks": [c["passed"] for c in worker["checks"]],
                    "repair_usable": worker["repair_usable"],
                    "worker_review": worker["outer_review"]["disposition"],
                    "return_action": None
                    if worker is direct
                    else back["decision"]["action"],
                    "return_review": None
                    if worker is direct
                    else back["outer_review"]["disposition"],
                    "dispatch_seconds": round(elapsed, 2),
                    "verification_within_dispatch_seconds": round(verification, 2),
                    "between_jobs_seconds": round(gap, 2),
                }
            )
    return summaries


if __name__ == "__main__":
    for row in compare(json.loads(RESULT.read_bytes())):
        print(json.dumps(row))
