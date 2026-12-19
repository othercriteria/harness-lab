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
from functools import cache
from http.client import HTTPException
from importlib import import_module
from pathlib import Path

from harness_lab.inference.http import NoRedirect
from harness_lab.runtime import host_policy
from harness_lab.runtime.cli import (
    add_pilot_arguments,
    add_run_arguments,
    add_selection,
)
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT, LAB_ROOT, MODELS_ROOT
from harness_lab.runtime.protocol import profiles, protocols, tasks

PROJECT = Path(__file__).resolve().parents[1]
PACKAGE_VERSION = "2.4.6"
PACKAGE_URL = f"https://pypi.org/pypi/mini-swe-agent/{PACKAGE_VERSION}/json"
OLLAMA_URL = "http://127.0.0.1:11434/api/ps"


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


def package_network():
    try:
        with urllib.request.urlopen(PACKAGE_URL, timeout=10) as response:
            version = json.load(response)["info"]["version"]
        if version != PACKAGE_VERSION:
            raise ValueError("Unexpected mini-SWE-agent version in PyPI response")
        return {"url": PACKAGE_URL, "status": "passed", "data": {"version": version}}
    except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
        return {"url": PACKAGE_URL, "status": "failed", "error": str(error)}


def ollama_status():
    # A configured proxy or a redirect must not turn this into an external probe.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(OLLAMA_URL, timeout=10) as response:
            return {"url": OLLAMA_URL, "data": json.load(response)}
    except (OSError, HTTPException, ValueError) as error:
        return {"url": OLLAMA_URL, "error": str(error)}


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


def doctor(probe_write=False, *, probe_package_network=False):
    root, ancestor, mount = storage()
    jobs = {
        "gpu": lambda: command(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used",
                "--format=csv,noheader",
            ]
        ),
        # Override a remote default store while retaining local single-user Nix.
        "nix_daemon": lambda: command(
            ["nix", "store", "info", "--store", "auto", "--json"]
        ),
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
        "ollama": ollama_status,
    }
    profile = host_policy.selected()
    if profile != "skaia":
        del jobs["services"], jobs["ollama"]
    if profile in (None, "cpu"):
        del jobs["gpu"], jobs["user_services"]
    if probe_package_network:
        jobs["package_network"] = package_network
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
        observations = {name: future.result() for name, future in futures.items()}
    write_probe = {"status": "not_requested"}
    if probe_write:
        try:
            if not root.is_dir():
                raise RuntimeError(
                    "Run ./lab setup to create storage"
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
        if name not in {"ollama", "package_network"}
    }
    if probe_package_network:
        checks["package_network"] = observations["package_network"]["status"] == "passed"
    else:
        observations["package_network"] = {"status": "not_requested"}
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
            "No model or service changes. --probe-write tests storage and --report saves results.",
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
    # Each package command owns its argument parser. Load only the selected
    # command so inspecting results does not import the service controller.
    for name, module, help_text in (
        ("session", "harness_lab.delegation.session", "Probe, open or restore a GPU session"),
        ("registry", "harness_lab.inference.registry", "Inspect profiles, weights and timings"),
        ("compare-recipes", "harness_lab.delegation.compare", "Compare ladder and Delegate recipes offline"),
        ("observe", "harness_lab.observatory.server", "Serve the read-only loopback dashboard"),
        ("results", "harness_lab.observatory.summarize_runs", "Read preserved campaign summaries"),
    ):
        command_parser = sub.add_parser(name, help=help_text)
        if sys.argv[1:2] == [name]:
            return import_module(module).main(sys.argv[2:], prog=command_parser.prog)
    preflight = sub.add_parser(
        "doctor",
        help="Inspect local host access (PyPI optional)",
        description="Check local readiness without contacting PyPI by default. "
        "Skaia also queries Ollama on loopback for information only.",
        allow_abbrev=False,
    )
    preflight.add_argument(
        "--require-access",
        action="store_true",
        help="Exit nonzero if a required or explicitly requested check fails",
    )
    preflight.add_argument(
        "--probe-package-network",
        action="store_true",
        help="Query PyPI for the pinned mini-SWE-agent release and include it in the access checks",
    )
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

    @cache
    def ladder_recipes():
        path = PROJECT / "configs/ladder-recipes-v2.json"
        return json.loads(path.read_text())["tasks"]

    ladder = sub.add_parser(
        "ladder", help="Run one task with its current workstation recipe"
    )
    add_selection(ladder, "task", "task", ladder_recipes)
    add_run_arguments(ladder)
    prefix = sub.add_parser(
        "prefix", help="Print the initial public Worker request offline (.venv required)"
    )
    add_selection(prefix, "task", "task", tasks)
    add_selection(prefix, "--profile", "profile", profiles, required=True)
    add_selection(prefix, "--protocol", "protocol", protocols, required=True)
    prefix.add_argument("--seed", type=int, default=42)
    pilot = sub.add_parser("pilot", help="Run a guarded, restoring GPU campaign")
    add_pilot_arguments(pilot)
    args = parser.parse_args()
    if args.action == "prefix":
        from harness_lab.inference.prefix_warmup import current_request

        try:
            request = current_request(
                PROJECT, args.task, args.protocol, args.profile, args.seed
            )
        except ModuleNotFoundError as error:
            prefix.error(f"{error}. Run setup and use .venv/bin/python for prefix.")
        except (ValueError, OSError) as error:
            prefix.error(str(error))
        print(json.dumps(request, indent=2, ensure_ascii=False))
        return 0
    if args.action == "memory":
        from harness_lab.runtime.host_memory import report

        if args.seconds < 1:
            parser.error("--seconds must be positive")
        print(json.dumps(report(args.seconds), indent=2))
        return 0
    if args.action == "ladder":
        selected = ladder_recipes()[args.task]
        split = json.loads(
            (PROJECT / "tasks" / args.task / "task.json").read_text()
        )["split"]
        pilot_args = [
            "--profile", selected["profile"],
            "--output", str(args.output),
            "--tasks", args.task,
            "--protocol", selected["protocol"],
            "--split", split,
            "--weight-verification", args.weight_verification,
            "--seeds", *map(str, args.seeds),
            "--warm-current-prefix",
        ]
    elif args.action == "pilot":
        pilot_args = sys.argv[2:]
    if args.action in ("pilot", "ladder"):
        if args.dry_run:
            from harness_lab.runtime import campaign

            if args.action == "ladder":
                return campaign.run(ladder, pilot.parse_args([*pilot_args, "--dry-run"]))
            return campaign.run(pilot, args)
        python = str(PROJECT / ".venv/bin/python")
        if not os.access(python, os.X_OK):
            launcher = ladder if args.action == "ladder" else pilot
            launcher.error(
                "Run python scripts/lab.py setup before launching, or use --dry-run."
            )
        os.execv(python, [python, str(PROJECT / "scripts/launch_pilot.py"), *pilot_args])
    if args.action == "doctor":
        if args.report and args.report.exists():
            parser.error("Report exists; choose a fresh path")
        result = doctor(
            args.probe_write, probe_package_network=args.probe_package_network
        )
        if args.report:
            with args.report.open("x") as stream:
                json.dump(result, stream, indent=2)
                stream.write("\n")
        print(f"Host profile: {result['host_profile'] or 'unset (CPU checks only)'}")
        print(f"Experiment store: {LAB_ROOT}")
        print(f"Model store and GPU lease: {MODELS_ROOT}")
        for name, passed in result["checks"].items():
            print(f"{'OK' if passed else 'FAIL'} {name}")
        if not args.probe_package_network:
            print("SKIP package_network (use --probe-package-network to query PyPI)")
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
