"""Local inference profiles admitted for the 32k Harbor comparison."""

import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
QWEN_PROFILE = "qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio"
INKLING_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536"
INKLING_DSPARK_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512"
MODEL_PROFILES = (QWEN_PROFILE, INKLING_PROFILE, INKLING_DSPARK_PROFILE)


def add_budget_arguments(parser):
    parser.add_argument(
        "--worker-total-tokens", type=int, help="Cumulative Worker generation allowance"
    )
    parser.add_argument(
        "--pi-reasoning-tokens",
        type=int,
        help="Per-response backend reasoning allowance for pi",
    )


def budget_arguments(runner, worker_total_tokens, pi_reasoning_tokens):
    args = []
    for flag, value, allowed, minimum in (
        ("--worker-total-tokens", worker_total_tokens, "worker", 1),
        ("--pi-reasoning-tokens", pi_reasoning_tokens, "pi", 0),
    ):
        if value is not None:
            if runner != allowed or value < minimum:
                raise ValueError(
                    f"{flag} requires the {allowed} runner and a value of at least {minimum}"
                )
            args.extend([flag, str(value)])
    return args


def model_name(profile):
    if profile not in MODEL_PROFILES:
        raise ValueError(f"Unsupported Harbor model profile: {profile}")
    return json.loads((LAB / "configs/servers.json").read_bytes())[profile]["artifact"][
        "id"
    ]
