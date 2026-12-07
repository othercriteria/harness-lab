"""Enter the guarded memory supervisor without releasing any host services."""

import argparse
import os
from pathlib import Path

from harness_lab.runtime import host_policy, ollama
from harness_lab.runtime.paths import RUNS_ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    output = args.output.resolve()
    if (
        output == RUNS_ROOT
        or not output.is_relative_to(RUNS_ROOT)
        or args.command[:1] != ["--"]
        or len(args.command) < 2
    ):
        parser.error("Expected a campaign directory and -- COMMAND")
    if host_policy.gpu_profile() != "dedicated":
        parser.error("Requires the dedicated host profile")
    with ollama.gpu_experiment_lock() as lease:
        device = host_policy.dedicated_device()
        host_policy.require_dedicated_idle()
        ollama.durable_json(
            output / "host-policy.json",
            {
                "host_profile": "dedicated",
                "device": device,
                "managed_services": [],
                "supervisor_pid": os.getpid(),
            },
        )
        os.set_inheritable(lease.fileno(), True)
        os.execve(
            args.command[1],
            args.command[1:],
            os.environ | {"BIG_MODELS_GPU_LOCK_FD": str(lease.fileno())},
        )


if __name__ == "__main__":
    main()
