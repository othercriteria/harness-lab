"""Local inference profiles admitted for the Harbor comparisons."""

import argparse
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
# Harbor invokes these examples as scripts in a separate environment.
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

# Keep the Harbor profile and policy selectors available to the CLI and probes.
from harness_lab.inference.recovery_policy import (  # noqa: E402, F401
    ACCELERATED_INKLING,
    INKLING_64K_PROFILES,
    INKLING_DSPARK7_PROFILES,
    INKLING_DSPARK_PROFILE,
    INKLING_LOW_PROFILE,
    INKLING_VISION,
    RECOVERY_PROFILES,
    SWIFT_DSPARK7_PROFILES,
    loop_policy,
    supports_cancellation_accounting,
)

from harness_lab.runtime.protocol import MINI_VERSION as MINI_VERSION  # noqa: E402

FLASH_NEXT_PROFILE = "flash-next-mapped-32k"
GPT_OSS_LOW_PROFILE = "gpt-oss120b-low-24k-cpu28-ub512-fit3072"
QWEN_PROFILE = "qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio"
INKLING_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536"
VISION_TASKS = {
    "chess-best-move",
    "gcode-to-text",
    "code-from-image",
    "extract-moves-from-video",
    "video-processing",
    "path-tracing",
    "path-tracing-reverse",
    "financial-document-processor",
}
DAISYROSE_MTP = "daisyrose-27b-q4kxl-32k-medium-b13171-mtp2"
QWEN4_MTP = "qwen4-35b-iq4xs-32k-low-mtp2"
QWEN4_VISION = QWEN4_MTP + "-cpu6-vision"
GLIMMER_DFLASH = "muse-glimmer-15-int4-b13494-32k-high-dflash7"
VISION_PROFILES = {
    GLIMMER_DFLASH + "-vision": GLIMMER_DFLASH,
    **INKLING_VISION,
    DAISYROSE_MTP + "-vision": DAISYROSE_MTP,
    QWEN4_VISION: QWEN4_MTP,
}
PI_REGISTRY_PROFILES = {*VISION_PROFILES, *VISION_PROFILES.values()}
REGISTRY_SAMPLED_WORKER_PROFILES = (
    "agnes-31-flash-iq3m-b13895-32k-low-cpu3",
    "muse-glimmer-15-int4-b13494-32k-low-dflash7",
    "nemotron-labs-cascade3-q4km-b13494-32k-instruct",
    "nemotron-labs-cascade3-q4km-b13494-32k",
    "nemochonk-nano-mxfp4-b13494-32k-low-cache",
    GLIMMER_DFLASH,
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
    from harness_lab.runtime.protocol import registered_server

    server = registered_server(base, vision=profile in VISION_PROFILES, root=LAB)
    # LocalModel merges this mapping over seed, messages and output limits.
    extra = server["sampling"].keys() - SAMPLING_KEYS
    if extra:
        raise ValueError(f"Unsupported sampling keys: {sorted(extra)}")
    return server


CLIENTS = ("rlm", "oc1", "oc2")


def validate_runner(profile, runner, *, task=None):
    if profile in VISION_PROFILES and task is not None and task not in VISION_TASKS:
        raise ValueError(
            f"{profile} requires a qualified task image: {sorted(VISION_TASKS)}"
        )
    if runner and runner.removesuffix("-control") in CLIENTS:
        if profile != GLIMMER_DFLASH or task not in (
            "prove-plus-comm", "cancel-async-tasks", "build-pmars"
        ):
            raise ValueError("Client pilot requires Glimmer high and a qualified task")
        return
    if runner in ("mini", "mini-control"):
        if profile != GLIMMER_DFLASH:
            raise ValueError("mini requires the admitted Glimmer high profile")
        return
    if runner == "terminus-2" and profile == GLIMMER_DFLASH:
        return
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
        if profile == GLIMMER_DFLASH:
            supported = "Worker, pi or Terminus-2"
        raise ValueError(f"{profile} requires an explicit {supported} runner")


def terminus_sampling(profile):
    """Keep historical Terminus settings and split Glimmer options for LiteLLM."""
    validate_runner(profile, "terminus-2")
    if profile != GLIMMER_DFLASH:
        return {"temperature": 0.6}, {}
    sampling = registered_profile(profile)["sampling"]
    return sampling, {k: v for k, v in sampling.items() if k != "temperature"}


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
        if profile == DAISYROSE_MTP:
            # Keep medium effort for ordinary work. Reserve room for the note
            # in the much smaller checkpoint reply, including its one repair.
            limits["native_checkpoint_cap"] = True
        if profile in INKLING_64K_PROFILES or policy == "registry-v1":
            args = server["server_args"]
            limits["context_capacity_tokens"] = int(args[args.index("--ctx-size") + 1])
    return server["sampling"] if policy == "registry-v1" else {"temperature": 0.6}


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
DEFAULT_WORKER_TOTAL_TOKENS = 196608
DEFAULT_WORKER_RESETS = 12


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
        "--pi-keep-recent-tokens",
        type=int,
        help="Target tokens of recent history left after pi compaction (upstream 20000)",
    )
    parser.add_argument(
        "--pi-bash-preview",
        action="store_true",
        help="Preview 8 KiB of Bash output and keep large captures inside the task",
    )
    parser.add_argument(
        "--pi-skip-final-compaction",
        action="store_true",
        help="Skip threshold compaction after a visible final answer in disposable pi sessions",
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
    pi_skip_final_compaction=False,
    pi_bash_preview=False,
    pi_keep_recent_tokens=None,
    profile=None,
):
    args = []
    if pi_bash_preview:
        if runner != "pi":
            raise ValueError("--pi-bash-preview requires the pi runner")
        args.append("--pi-bash-preview")
    if pi_skip_final_compaction:
        if runner != "pi":
            raise ValueError("--pi-skip-final-compaction requires the pi runner")
        args.append("--pi-skip-final-compaction")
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
        ("--pi-keep-recent-tokens", pi_keep_recent_tokens, "pi", 1),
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
