"""Local inference profiles admitted for the 32k Harbor comparison."""

import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
QWEN_PROFILE = "qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio"
INKLING_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536"
INKLING_DSPARK_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512"
INKLING_LOW_PROFILE = INKLING_DSPARK_PROFILE + "-effort-low"
MODEL_PROFILES = (
    QWEN_PROFILE,
    INKLING_PROFILE,
    INKLING_DSPARK_PROFILE,
    INKLING_LOW_PROFILE,
)


def supports_cancellation_accounting(profile_name, profile):
    """The aggregate counter and idle snapshot were verified on this build."""
    args = profile["server_args"]
    return (
        profile_name in (INKLING_DSPARK_PROFILE, INKLING_LOW_PROFILE)
        and profile["backend_revision"] == "9a811bab3c4242226acfcdff4b75e64d590a1e0f"
        and profile["binary_sha256"]
        == "7659154fa9ce7d79bedf7d3469ff304df8d5a763a3715afe39777826c0d6c356"
        and profile["binary"]
        == "/nix/store/12przbpg2jbzbpxv6vfdsn9z5js3j6zq-inkling-llama-server-b12966/libexec/llama/llama-server"
        and "--metrics" in args
        and args.count("--parallel") == 1
        and ("--parallel", "1") in zip(args, args[1:], strict=False)
    )


def add_paragraph_argument(parser):
    parser.add_argument(
        "--worker-paragraph-copies",
        type=int,
        choices=(3, 6),
        help="Minimum exact paragraph copies (default 6; repeated-byte floor 8192)",
    )


def add_budget_arguments(parser):
    add_paragraph_argument(parser)
    parser.add_argument(
        "--worker-reasoning-loop",
        action="store_true",
        help="Stream Worker responses and interrupt sustained exact reasoning loops",
    )
    parser.add_argument(
        "--worker-preloop-recovery",
        action="store_true",
        help="Retain the latest interrupted Inkling reasoning prefix",
    )
    parser.add_argument(
        "--worker-total-tokens", type=int, help="Cumulative Worker generation allowance"
    )
    parser.add_argument(
        "--pi-reasoning-tokens",
        type=int,
        help="Per-response backend reasoning allowance for pi",
    )


def budget_arguments(
    runner,
    worker_total_tokens,
    pi_reasoning_tokens,
    worker_reasoning_loop=False,
    worker_preloop_recovery=False,
    worker_profile=None,
    worker_paragraph_copies=None,
):
    args = []
    if worker_reasoning_loop:
        if runner != "worker":
            raise ValueError("--worker-reasoning-loop requires the worker runner")
        args.append("--worker-reasoning-loop")
    if worker_preloop_recovery:
        validate_preloop(worker_profile, worker_reasoning_loop)
        args.append("--worker-preloop-recovery")
    if worker_paragraph_copies is not None:
        if not worker_reasoning_loop or worker_paragraph_copies not in (3, 6):
            raise ValueError(
                "--worker-paragraph-copies requires loop detection and 3 or 6 copies"
            )
        args.extend(["--worker-paragraph-copies", str(worker_paragraph_copies)])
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


def validate_preloop(profile, reasoning_loop):
    if not reasoning_loop or profile not in (
        INKLING_DSPARK_PROFILE,
        INKLING_LOW_PROFILE,
    ):
        raise ValueError(
            "--worker-preloop-recovery requires --worker-reasoning-loop and accelerated Inkling"
        )


def model_name(profile):
    if profile not in MODEL_PROFILES:
        raise ValueError(f"Unsupported Harbor model profile: {profile}")
    return json.loads((LAB / "configs/servers.json").read_bytes())[profile]["artifact"][
        "id"
    ]
