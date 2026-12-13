"""Score chronological verdicts against per-task quotas using only the standard library."""

import argparse
import json
import math
from pathlib import Path


def score(episode):
    """Time through the decisive verdict, or deficits at the end of observation."""
    quotas = episode["quotas"]
    if not quotas or any(type(n) is not int or n <= 0 for n in quotas.values()):
        raise ValueError("Each task must have a positive integer pass quota")
    counts = dict.fromkeys(quotas, 0)
    budget = episode["budget_s"]
    end = episode["observed_s"]
    if not all(math.isfinite(x) and x > 0 for x in (budget, end)):
        raise ValueError("Expected positive finite clock values")
    previous = 0
    attempts = 0
    filled_at = None
    for row in episode["attempts"]:
        task = row["task"]
        verdict = row["verdict_s"]
        if task not in quotas or type(row["passed"]) is not bool:
            raise ValueError("Unknown task or non-boolean acceptance")
        if not math.isfinite(verdict) or not previous <= verdict <= end:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "receipt",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parents[2]
        / "results/whole-workload-pilot.json",
    )
    packet = json.loads(parser.parse_args().receipt.read_bytes())
    for episode in packet["episodes"]:
        result = score(episode)
        if "score" in episode and result != episode["score"]:
            raise ValueError(f"Recorded score differs for {episode['name']}")
        print(
            json.dumps({"name": episode["name"], "clock": episode["clock"], **result})
        )


if __name__ == "__main__":
    main()
