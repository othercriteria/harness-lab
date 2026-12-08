"""Current admission gate for trusted historical experiment launchers.

Use this entrypoint when replaying frozen wrappers that predate the delegated-job
recovery latch. It performs no service changes. Never expose it to local models.
"""

import argparse
import os
import sys

from harness_lab.runtime.ollama import gpu_experiment_lock


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s [--] COMMAND [ARG ...]")
    parser.add_argument("command", nargs=argparse.REMAINDER, metavar="COMMAND")
    argv = parser.parse_args(argv).command
    if argv[:1] == ["--"]:
        argv = argv[1:]
    if not argv:
        parser.error("supply a command to run under the GPU lease")
    if os.environ.get("BIG_MODELS_GPU_LOCK_FD"):
        parser.error("a GPU lease is already inherited")
    with gpu_experiment_lock() as lease:
        os.set_inheritable(lease.fileno(), True)
        environment = os.environ | {"BIG_MODELS_GPU_LOCK_FD": str(lease.fileno())}
        os.execvpe(argv[0], argv, environment)


if __name__ == "__main__":
    main(sys.argv[1:])
