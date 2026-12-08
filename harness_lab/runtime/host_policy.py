"""Outer operator policy for one workstation GPU. Historical sessions used Skaia."""

import os
import subprocess


def policy(name):
    if name not in ("skaia", "dedicated", "cpu"):
        raise ValueError(
            f"Unknown LOCAL_HARNESS_HOST_PROFILE {name!r}; choose skaia, dedicated or cpu"
        )
    return name


def selected():
    name = os.environ.get("LOCAL_HARNESS_HOST_PROFILE")
    return None if name is None else policy(name)


def gpu_profile():
    name = selected()
    if name is None:
        raise ValueError(
            "Live GPU work requires LOCAL_HARNESS_HOST_PROFILE. "
            "Export LOCAL_HARNESS_HOST_PROFILE=dedicated for an exclusive GPU "
            "or LOCAL_HARNESS_HOST_PROFILE=skaia for Skaia service controls."
        )
    if name == "cpu":
        raise ValueError(
            "CPU profile supports preparation and replay; GPU dispatch requires a GPU host"
        )
    return name


def dedicated_device():
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
        text=True,
        timeout=10,
    ).strip()
    if not result.startswith("GPU-") or len(result.splitlines()) != 1:
        raise RuntimeError("Dedicated profile requires one inspectable NVIDIA GPU")
    return result


def require_dedicated_idle(owned_pid=None, *, require_compute=False):
    """Observe compute clients on the physical GPU, including non-Lab users."""
    servers = subprocess.run(
        ["pgrep", "-x", "llama-server"], capture_output=True, text=True, timeout=10
    )
    if servers.returncode not in (0, 1):
        raise RuntimeError("Cannot inspect inference servers")
    compute = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader,nounits"],
        text=True, timeout=10,
    ).splitlines()
    pids = servers.stdout.splitlines() + compute
    if any(not pid.strip().isdigit() or int(pid) != owned_pid for pid in pids):
        raise RuntimeError(
            "Dedicated host has another inference server, GPU compute client or an unreadable PID"
        )
    if require_compute and not compute:
        raise RuntimeError(
            "Explicit GPU layers requested but the ready backend is absent from NVIDIA compute clients"
        )
