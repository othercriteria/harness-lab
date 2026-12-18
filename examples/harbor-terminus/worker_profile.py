"""Local inference profiles admitted for the Harbor comparisons."""

import argparse
import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
FLASH_NEXT_PROFILE = "flash-next-mapped-32k"
GPT_OSS_LOW_PROFILE = "gpt-oss120b-low-24k-cpu28-ub512-fit3072"
QWEN_PROFILE = "qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio"
INKLING_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536"
INKLING_DSPARK_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536-dspark2-ub512"
INKLING_LOW_PROFILE = INKLING_DSPARK_PROFILE + "-effort-low"
INKLING_64K_PROFILE = "inkling2-mini-b12966-64k-q8kv-fit1536-dspark2-ub512"
INKLING_64K_PROFILES = (INKLING_64K_PROFILE, INKLING_64K_PROFILE + "-effort-low")
ACCELERATED_INKLING = (
    INKLING_DSPARK_PROFILE,
    INKLING_LOW_PROFILE,
    *INKLING_64K_PROFILES,
)
INKLING_DSPARK7_PROFILES = (
    "inkling-iq4nl-b13171-32k-dspark-n7",
    "inkling-iq4nl-b13171-64k-dspark-n7",
)
SWIFT_DSPARK7_PROFILES = (
    "swift-inkling-iq4nl-b13171-32k-dspark-n7",
    "swift-inkling-iq4nl-b13171-64k-dspark-n7",
)
VISION_TASKS = {
    "chess-best-move",
    "gcode-to-text",
    "code-from-image",
    "extract-moves-from-video",
    "video-processing",
    "path-tracing",
}
DAISYROSE_MTP = "daisyrose-27b-q4kxl-32k-medium-b13171-mtp2"
QWEN4_MTP = "qwen4-35b-iq4xs-32k-low-mtp2"
QWEN4_VISION = QWEN4_MTP + "-cpu6-vision"
INKLING_VISION = {
    base + "-vision": base
    for base in (INKLING_DSPARK7_PROFILES[0], SWIFT_DSPARK7_PROFILES[0])
}
VISION_PROFILES = {
    **INKLING_VISION,
    DAISYROSE_MTP + "-vision": DAISYROSE_MTP,
    QWEN4_VISION: QWEN4_MTP,
}
PI_REGISTRY_PROFILES = {*VISION_PROFILES, *VISION_PROFILES.values()}
# Recovery eligibility is independent of how sampling is selected.
RECOVERY_PROFILES = (
    *INKLING_VISION,
    *ACCELERATED_INKLING,
    *INKLING_DSPARK7_PROFILES,
    *SWIFT_DSPARK7_PROFILES,
)
REGISTRY_SAMPLED_WORKER_PROFILES = (
    *VISION_PROFILES,
    GPT_OSS_LOW_PROFILE,
    FLASH_NEXT_PROFILE,
    QWEN4_MTP,
    "swift-inkling-iq4nl-32k-dspark2-medium",
    "daisyrose-27b-q4kxl-32k-medium",
    "inkling-iq4nl-b13171-32k-dspark-n2",
    *INKLING_DSPARK7_PROFILES,
    "inkling-iq4nl-b13171-32k-dflash2-n7",
    *SWIFT_DSPARK7_PROFILES,
    DAISYROSE_MTP,
    "tml-varloop-iq4nl-32k-pass3-zero-budget",
    "tml-varloop-iq4nl-64k-pass3-zero-budget",
)
TEMPERATURE_ONLY_WORKER_PROFILES = (
    QWEN_PROFILE,
    INKLING_PROFILE,
    *ACCELERATED_INKLING,
)


MODEL_PROFILES = (*REGISTRY_SAMPLED_WORKER_PROFILES, *TEMPERATURE_ONLY_WORKER_PROFILES)


def worker_sampling_policy(profile):
    if profile in TEMPERATURE_ONLY_WORKER_PROFILES:
        return "temperature-only-v1"
    if profile in REGISTRY_SAMPLED_WORKER_PROFILES:
        return "registry-v1"
    raise ValueError(f"Unsupported Harbor model profile: {profile}")


SAMPLING_KEYS = frozenset(
    {
        "temperature",
        "top_k",
        "top_p",
        "min_p",
        "presence_penalty",
        "repeat_penalty",
        "frequency_penalty",
    }
)


def registered_profile(profile):
    base = VISION_PROFILES.get(profile, profile)
    server = json.loads((LAB / "configs/servers.json").read_bytes())[base]
    if profile in VISION_PROFILES:
        projectors = json.loads(
            Path(__file__).with_name("projectors.json").read_bytes()
        )
        projector = projectors[base]
        if any(
            projector[k] != server["artifact"][k] for k in ("repo", "revision", "id")
        ):
            raise ValueError("Vision projector and target must share a pinned release")
        server["projector_artifact"] = projector
        if profile == QWEN4_VISION:
            # Automatic fitting cannot adjust the existing tensor placement.
            # Make room for the BF16 projector and image evaluation on 24 GiB.
            server["server_args"].extend(["--n-cpu-moe", "6"])
    # LocalModel merges this mapping over seed, messages and output limits.
    extra = server["sampling"].keys() - SAMPLING_KEYS
    if extra:
        raise ValueError(f"Unsupported sampling keys: {sorted(extra)}")
    return server


def validate_runner(profile, runner, *, task=None):
    if profile in VISION_PROFILES and task is not None and task not in VISION_TASKS:
        raise ValueError(
            f"{profile} requires a qualified task image: {sorted(VISION_TASKS)}"
        )
    if runner == "pi" and profile in PI_REGISTRY_PROFILES:
        return
    if profile in (
        *REGISTRY_SAMPLED_WORKER_PROFILES,
        *INKLING_64K_PROFILES,
    ) and runner not in {
        "worker",
        "worker-control",
    }:
        supported = "Worker or pi" if profile in PI_REGISTRY_PROFILES else "Worker"
        raise ValueError(f"{profile} requires an explicit {supported} runner")


def worker_inference(profile, limits):
    """Apply the model-dependent parts of the recipe to warm and scored calls."""
    policy = worker_sampling_policy(profile)
    server = registered_profile(profile)
    if profile == GPT_OSS_LOW_PROFILE:
        protocol = json.loads(
            (
                LAB / "configs/protocols/reliability-120-gptoss120b-low-24k-v1.json"
            ).read_bytes()
        )
        for key in (
            "context_capacity_tokens",
            "require_tool_call",
            "reasoning_budget_tokens",
            "reasoning_deadline",
            "max_tool_calls_per_response",
        ):
            limits[key] = protocol[key]
    else:
        if profile != QWEN_PROFILE:
            limits.pop("reasoning_budget_tokens")
            limits.pop("reasoning_deadline")
        if profile in INKLING_64K_PROFILES or policy == "registry-v1":
            args = server["server_args"]
            limits["context_capacity_tokens"] = int(args[args.index("--ctx-size") + 1])
    return server["sampling"] if policy == "registry-v1" else {"temperature": 0.6}


def supports_cancellation_accounting(profile_name, profile):
    """The aggregate counter and idle snapshot were verified on this build."""
    profile_name = VISION_PROFILES.get(profile_name, profile_name)
    if profile_name in (*INKLING_DSPARK7_PROFILES, *SWIFT_DSPARK7_PROFILES):
        revision = "88405c1afe4557e6e90e078650d94d61a3a568aa"
        digest = "2777055c74c8107e54bc098615ebeaacb3de01a57f8a946943f34240e176399b"
        binary = "/nix/store/hx56ra9jmdfi0dx83nngqvnv6i3jzx0l-qwen4-llama-server-b13171/libexec/llama/llama-server"
    elif profile_name in ACCELERATED_INKLING:
        revision = "9a811bab3c4242226acfcdff4b75e64d590a1e0f"
        digest = "7659154fa9ce7d79bedf7d3469ff304df8d5a763a3715afe39777826c0d6c356"
        binary = "/nix/store/12przbpg2jbzbpxv6vfdsn9z5js3j6zq-inkling-llama-server-b12966/libexec/llama/llama-server"
    else:
        return False
    args = profile["server_args"]
    return (
        profile["backend_revision"] == revision
        and profile["binary_sha256"] == digest
        and profile["binary"] == binary
        and "--metrics" in args
        and [a for a in args if a.partition("=")[0] in ("-np", "--parallel")]
        == ["--parallel"]
        and ("--parallel", "1") in zip(args, args[1:], strict=False)
    )


def add_loop_arguments(parser):
    parser.add_argument(
        "--worker-reasoning-loop",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Interrupt exact reasoning loops (default on qualified Inkling Worker)",
    )
    parser.add_argument(
        "--worker-preloop-recovery",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Return the prefix through one copy with a warning (default with qualified Inkling detection)",
    )
    parser.add_argument(
        "--worker-paragraph-copies",
        type=int,
        choices=(3, 6),
        help="Minimum exact copies (3 on qualified Inkling, otherwise 6; repeated-byte floor 8192)",
    )


def loop_policy(
    runner, profile, reasoning_loop=None, preloop_recovery=None, paragraph_copies=None
):
    if runner != "worker":
        if any(
            v is not None for v in (reasoning_loop, preloop_recovery, paragraph_copies)
        ):
            raise ValueError("Worker loop options require the worker runner")
        return {}
    qualified = profile in RECOVERY_PROFILES
    enabled = qualified if reasoning_loop is None else reasoning_loop
    retain = (enabled and qualified) if preloop_recovery is None else preloop_recovery
    if retain and not (enabled and qualified):
        raise ValueError(
            "Prefix recovery requires loop detection on a qualified Inkling profile"
        )
    if paragraph_copies is not None and (not enabled or paragraph_copies not in (3, 6)):
        raise ValueError(
            "--worker-paragraph-copies requires loop detection and 3 or 6 copies"
        )
    policy = {"reasoning_loop": enabled, "preloop_recovery": retain}
    if enabled:
        policy["paragraph_copies"] = paragraph_copies or (3 if qualified else 6)
    return policy


def loop_flags(reasoning_loop=None, preloop_recovery=None, paragraph_copies=None):
    args = []
    for name, value in (
        ("worker-reasoning-loop", reasoning_loop),
        ("worker-preloop-recovery", preloop_recovery),
    ):
        if value is not None:
            args.append(f"--{name}" if value else f"--no-{name}")
    if paragraph_copies is not None:
        args.extend(["--worker-paragraph-copies", str(paragraph_copies)])
    return args


DEFAULT_WORKER_REQUEST_LIMIT = 128
DEFAULT_WORKER_TOTAL_TOKENS = 131072


def default_call_limit(agent_seconds):
    return 256 if agent_seconds >= 900 else DEFAULT_WORKER_REQUEST_LIMIT


def starter_flags(mode, task, agent):
    if mode == "off":
        return []
    if task != "query-optimize" or agent != "worker" or mode not in ("sync", "async"):
        raise ValueError("Starter Bash is restricted to the WordNet Worker experiment")
    return ["--starter-bash", mode]


def add_call_limits(parser):
    parser.add_argument(
        "--starter-bash",
        choices=("off", "sync", "async"),
        default="off",
        help="One long command on the original query-optimize inputs (Worker only)",
    )
    parser.add_argument(
        "--worker-request-limit",
        type=int,
        help="Maximum model requests (default 128, or 256 for 900 s and longer)",
    )
    parser.add_argument(
        "--worker-tool-limit",
        type=int,
        help="Maximum tool calls (same defaults as requests)",
    )


def add_budget_arguments(parser):
    parser.add_argument(
        "--native-agent-seconds",
        type=int,
        help="Agent phase ceiling for a native layout model trial (default 240 seconds)",
    )
    add_loop_arguments(parser)
    add_call_limits(parser)
    parser.add_argument(
        "--worker-total-tokens",
        type=int,
        help=f"Cumulative Worker generation allowance (default {DEFAULT_WORKER_TOTAL_TOKENS})",
    )
    parser.add_argument(
        "--pi-image-hint",
        action="store_true",
        help="Suggest a comparison after six alternating image reads on vision pi",
    )
    parser.add_argument(
        "--pi-continue-on-length",
        action="store_true",
        help="Reopen pi once after a length stop with no visible answer or tool call",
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
    worker_request_limit=None,
    worker_tool_limit=None,
    pi_continue_on_length=False,
    *,
    pi_image_hint=False,
    profile=None,
):
    args = []
    if pi_image_hint:
        if runner != "pi" or profile not in VISION_PROFILES:
            raise ValueError("--pi-image-hint requires pi with a vision profile")
        args.append("--pi-image-hint")
    if pi_continue_on_length:
        if runner != "pi":
            raise ValueError("--pi-continue-on-length requires the pi runner")
        args.append("--pi-continue-on-length")
    for flag, value, allowed, minimum in (
        ("--worker-total-tokens", worker_total_tokens, "worker", 1),
        ("--pi-reasoning-tokens", pi_reasoning_tokens, "pi", 0),
        ("--worker-request-limit", worker_request_limit, "worker", 1),
        ("--worker-tool-limit", worker_tool_limit, "worker", 1),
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
    return registered_profile(profile)["artifact"]["id"]
