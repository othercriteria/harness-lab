"""Run the outer coding agent or a trusted diagnostic under a Linux user manager."""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import uuid
from pathlib import Path

MIB = 1024**2
CODEX_MIB = 32 * 1024
DIAGNOSTIC_MIB = 512
DIAGNOSTIC_SECONDS = 60


def cgroup_path():
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::/"):
            return Path("/sys/fs/cgroup") / line.removeprefix("0::/")
    raise RuntimeError("A unified cgroup v2 hierarchy is required")


def enter(unit, memory_mib, program, arguments):
    group = cgroup_path()
    required = {"memory.max": str(memory_mib * MIB), "memory.swap.max": "0"}
    if unit.endswith(".service"):
        required["memory.oom.group"] = "1"
    if group.name != unit or any(
        (group / key).read_text().strip() != value for key, value in required.items()
    ):
        raise RuntimeError(f"Kernel resource limits did not match for {unit}")
    os.execv(program, [program, *arguments])


def binary(name):
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"Required executable missing from PATH: {name}")
    return os.path.abspath(path)


def launch(kind, arguments, memory_mib=DIAGNOSTIC_MIB, seconds=DIAGNOSTIC_SECONDS):
    diagnostic = kind == "diagnose"
    suffix = "service" if diagnostic else "scope"
    unit = f"harness-lab-{kind}-{uuid.uuid4().hex}.{suffix}"
    if not diagnostic:
        memory_mib = CODEX_MIB
    runner = binary("systemd-run")
    options = [
        "--user",
        "--quiet",
        "--collect",
        "--expand-environment=no",
        f"--unit={unit}",
        f"--property=MemoryMax={memory_mib * MIB}",
        "--property=MemorySwapMax=0",
    ]
    if diagnostic:
        options += [
            "--pipe",
            "--wait",
            "--same-dir",
            "--service-type=exec",
            "--setenv=PATH",
            "--property=KillMode=control-group",
            "--property=OOMPolicy=kill",
            "--property=TimeoutStopSec=2",
            f"--property=RuntimeMaxSec={seconds}",
            "--property=UnsetEnvironment=BASH_ENV",
        ]
        program, arguments = binary("bash"), ["--noprofile", "--norc", "-s"]
    else:
        options += ["--scope", "--property=OOMPolicy=continue"]
        program = binary("codex")
    command = [
        runner,
        *options,
        "--",
        sys.executable,
        "-I",
        str(Path(__file__).resolve()),
        "--inside",
        unit,
        str(memory_mib),
        program,
        *arguments,
    ]
    print(
        f"Using {unit} ({memory_mib} MiB). Stop with: systemctl --user stop {unit}",
        file=sys.stderr,
        flush=True,
    )
    if not diagnostic:
        os.execv(runner, command)

    # A transient service belongs to the manager, so cancelling its client alone
    # is insufficient. The unit still has its own hard deadline if this client dies.
    def cancel(signum, _frame):
        raise SystemExit(128 + signum)

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, cancel)
    try:
        completed = subprocess.run(command, check=False)
        return (
            completed.returncode
            if completed.returncode >= 0
            else 128 - completed.returncode
        )
    finally:
        for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, signal.SIG_IGN)
        stopped = subprocess.run(
            ["systemctl", "--user", "stop", unit],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=8,
        )
        # A normally exited --collect service can already be unloaded.
        if stopped.returncode not in (0, 5):
            raise RuntimeError(
                f"Could not confirm stop of {unit}: {stopped.stderr.strip()}"
            )


def main():
    if sys.argv[1:2] == ["--inside"]:
        unit, memory_mib, program, *arguments = sys.argv[2:]
        enter(unit, int(memory_mib), program, arguments)
    if sys.argv[1:2] == ["codex"]:
        return launch("codex", sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="kind", required=True)
    sub.add_parser("codex", help="Run Codex with a 32 GiB session ceiling")
    diag = sub.add_parser("diagnose", help="Run a trusted Bash script read from stdin")
    diag.add_argument("--memory-mib", type=int, default=DIAGNOSTIC_MIB)
    diag.add_argument("--seconds", type=int, default=DIAGNOSTIC_SECONDS)
    args = parser.parse_args()
    if not 1 <= args.memory_mib <= DIAGNOSTIC_MIB:
        parser.error(f"--memory-mib must be between 1 and {DIAGNOSTIC_MIB}")
    if not 1 <= args.seconds <= DIAGNOSTIC_SECONDS:
        parser.error(f"--seconds must be between 1 and {DIAGNOSTIC_SECONDS}")
    if sys.stdin.isatty():
        parser.error("Provide a script on stdin, for example using a quoted heredoc")
    return launch(args.kind, [], args.memory_mib, args.seconds)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
