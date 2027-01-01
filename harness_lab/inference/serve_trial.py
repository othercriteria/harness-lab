"""Pinned local server owner; called only inside the guarded restoring lifecycle."""

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from harness_lab.inference.recovery_policy import accounting_args, client_environment
from harness_lab.inference.registry import record_campaign, verify_weight
from harness_lab.runtime import host_policy
from harness_lab.runtime import ollama as lifecycle
from harness_lab.runtime.cli import add_pilot_arguments
from harness_lab.runtime.control import RunCancelled, cancellation, defer_launch_signals
from harness_lab.runtime.host_memory import sample as host_memory_sample
from harness_lab.runtime.paths import (
    DEFAULT_LAB_ROOT,
    DEFAULT_MODELS_ROOT,
    MODELS_ROOT,
    gpu_lease_identity,
    relocated_dependency,
)
from harness_lab.runtime.protocol import (
    RUNS_ROOT,
    admit_tasks,
    ladder_profile,
    load_protocol,
    require_server_context,
    server_resources,
)
from harness_lab.runtime.sandbox import protected_cleanup, write_json
from harness_lab.runtime.sources import manifest

PROJECT = Path(__file__).resolve().parents[2]


def weight_path(artifact, file):
    """Use the operator's model store for both target and draft files."""
    location = Path(artifact.get("storage_root", DEFAULT_MODELS_ROOT))
    if location not in (DEFAULT_MODELS_ROOT, DEFAULT_LAB_ROOT, MODELS_ROOT):
        raise ValueError("Unknown model storage location in profile")
    root = MODELS_ROOT
    if location == DEFAULT_LAB_ROOT and MODELS_ROOT == DEFAULT_MODELS_ROOT:
        # The original workstation kept these specific artifacts in its second store.
        root = DEFAULT_LAB_ROOT
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", artifact["id"]) or not re.fullmatch(
        r"[0-9a-f]{40}", artifact["revision"]
    ):
        raise ValueError("Invalid model identity or immutable revision")
    relative = Path(file["path"])
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Weight filename escapes model storage")
    directory = root / "models" / artifact["id"] / artifact["revision"]
    path = directory / relative
    if not path.resolve().is_relative_to(
        directory
    ) or not directory.resolve().is_relative_to(root / "models"):
        raise ValueError("Weight symlink escapes model storage")
    return path


def verify_profile_weights(profile, *, mode, guard=lambda: None):
    """Verify the target and any single-file draft or vision projector."""
    draft_flags = {
        "--spec-draft-model",
        "--model-draft",
        "-md",
        "--spec-draft-hf",
        "--hf-repo-draft",
        "-hfd",
        "-hfrd",
    }
    if any(arg.split("=", 1)[0] in draft_flags for arg in profile["server_args"]):
        raise ValueError("Declare draft_artifact instead of a raw draft model path")
    if any(
        arg.split("=", 1)[0] in {"--mmproj", "-mm", "--mmproj-url", "-mmu"}
        for arg in profile["server_args"]
    ):
        raise ValueError("Declare projector_artifact instead of a raw projector path")
    artifacts = {"target": profile["artifact"]}
    for role in ("draft", "projector"):
        key = role + "_artifact"
        if key in profile:
            artifact = profile[key]
            if not isinstance(artifact, dict) or len(artifact.get("files", [])) != 1:
                raise ValueError(f"{key} requires exactly one pinned weight file")
            artifacts[role] = artifact
    verified = {}
    for role, artifact in artifacts.items():
        if not artifact["files"]:
            raise ValueError("Model artifact has no weight files")
        verified[role] = [
            verify_weight(weight_path(artifact, file), file, mode=mode, guard=guard)
            for file in artifact["files"]
        ]
    return verified


def resolved_server_args(profile):
    """Translate host paths in pinned backend arguments at launch time."""
    args = list(profile["server_args"])
    for index, arg in enumerate(args):
        if arg == "--chat-template-file":
            args[index + 1] = str(relocated_dependency(Path(args[index + 1])))
        elif arg.startswith("--chat-template-file="):
            path = relocated_dependency(Path(arg.split("=", 1)[1]))
            args[index] = f"--chat-template-file={path}"
    return args


def requests_gpu_layers(args):
    layers = None
    tokens = iter(args)
    for token in tokens:
        flag, separator, value = token.partition("=")
        if flag in ("--gpu-layers", "--n-gpu-layers", "-ngl"):
            layers = value if separator else next(tokens, None)
    return layers == "all" or bool(layers and layers.isdecimal() and int(layers) > 0)


def verified_model_args(weights):
    """Only paths from completed verification may become backend model arguments."""
    args = ["--model", weights["target"][0]["path"]]
    if "draft" in weights:
        args.extend(["--spec-draft-model", weights["draft"][0]["path"]])
    if "projector" in weights:
        args.extend(["--mmproj", weights["projector"][0]["path"]])
    return args


def local_json(origin, path, timeout=2):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), lifecycle.NoRedirect()
    )
    with opener.open(origin + path, timeout=timeout) as response:
        data = response.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Local server JSON exceeds bound")
    return json.loads(data)


def resources():
    host = host_memory_sample()
    mem = host["memory_kib"]
    page = os.sysconf("SC_PAGE_SIZE")
    return {
        "time": time.time(),
        "monotonic": host["monotonic"],
        "available": mem["MemAvailable"] * 1024,
        "swap_out_bytes": host["vm"]["pswpout"] * page,
        "swap_in_bytes": host["vm"]["pswpin"] * page,
        "swap_free_bytes": mem["SwapFree"] * 1024,
        "memory_pressure_total_us": host["pressure_us"],
        "oom_kills": host["vm"]["oom_kill"],
    }


def wait_for_client_or_next_check(client):
    """Wake on child exit or return control for the next guard and deadline check."""
    try:
        client.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def require_safe_trial(trial, returncode):
    """Only ordinary completed task outcomes may precede another trial."""
    path = trial / "summary.json"
    if not path.exists():
        raise RuntimeError("Trial exited without summary")
    summary = json.loads(path.read_text())
    if "unsafe_cleanup" in summary:
        raise RuntimeError(
            f"Campaign aborted: unsafe cleanup in {trial}: {summary['unsafe_cleanup']}"
        )
    if "prefix_warmup" in summary:
        match = trial / "prefix-warmup-match.json"
        if (
            not match.exists()
            or json.loads(match.read_text()).get("matches_warmup") is not True
        ):
            raise RuntimeError(
                "Campaign aborted: scored prefix warm-up was not verified"
            )
    if returncode not in (0, 1):
        raise RuntimeError(
            f"Campaign aborted: abnormal trial exit {returncode} in {trial}"
        )


def campaign_inputs(output, warmup):
    """Only the captured server may drive a campaign, including its warmup."""
    if PROJECT != output.parent / "inputs":
        raise ValueError("Server must run from this campaign's captured inputs")
    expected = json.loads((output.parent / "inputs.json").read_bytes())
    prefixes = [
        PROJECT / name
        for name in ("current-prefix.json", "fixed-prefix.json")
        if name in expected["files"]
    ]
    if prefixes != ([warmup] if warmup else []):
        raise ValueError("Expected the captured campaign warm-up request")
    if manifest(PROJECT) != expected:
        raise ValueError("Campaign inputs differ from their manifest")
    return expected["sha256"]


def client_command(script, expected):
    # Catch accidental edits between startup, warmup and successive seeds.
    # Keep the installed interpreter, including its venv path, outside the copy.
    if manifest(PROJECT)["sha256"] != expected:
        raise ValueError("Campaign inputs changed before " + script)
    return [sys.executable, str(PROJECT / "scripts" / script)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_pilot_arguments(parser, allow_preview=False)
    args = parser.parse_args()
    profile_name = host_policy.gpu_profile()
    if args.prefix_warmup_request and len(args.tasks) != 1:
        parser.error("Prefix warm-up requires one task per campaign")
    admit_tasks(args.tasks, args.split)
    limits = load_protocol(args.protocol)
    if not os.environ.get("BIG_MODELS_GPU_LOCK_FD"):
        parser.error("Requires inherited canonical GPU lock from lifecycle owner")
    output = args.output.resolve()
    if not output.is_relative_to(RUNS_ROOT):
        parser.error("Output must be in project bulk")
    inputs_sha256 = campaign_inputs(output, args.prefix_warmup_request)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    profile = ladder_profile(args.profile, limits, PROJECT)
    allowances = server_resources(profile)
    write_json(output / "server-resources.json", allowances)
    require_server_context(profile, limits)
    write_json(output / "protocol.json", limits)
    write_json(output / "profile.json", profile)
    write_json(output / "sampling.json", profile["sampling"])
    (output / "server-owner.py").write_bytes(Path(__file__).read_bytes())
    baseline = resources()
    write_json(output / "resources-before.json", baseline)
    if baseline["available"] < allowances["minimum_available_gib"] * 1024**3:
        raise RuntimeError("Available RAM is below the profile admission requirement")
    record = {
        "profile": args.profile,
        "campaign_inputs_sha256": inputs_sha256,
        "completed": False,
        "server_stopped": False,
        "trials": [],
    }
    server = client = None
    server_identity = None
    log = None
    telemetry = (output / "telemetry.jsonl").open("w")

    previous = baseline

    def guard():
        nonlocal previous
        current = resources()
        elapsed = current["monotonic"] - previous["monotonic"]
        full_us = current["memory_pressure_total_us"]["full"]
        current["interval_seconds"] = elapsed
        current["interval_full_memory_stall_percent"] = (
            (full_us - previous["memory_pressure_total_us"]["full"])
            / (elapsed * 10_000)
            if elapsed > 0
            else None
        )
        current["swap_out_growth_bytes"] = (
            current["swap_out_bytes"] - baseline["swap_out_bytes"]
        )
        previous = current
        telemetry.write(json.dumps(current) + "\n")
        telemetry.flush()
        if current["available"] < 32 * 1024**3:
            raise RuntimeError("Available RAM fell below 32 GiB")
        if current["swap_out_growth_bytes"] > 128 * 1024**2:
            raise RuntimeError("Global swap-out guard exceeded 128 MiB")
        if profile_name == "dedicated":
            host_policy.require_dedicated_idle(server.pid if server else None)
        elif local_json("http://127.0.0.1:11434", "/api/ps").get("models"):
            raise RuntimeError(
                "External Ollama residency detected during exclusive trial"
            )
        if server_identity is not None:
            from harness_lab.inference.endpoint import owned_listener

            listener = owned_listener(server_identity, port)
            if record.get("endpoint_ownership") and not listener:
                raise RuntimeError("Owned server listener disappeared")

    with lifecycle.gpu_experiment_lock() as lease, cancellation():
        try:
            guard()
            verification_started = time.monotonic()
            artifact = profile["artifact"]
            weights = verify_profile_weights(
                profile, mode=args.weight_verification, guard=guard
            )
            write_json(output / "verified-weights.json", weights["target"])
            if "projector" in weights:
                write_json(output / "verified-projector-weights.json", weights["projector"])
            if "draft" in weights:
                write_json(output / "verified-draft-weights.json", weights["draft"])
            record["weight_verification_mode"] = args.weight_verification
            record["weight_verification_seconds"] = (
                time.monotonic() - verification_started
            )
            binary = Path(profile["binary"])
            if (
                hashlib.sha256(binary.read_bytes()).hexdigest()
                != profile["binary_sha256"]
            ):
                raise RuntimeError("Backend binary hash mismatch")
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
                artifact["id"],
                *resolved_server_args(profile),
            ]
            accounting = accounting_args(
                args.profile, profile, limits.get("interrupt_repeated_reasoning")
            )
            argv.extend(accounting)
            launch_argv = argv
            if profile_name == "dedicated":
                launcher = Path(__file__).with_name("backend_tcp.py")
                launch_argv = [sys.executable, "-IBS", str(launcher), str(port), *argv]
            write_json(
                output / "launch.json",
                {
                    "argv": argv,
                    "gpu_lease": gpu_lease_identity(lease.fileno()),
                    "historical_protocol_gpu_lock": limits.get("gpu_lock"),
                    "backend_socket_filter": (
                        "server-only-cuda-seqpacket" if profile_name == "dedicated" else None
                    ),
                    "backend_tcp_policy": (
                        "landlock-listener-port" if profile_name == "dedicated" else None
                    ),
                    "origin": origin,
                    "binary_sha256": profile["binary_sha256"],
                    "backend_revision": profile["backend_revision"],
                    "note": "See verified-weights.json for full-scan versus metadata reuse; full scans may warm storage pages",
                },
            )
            env = os.environ | {
                "LD_LIBRARY_PATH": "/run/opengl-driver/lib:"
                + os.environ.get("LD_LIBRARY_PATH", "")
            }
            log = (output / "server.log").open("wb")
            load_started = time.monotonic()
            with defer_launch_signals():
                server = subprocess.Popen(
                    launch_argv, stdout=log, stderr=subprocess.STDOUT, env=env, close_fds=True
                )
            from harness_lab.inference.endpoint import owned_listener, process_identity

            server_identity = process_identity(server.pid)
            write_json(output / "server-pid.json", server_identity)
            while True:
                if server.poll() is not None:
                    raise RuntimeError("Server exited during loading")
                guard()
                try:
                    listener = owned_listener(server_identity, port)
                    if listener and local_json(origin, "/health").get("status") == "ok":
                        # Recheck after the HTTP roundtrip, not merely after spawn.
                        confirmed = owned_listener(server_identity, port)
                        if not confirmed:
                            raise RuntimeError("Listener vanished during readiness")
                        if profile_name == "dedicated" and requests_gpu_layers(profile["server_args"]):
                            host_policy.require_dedicated_idle(server.pid, require_compute=True)
                            record["ready_gpu_compute_pid"] = server.pid
                        record["endpoint_ownership"] = confirmed
                        write_json(output / "endpoint-ownership.json", confirmed)
                        break
                except (OSError, ValueError):
                    pass
                if (
                    time.monotonic() - load_started
                    > allowances["startup_timeout_seconds"]
                ):
                    raise RuntimeError("Server readiness timeout")
                time.sleep(1)
            record["model_load_seconds"] = time.monotonic() - load_started
            write_json(output / "props.json", local_json(origin, "/props"))
            if args.prefix_warmup_request:
                from harness_lab.inference.prefix_warmup import TIMEOUT_SECONDS

                # Discarded public-prefix stub, outside scored dispatch. Keep the
                # resource guard live while warming, just as during scored work.
                warm_command = client_command("prefix_warmup.py", inputs_sha256)
                warm_started = time.monotonic()
                with (output / "prefix-warmup.log").open("wb") as warm_log:
                    with defer_launch_signals():
                        client = subprocess.Popen(
                            [
                                *warm_command,
                                "--request",
                                str(args.prefix_warmup_request),
                                "--origin",
                                origin,
                                "--output",
                                str(output / "prefix-warmup"),
                                "--timeout",
                                str(TIMEOUT_SECONDS),
                                "--max-generated-tokens",
                                "1",
                            ],
                            stdout=warm_log,
                            stderr=subprocess.STDOUT,
                            close_fds=True,
                        )
                    while client.poll() is None:
                        guard()
                        if server.poll() is not None:
                            raise RuntimeError("Server exited during prefix warm-up")
                        if time.monotonic() - warm_started > TIMEOUT_SECONDS + 10:
                            raise RuntimeError("Prefix warm-up exceeded deadline")
                        wait_for_client_or_next_check(client)
                    if client.returncode != 0:
                        raise RuntimeError("Prefix warm-up failed; see its receipt")
                record["prefix_warmup"] = json.loads(
                    (output / "prefix-warmup/result.json").read_text()
                )
                record["prefix_warmup"]["process_wall_seconds"] = (
                    time.monotonic() - warm_started
                )
            for index, (seed, task) in enumerate(
                (s, t) for s in args.seeds for t in args.tasks
            ):
                guard()
                trial = output / f"trial-{index:02d}-{task}"
                command = [
                    *client_command("run_trial.py", inputs_sha256),
                    "--task",
                    task,
                    "--output",
                    str(trial),
                    "--origin",
                    origin,
                    "--model",
                    artifact["id"],
                    "--sampling",
                    str(output / "sampling.json"),
                    "--protocol",
                    args.protocol,
                    "--seed",
                    str(seed),
                    "--split",
                    args.split,
                ]
                if limits.get("view_image"):
                    command.extend(["--vision-profile", args.profile])
                if args.prefix_warmup_request:
                    command.extend(
                        [
                            "--prefix-warmup-receipt",
                            str(output / "prefix-warmup/result.json"),
                        ]
                    )
                with (output / f"client-{index:02d}.log").open("wb") as client_log:
                    trial_started = time.monotonic()
                    with defer_launch_signals():
                        client = subprocess.Popen(
                            command,
                            env=client_environment(os.environ, accounting, confirmed)
                            | {"HARNESS_DISPATCH_MONOTONIC": str(trial_started)},
                            stdout=client_log,
                            stderr=subprocess.STDOUT,
                            close_fds=True,
                        )
                    while client.poll() is None:
                        guard()
                        if server.poll() is not None:
                            raise RuntimeError("Server exited during trial")
                        if (
                            time.monotonic() - trial_started
                            > limits["task_wall_seconds"] + 30
                        ):
                            raise RuntimeError(
                                "Trial process exceeded cleanup deadline"
                            )
                        wait_for_client_or_next_check(client)
                    record["trials"].append(
                        {
                            "task": task,
                            "seed": seed,
                            "returncode": client.returncode,
                            "path": str(trial),
                            "process_wall_seconds": time.monotonic() - trial_started,
                        }
                    )
                    require_safe_trial(trial, client.returncode)
            record["completed"] = True
        except (Exception, RunCancelled) as error:
            record["error"] = {"type": type(error).__name__, "message": str(error)}
        finally:
            with protected_cleanup():
                stop(client)
                stop(server)
                record["server_stopped"] = server is None or server.poll() is not None
                record["client_stopped"] = client is None or client.poll() is not None
                if log:
                    log.close()
                telemetry.close()
                record["resources_after"] = resources()
                write_json(output / "summary.json", record)
                # Include startup failures and finish bookkeeping before a pending
                # cancellation is delivered on leaving protected cleanup.
                try:
                    registry_receipt = record_campaign(output.parent)
                except (OSError, ValueError, KeyError, TypeError) as error:
                    # Registry bookkeeping cannot change an experiment's outcome.
                    registry_receipt = {
                        "error": str(error),
                        "type": type(error).__name__,
                    }
                write_json(output / "registry-receipt.json", registry_receipt)
    print(json.dumps(record))
    return int(
        not (
            record["completed"]
            and record["server_stopped"]
            and record["client_stopped"]
        )
    )


if __name__ == "__main__":
    sys.exit(main())
