"""Local Harness Lab project conveniences. The pilot and ladder commands launch guarded GPU work."""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness_lab.runtime import host_policy
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT, LAB_ROOT, MODELS_ROOT
from harness_lab.runtime.protocol import profiles, protocols, tasks

PROJECT = Path(__file__).resolve().parents[1]


def command(argv, timeout=15):
    try:
        result = subprocess.run(
            argv,
            cwd=PROJECT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "argv": argv,
            "returncode": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"argv": argv, "error": str(error)}


def get_json(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.load(response)
        if "pypi.org" in url:
            data = {"version": data["info"]["version"]}
        return {"url": url, "data": data}
    except (OSError, ValueError, KeyError) as error:
        return {"url": url, "error": str(error)}


def storage():
    root = LAB_ROOT
    ancestor = root
    while not ancestor.exists():
        ancestor = ancestor.parent
    mount = command(["findmnt", "-n", "-o", "SOURCE", "-T", str(ancestor)])
    return root, ancestor, mount


def storage_mount_ok(root, mount):
    if mount.get("returncode") != 0 or not mount["stdout"]:
        return False
    return not root.is_relative_to(DEFAULT_LAB_ROOT) or mount["stdout"] == "slowdisk/bulk"


def prepare_storage():
    root, _, mount = storage()
    if not storage_mount_ok(root, mount):
        raise RuntimeError(f"Cannot verify the backing mount for {root}: {mount}")
    for relative in ("runs", "sessions", "cache/uv"):
        destination = root / relative
        if not destination.resolve().is_relative_to(root):
            raise RuntimeError(f"Storage symlink escapes root: {destination}")
        destination.mkdir(parents=True, exist_ok=True)
    return root


def doctor(probe_write=False):
    root, ancestor, mount = storage()
    jobs = {
        "gpu": lambda: command(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used",
                "--format=csv,noheader",
            ]
        ),
        "nix_daemon": lambda: command(["nix", "store", "info", "--json"]),
        "services": lambda: command(
            [
                "systemctl",
                "show",
                "ollama-background.target",
                "gpu-voice.target",
                "--property=Id,LoadState,ActiveState,SubState",
                "--no-pager",
            ]
        ),
        "user_services": lambda: command(
            ["systemctl", "--user", "show", "--property=Version"]
        ),
        "ollama": lambda: get_json("http://127.0.0.1:11434/api/ps"),
        "package_network": lambda: get_json(
            "https://pypi.org/pypi/mini-swe-agent/2.4.6/json"
        ),
    }
    profile = host_policy.selected()
    if profile != "skaia":
        del jobs["services"], jobs["ollama"]
    if profile in (None, "cpu"):
        del jobs["gpu"], jobs["user_services"]
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
        observations = {name: future.result() for name, future in futures.items()}
    write_probe = {"status": "not_requested"}
    if probe_write:
        try:
            if not root.is_dir():
                raise RuntimeError(
                    "Run ./lab setup or the resume helper to create storage"
                )
            if not storage_mount_ok(root, mount):
                raise RuntimeError("Wrong storage mount")
            with tempfile.TemporaryFile(dir=root) as stream:
                stream.write(b"local-harness-access-probe\n")
                stream.flush()
            write_probe = {"status": "passed"}
        except (OSError, RuntimeError) as error:
            write_probe = {"status": "failed", "error": str(error)}
    checks = {
        name: value.get("returncode") == 0
        for name, value in observations.items()
        if "url" not in value
    }
    checks["package_network"] = "data" in observations["package_network"]
    checks["storage_mount"] = storage_mount_ok(root, mount)
    if probe_write:
        checks["bulk_write"] = write_probe["status"] == "passed"
    return {
        "host_profile": profile,
        "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "python": sys.version,
        "executable": sys.executable,
        "tools": {
            name: shutil.which(name) for name in ("uv", "ruff", "bwrap", "systemd-run")
        },
        "storage": {
            "root": str(root),
            "models_root": str(MODELS_ROOT),
            "ancestor": str(ancestor),
            "mount": mount,
            "write_probe": write_probe,
        },
        "observations": observations,
        "checks": checks,
        "passed": all(checks.values()),
        "limitations": [
            "No model or service mutations; only --probe-write performs a temporary write",
            "Does not verify service-control authorization or candidate-code containment",
            "Ollama observation is informational; a dedicated llama.cpp server can be used",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("codex", help="Run outer Codex under a 32 GiB memory ceiling")
    sub.add_parser("diagnose", help="Run a bounded outer Bash diagnostic from stdin")
    if sys.argv[1:2] in (["codex"], ["diagnose"]):
        os.execv(
            sys.executable,
            [
                sys.executable,
                "-I",
                str(PROJECT / "scripts/guarded_host.py"),
                *sys.argv[1:],
            ],
        )
    sub.add_parser("session", help="Probe, open or restore a delegated GPU work session")
    if sys.argv[1:2] == ["session"]:
        from harness_lab.delegation.session import main as session_main

        return session_main(sys.argv[2:])
    preflight = sub.add_parser("doctor", help="Inspect host access; no service changes")
    preflight.add_argument("--require-access", action="store_true")
    preflight.add_argument(
        "--probe-write",
        action="store_true",
        help="Test a temporary write in existing bulk root",
    )
    preflight.add_argument("--report", type=Path, help="Save a new JSON report")
    sub.add_parser(
        "setup", help="Prepare bulk cache and lock/install Python dependencies"
    )
    sub.add_parser(
        "check",
        help="Run maintained lint and types, full Python test discovery and host-eligible fixtures",
    )
    memory = sub.add_parser(
        "memory", help="Sample host RAM, swap traffic and memory stalls"
    )
    memory.add_argument(
        "--seconds", type=int, default=5, help="Observation interval (default 5)"
    )
    ladder = sub.add_parser(
        "ladder", help="Run one task with its current workstation recipe"
    )
    ladder.add_argument("task")
    ladder.add_argument("--output", type=Path, required=True)
    ladder.add_argument("--seeds", nargs="+", type=int, default=[42])
    ladder.add_argument("--dry-run", action="store_true")
    ladder.add_argument(
        "--weight-verification", choices=("full", "metadata"), default="full"
    )
    pilot = sub.add_parser("pilot", help="Run a guarded, restoring GPU campaign")
    pilot.add_argument("--profile", choices=profiles(), required=True)
    pilot.add_argument("--output", type=Path, required=True)
    pilot.add_argument(
        "--tasks",
        nargs="+",
        choices=tasks(),
        default=["config-overlay"],
    )
    pilot.add_argument("--dry-run", action="store_true")
    pilot.add_argument("--protocol", choices=protocols(), default="mvp")
    pilot.add_argument("--seeds", nargs="+", type=int, default=[42])
    pilot.add_argument(
        "--weight-verification", choices=("full", "metadata"), default="full"
    )
    pilot.add_argument(
        "--split", choices=["development", "reserved"], default="development"
    )
    results = sub.add_parser("results", help="Read preserved campaign summaries")
    results.add_argument("campaigns", nargs="+", type=Path)
    results.add_argument("--report", type=Path)
    observer = sub.add_parser("observe", help="Serve the read-only loopback dashboard")
    observer.add_argument("--example", action="store_true", help="Open the bundled historical Worker excerpt")
    observer.add_argument("--port", type=int, help="Loopback port (live default: 8765; example: automatic)")
    registry = sub.add_parser(
        "registry", help="Inspect profiles, verify weights, or record timing evidence"
    )
    registry.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "memory":
        from harness_lab.runtime.host_memory import report

        if args.seconds < 1:
            parser.error("--seconds must be positive")
        print(json.dumps(report(args.seconds), indent=2))
        return 0
    if args.action == "registry":
        from harness_lab.inference.registry import main as registry_main

        return registry_main(args.arguments)
    if args.action == "observe":
        os.execv(
            sys.executable,
            [
                sys.executable,
                str(PROJECT / "scripts/observe.py"),
                *(["--port", str(args.port)] if args.port is not None else []),
                *(["--example"] if args.example else []),
            ],
        )
    warmup = None
    if args.action == "ladder":
        selections = json.loads(
            (PROJECT / "configs/ladder-recipes-v2.json").read_text()
        )["tasks"]
        if args.task not in selections:
            parser.error(
                f"Unknown ladder task {args.task!r}. Choose from {', '.join(selections)}"
            )
        selected = selections[args.task]
        args.profile, args.protocol = selected["profile"], selected["protocol"]
        args.tasks = [args.task]
        args.split = json.loads(
            (PROJECT / "tasks" / args.task / "task.json").read_text()
        )["split"]
        warmup = PROJECT / selected["warm_request"]
    if args.action in ("pilot", "ladder", "results"):
        if args.action in ("pilot", "ladder"):
            host_policy.gpu_profile()
            argv = [
                str(PROJECT / ".venv/bin/python"),
                str(PROJECT / "scripts/launch_pilot.py"),
                "--profile",
                args.profile,
                "--output",
                str(args.output),
                "--tasks",
                *args.tasks,
                "--protocol",
                args.protocol,
                "--split",
                args.split,
                "--weight-verification",
                args.weight_verification,
                "--seeds",
                *map(str, args.seeds),
            ]
            if warmup is not None:
                argv.extend(["--prefix-warmup-request", str(warmup)])
            if args.dry_run:
                argv.append("--dry-run")
        else:
            argv = [
                sys.executable,
                str(PROJECT / "scripts/summarize_runs.py"),
                *map(str, args.campaigns),
            ]
            if args.report:
                argv.extend(["--report", str(args.report)])
        os.execv(argv[0], argv)
    if args.action == "doctor":
        if args.report and args.report.exists():
            parser.error("Report exists; choose a fresh path")
        result = doctor(args.probe_write)
        if args.report:
            with args.report.open("x") as stream:
                json.dump(result, stream, indent=2)
                stream.write("\n")
        print(f"Host profile: {result['host_profile'] or 'unset (CPU checks only)'}")
        print(f"Experiment store: {LAB_ROOT}")
        print(f"Model store and GPU lease: {MODELS_ROOT}")
        for name, passed in result["checks"].items():
            print(f"{'OK' if passed else 'FAIL'} {name}")
        if not args.probe_write:
            print("Bulk write access untested; use --probe-write to check it.")
        print("This is an access check, not a candidate sandbox validation.")
        return int(args.require_access and not result["passed"])
    if args.action == "setup":
        root = prepare_storage()
        env = os.environ | {"UV_CACHE_DIR": str(root / "cache/uv")}
        lock_command = (
            ["uv", "lock", "--check"]
            if (PROJECT / "uv.lock").exists()
            else ["uv", "lock", "--python", sys.executable]
        )
        commands = [
            lock_command,
            ["uv", "sync", "--locked", "--python", sys.executable],
        ]
    else:
        env = os.environ.copy()
        python = PROJECT / ".venv/bin/python"
        if not python.is_file():
            parser.error(
                "check needs the locked Python runtime; run uv sync --locked in the project dev shell"
            )
        commands = [
            ["poe", "lint"],
            ["poe", "typecheck"],
            ["ruff", "check", "--select", "E9,F63,F7,F82", "scripts", "tasks", "tests"],
            [str(python), "-m", "unittest", "discover", "-s", "tests", "-q"],
            [sys.executable, "scripts/check_fixtures.py", "--host-eligible"],
        ]
    for argv in commands:
        result = subprocess.run(argv, cwd=PROJECT, env=env, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"lab: {error}", file=sys.stderr)
        raise SystemExit(1) from error
