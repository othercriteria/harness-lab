"""Own one pinned endpoint across serial Harbor trials inside a GPU transaction."""

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from prepare import (
    FOLLOWUP,
    NATIVE_LAYOUT,
    ORIGINAL,
    TASKS,
    add_exact_preparation_argument,
    check_preparation_reuse,
)
from worker_profile import (
    CLIENTS,
    MODEL_PROFILES,
    QWEN_PROFILE,
    add_budget_arguments,
    budget_arguments,
    loop_flags,
    loop_policy,
    registered_profile,
    starter_flags,
    validate_runner,
)

EXAMPLE = Path(__file__).resolve().parent
LAB = EXAMPLE.parents[1]
sys.path.insert(0, str(LAB))


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def run_client(argv, env, log_path, timing_path):
    with log_path.open("wb") as log:
        started = time.monotonic()
        result = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT)
        elapsed = time.monotonic() - started
    save(
        timing_path,
        {
            "dispatch_through_client_exit_seconds": elapsed,
            "returncode": result.returncode,
        },
    )
    result.check_returncode()


def worker_batch(first, others, runner, profile, starter_bash):
    """Only prepared Worker trials can share flags and a seed across tasks."""
    if runner != "worker" or starter_bash != "off":
        raise ValueError("Additional tasks require Worker without a starter command")
    tasks = [first, *others]
    if len(set(tasks)) != len(tasks) or not set(tasks).issubset(TASKS):
        raise ValueError("Use distinct supported overlays for a Worker batch")
    for task in tasks:
        validate_runner(profile, runner, task=task)
    return [(task, runner) for task in tasks]


def run(
    root,
    label,
    agent="terminus-2",
    single_runner=None,
    *,
    worker_profile=QWEN_PROFILE,
    seed=19550,
    worker_total_tokens=None,
    worker_request_limit=None,
    worker_tool_limit=None,
    starter_bash="off",
    native_agent_seconds=None,
    exact_preparation=False,
    completion_aware=False,
    pi_reasoning_tokens=None,
    pi_continue_on_length=False,
    pi_image_hint=False,
    pi_skip_final_compaction=False,
    pi_bash_preview=False,
    pi_keep_recent_tokens=None,
    worker_reasoning_loop=None,
    worker_preloop_recovery=None,
    worker_paragraph_copies=None,
    also_worker_task=(),
    trial_label=None,
    check_trial=None,
):
    from harness_lab.inference.endpoint import owned_listener, process_identity
    from harness_lab.inference.recovery_policy import (
        accounting_args,
        client_environment,
    )
    from harness_lab.inference.serve_trial import (
        local_json,
        resolved_server_args,
        stop,
        verified_model_args,
        verify_profile_weights,
    )
    from harness_lab.runtime.control import cancellation, defer_launch_signals
    from harness_lab.runtime.ollama import gpu_experiment_lock
    from harness_lab.runtime.paths import gpu_lease_identity

    validate_runner(worker_profile, single_runner, task=agent)
    root = root.resolve()
    single_task = agent in TASKS or agent == NATIVE_LAYOUT
    paired = single_task and single_runner is None
    overrides = budget_arguments(
        single_runner,
        worker_total_tokens,
        pi_reasoning_tokens,
        worker_request_limit,
        worker_tool_limit,
        pi_continue_on_length,
        pi_image_hint=pi_image_hint,
        pi_skip_final_compaction=pi_skip_final_compaction,
        pi_bash_preview=pi_bash_preview,
        pi_keep_recent_tokens=pi_keep_recent_tokens,
        profile=worker_profile,
    )
    overrides.extend(starter_flags(starter_bash, agent, single_runner))
    if completion_aware:
        if single_runner != "terminus-2" or worker_profile == QWEN_PROFILE:
            raise ValueError(
                "--completion-aware requires a single stock Terminus profile"
            )
        overrides.append("--completion-aware")
    if native_agent_seconds is not None:
        if (
            agent != NATIVE_LAYOUT
            or native_agent_seconds < 1
            or single_runner not in (None, "worker", "terminus-2")
        ):
            raise ValueError(
                "--native-agent-seconds requires a positive limit for a native layout model trial"
            )
        overrides.extend(["--native-agent-seconds", str(native_agent_seconds)])
    policy = loop_policy(
        "worker" if paired else single_runner,
        worker_profile,
        worker_reasoning_loop,
        worker_preloop_recovery,
        worker_paragraph_copies,
    )
    if single_runner is not None and (
        not single_task or single_runner not in {"worker", "terminus-2", "pi", "mini", *CLIENTS}
    ):
        raise ValueError(
            "A runner selection requires a task and worker, terminus-2, pi, mini, rlm, oc1 or oc2"
        )
    if (worker_profile != QWEN_PROFILE or seed != 19550) and not single_task:
        raise ValueError("Custom model or seed requires a single task")
    if not single_task and agent not in {"terminus-2", "worker", "followup", "timing"}:
        raise ValueError("Unknown Harbor agent")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", label):
        raise ValueError("Use a fresh lowercase session label with optional hyphens")
    if trial_label is None:
        trial_label = label
    elif single_runner != "worker" or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", trial_label):
        raise ValueError("Expected a Worker queue label")
    schedule = [(task, agent) for task in ORIGINAL]
    timing = agent == "timing" or single_task
    followup = agent == "followup" or timing
    if also_worker_task:
        schedule = worker_batch(
            agent, also_worker_task, single_runner, worker_profile, starter_bash
        )
        for task, _ in schedule:
            if not (root / "prepared" / task / "task.toml").is_file() or not (
                root / "build" / task / "images.json"
            ).is_file():
                raise ValueError(f"Missing prepared Worker task: {task}")
            if (root / "trials" / f"h79-{task}-{trial_label}").exists():
                raise ValueError(f"Trial already exists for {task} and {label}")
    elif single_task:
        runners = (single_runner,) if single_runner else ("worker", "terminus-2")
        schedule = [(agent, runner) for runner in runners]
    elif followup:
        first, second = ("fix-git", "log-summary-date-ranges") if timing else FOLLOWUP
        schedule = [
            (first, "worker"),
            (first, "terminus-2"),
            (second, "terminus-2"),
            (second, "worker"),
        ]
    for task in dict.fromkeys(task for task, _ in schedule):
        check_preparation_reuse(root, task, exact_preparation)
    if exact_preparation:
        overrides.append("--exact-preparation")
    # A copied preparation can still lack the separate Harbor client.
    # Check before reserving the session label or loading the model.
    client = root / ".venv/bin/python"
    if not client.is_file() or not os.access(client, os.X_OK):
        raise RuntimeError(
            f"Missing executable Harbor Python at {client}. "
            "Check the panel root and its Harbor setup."
        )
    if "BIG_MODELS_GPU_LOCK_FD" not in os.environ:
        raise RuntimeError("Launch through the restoring GPU transaction")
    output = root / "sessions" / label
    output.mkdir(parents=True, exist_ok=False)
    profile = registered_profile(worker_profile)
    binary = Path(profile["binary"])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != profile["binary_sha256"]:
        raise ValueError("Backend binary differs from the selected profile")
    weights = verify_profile_weights(profile, mode="metadata")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    argv = [
        str(binary),
        *verified_model_args(weights),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--alias",
        profile["artifact"]["id"],
        *resolved_server_args(profile),
    ]
    accounting = accounting_args(worker_profile, profile, policy.get("reasoning_loop"))
    argv.extend(accounting)
    backend_env = os.environ | {
        "LD_LIBRARY_PATH": "/run/opengl-driver/lib:"
        + os.environ.get("LD_LIBRARY_PATH", "")
    }
    client_env = {
        "HOME": str(root / "controller-home"),
        "PATH": os.environ["PATH"],
        "HARBOR_SMOKE_ROOT": str(root),
        "HARNESS_LAB_HARBOR_SESSION": label,
        "OPENAI_API_KEY": "local-placeholder",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        "HARBOR_TELEMETRY": "0",
    }
    with (
        (output / "server.log").open("wb") as log,
        gpu_experiment_lock() as lease,
        cancellation(),
    ):
        save(
            output / "launch.json",
            {
                "profile": worker_profile,
                "schedule": schedule,
                **({"trial_label": trial_label} if trial_label != label else {}),
                "gpu_lease": gpu_lease_identity(lease.fileno()),
                "registered_sampling": profile["sampling"],
                "argv": argv,
                "weights": weights,
            },
        )
        server = None
        try:
            with defer_launch_signals():
                server = subprocess.Popen(
                    argv, stdout=log, stderr=subprocess.STDOUT, env=backend_env
                )
            identity = process_identity(server.pid)
            started = time.monotonic()
            startup_timeout = profile.get("server_resources", {}).get(
                "startup_timeout_seconds", 120
            )
            while (
                server.poll() is None and time.monotonic() - started < startup_timeout
            ):
                if owned_listener(identity, port):
                    try:
                        if local_json(origin, "/health")["status"] == "ok":
                            break
                    except OSError:
                        pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Backend failed to become ready")
            owner = owned_listener(identity, port)
            save(
                output / "ready.json",
                {
                    "seconds": time.monotonic() - started,
                    "owner": owner,
                },
            )
            client_env = client_environment(client_env, accounting, owner)
            for task, agent in schedule:
                prefix = {"worker": "h79", "terminus-2": "h78", "pi": "h121", "mini": "h549", **dict.fromkeys(CLIENTS, "h549")}[agent]
                name = f"{prefix}-{task}-{trial_label}"
                if not owned_listener(identity, port):
                    raise RuntimeError("Owned backend listener disappeared")
                log_name = name if followup else task
                run_client(
                    [
                        client,
                        EXAMPLE / "trial.py",
                        task,
                        agent,
                        name,
                        origin,
                        "--profile",
                        worker_profile,
                        "--seed",
                        str(seed),
                        *overrides,
                        *(loop_flags(**policy) if agent == "worker" else []),
                        *(["--task-timeout"] if timing else []),
                        *(["--prepared-images"] if single_task else []),
                    ],
                    client_env,
                    output / f"{log_name}.log",
                    output / f"{name}.client-time.json",
                )
                result = json.loads(
                    (root / "trials" / name / "result.json").read_text()
                )
                if check_trial is not None:
                    check_trial(task, name, output)
                failure = result.get("exception_info")
                graded_limits = {"AgentTimeoutError"}
                if agent == "terminus-2" and worker_profile == QWEN_PROFILE:
                    graded_limits.update(
                        ("ContextLengthExceededError", "OutputLengthExceededError")
                    )
                if failure and not (
                    failure["exception_type"] in graded_limits
                    and result["reward_valid"]
                ):
                    raise RuntimeError(f"Inspect {name} before the next attempt")
        finally:
            stop(server)
            if server is not None:
                save(output / "server-closed.json", {"returncode": server.returncode})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("label")
    parser.add_argument("agent", nargs="?", default="terminus-2")
    parser.add_argument("single_runner", nargs="?")
    parser.add_argument(
        "--profile",
        "--worker-profile",
        dest="worker_profile",
        choices=MODEL_PROFILES,
        default=QWEN_PROFILE,
    )
    add_budget_arguments(parser)
    parser.add_argument(
        "--also-worker-task",
        action="append",
        default=[],
        metavar="NAME",
        help="Run another prepared Worker task on this endpoint with the same settings (repeatable)",
    )
    parser.add_argument("--completion-aware", action="store_true")
    add_exact_preparation_argument(parser)
    parser.add_argument("--seed", type=int, default=19550)
    run(**vars(parser.parse_args()))
