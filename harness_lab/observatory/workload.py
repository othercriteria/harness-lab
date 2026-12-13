"""Score outer-owned workload receipts for the CLI and Observatory."""

import math


def score(episode):
    """Time through the decisive verdict, or deficits at the end of observation."""
    quotas = episode["quotas"]
    if not quotas or any(type(n) is not int or n <= 0 for n in quotas.values()):
        raise ValueError("Each task must have a positive integer pass quota")
    counts = dict.fromkeys(quotas, 0)
    budget = episode["budget_s"]
    end = episode["observed_s"]
    if (
        not all(type(x) in (int, float) and math.isfinite(x) for x in (budget, end))
        or budget <= 0
        or end < 0
    ):
        raise ValueError("Invalid workload clock")
    previous = 0
    attempts = 0
    filled_at = None
    references = set()
    for row in episode["attempts"]:
        task = row["task"]
        if row.get("run") is not None:
            reference = (row["run"], row.get("trial"))
            if reference in references:
                raise ValueError("Repeated workload attempt reference")
            references.add(reference)
        if task not in quotas:
            raise ValueError("Unknown workload task")
        offsets = [
            row[field]
            for field in ("dispatch_offset_s", "pilot_return_offset_s", "verdict_s")
            if row.get(field) is not None
        ]
        if any(
            type(n) not in (int, float) or not math.isfinite(n) or not 0 <= n <= end
            for n in offsets
        ) or offsets != sorted(offsets):
            raise ValueError("Attempt phase times must follow the episode clock")
        verdict = row.get("verdict_s")
        if verdict is None and row.get("passed") is None:
            continue
        if "review" in row:
            review = row["review"]
            if not isinstance(review, dict) or review.get(
                "full_acceptance"
            ) is not row.get("passed"):
                raise ValueError("Verdict differs from the outer review")
            if (
                not row.get("raw_summary_sha256")
                or review.get("raw_summary_sha256") != row["raw_summary_sha256"]
            ):
                raise ValueError("Review belongs to a different trial summary")
        if type(row.get("passed")) is not bool:
            raise ValueError("Unknown task or non-boolean acceptance")
        if (
            type(verdict) not in (int, float)
            or not math.isfinite(verdict)
            or not previous <= verdict <= end
        ):
            raise ValueError("Verdicts must use one chronological episode clock")
        previous = verdict
        if verdict > budget or filled_at is not None:
            continue
        attempts += 1
        if row["passed"] and counts[task] < quotas[task]:
            counts[task] += 1
            if counts == quotas:
                filled_at = verdict
    return {
        "time_to_quota_s": filled_at,
        "observed_s": end,
        "verdicts_in_budget_through_stop": attempts,
        "accepted_toward_quota": counts,
        "deficits": {task: target - counts[task] for task, target in quotas.items()},
    }


def project(packet, valid_id):
    """Read one atomic outer receipt. Only an explicit timed verdict earns credit."""
    episodes = []
    for episode in packet["episodes"]:
        rows = []
        result = score(episode)
        for attempt in episode["attempts"]:
            task = attempt["task"]
            verdict = attempt.get("verdict_s")
            passed = attempt.get("passed")
            if verdict is not None:
                state = "accepted" if passed else "rejected"
                if verdict > episode["budget_s"]:
                    state += " after deadline"
            elif attempt.get("pilot_return_offset_s") is not None:
                state = "awaiting review"
            else:
                state = "dispatched"
            row = {
                k: attempt.get(k)
                for k in (
                    "seed",
                    "dispatch_offset_s",
                    "pilot_return_offset_s",
                    "verdict_s",
                )
            }
            run = attempt.get("run")
            trial = attempt.get("trial")
            if run is not None and not valid_id(run):
                raise ValueError("Invalid workload run ID")
            if trial is not None and (not run or not valid_id(trial)):
                raise ValueError("Invalid workload trial ID")
            if passed is False and isinstance(attempt.get("review"), dict):
                row["review_reason"] = attempt["review"].get("rationale")
            rows.append(dict(row, task=task, state=state, run=run, trial=trial))
        reason = episode.get("stop_reason")
        if reason == "all_quotas_filled" and result["time_to_quota_s"] is None:
            raise ValueError("Completion receipt has unfilled quotas")
        if result["time_to_quota_s"] is not None:
            state = "quotas filled"
        elif episode["observed_s"] >= episode["budget_s"]:
            state = "budget expired"
        elif reason:
            state = reason.replace("_", " ")
        elif rows:
            state = (
                "awaiting review"
                if rows[-1]["state"] == "awaiting review"
                else "running"
            )
        else:
            state = "queued"
        episodes.append(
            dict(
                name=episode["name"],
                profile=episode.get("profile"),
                clock=episode["clock"],
                opened=episode.get("opened"),
                quotas=episode["quotas"],
                budget_s=episode["budget_s"],
                state=state,
                stop_reason=reason,
                attempts=rows,
                **result,
            )
        )
    if not episodes:
        raise ValueError("No workload episodes")
    return {
        "episodes": episodes,
        "rule": packet.get("rule"),
        "seeds": packet.get("seeds"),
    }
