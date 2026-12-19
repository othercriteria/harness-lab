"""Reasoning-loop policy shared by the local Worker launchers."""

import json

OWNER_VARIABLE = "HARNESS_LAB_CANCELLATION_OWNER"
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
INKLING_VISION = {
    base + "-vision": base
    for base in (INKLING_DSPARK7_PROFILES[0], SWIFT_DSPARK7_PROFILES[0])
}
# Recovery eligibility is independent of how sampling is selected.
RECOVERY_PROFILES = (
    *INKLING_VISION,
    *ACCELERATED_INKLING,
    *INKLING_DSPARK7_PROFILES,
    *SWIFT_DSPARK7_PROFILES,
)


def supports_cancellation_accounting(profile_name, profile):
    """The aggregate counter and idle snapshot were verified on this build."""
    profile_name = INKLING_VISION.get(profile_name, profile_name)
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


def loop_limits(profile, policy):
    """Resolve policy before recording the effective Worker protocol."""
    enabled = policy.get("reasoning_loop", False)
    limits = {
        "interrupt_repeated_reasoning": enabled,
        "preloop_recovery": policy.get("preloop_recovery", False),
    }
    if enabled:
        limits["paragraph_repetition_min_copies"] = policy["paragraph_copies"]
        if profile in RECOVERY_PROFILES:
            limits["inline_reasoning_repetition"] = True
    return limits


def accounting_args(profile_name, profile, enabled):
    """Sleeping servers may return stale counters. Keep only qualified ones awake."""
    if enabled and supports_cancellation_accounting(profile_name, profile):
        return ["--sleep-idle-seconds", "-1"]
    return []


def client_environment(env, accounting, owner):
    """Only the launcher that pinned the backend may supply its listener."""
    result = dict(env)
    result.pop(OWNER_VARIABLE, None)
    if accounting and owner:
        result[OWNER_VARIABLE] = json.dumps(owner)
    return result
