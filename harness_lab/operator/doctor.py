"""Check local readiness without contacting PyPI by default.

Skaia also queries Ollama on loopback for information only.
"""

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
from http.client import HTTPException
from pathlib import Path

from harness_lab.inference.http import NoRedirect
from harness_lab.operator import PROJECT, privacy
from harness_lab.runtime import host_policy
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT, LAB_ROOT, MODELS_ROOT
from harness_lab.runtime.protocol import MINI_VERSION as PACKAGE_VERSION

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
    return (
        not root.is_relative_to(DEFAULT_LAB_ROOT) or mount["stdout"] == "slowdisk/bulk"
    )


def prepare_storage():
    root, _, mount = storage()
    if not storage_mount_ok(root, mount):
        raise RuntimeError(f"Cannot verify the backing mount for {root}: {mount}")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for relative in ("runs", "sessions", "cache/uv"):
        destination = root / relative
        if not destination.resolve().is_relative_to(root):
            raise RuntimeError(f"Storage symlink escapes root: {destination}")
        destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def doctor(probe_write=False, *, probe_package_network=False, inventory=False, evidence_dirs=()):
    root, ancestor, mount = storage()
    # An ancestor mount suffices to provision storage, never to attest an existing store.
    is_directory = root.is_dir()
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
            if not is_directory:
                raise RuntimeError(f"Experiment store missing or not a directory: {root}")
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
        checks["package_network"] = (
            observations["package_network"]["status"] == "passed"
        )
    else:
        observations["package_network"] = {"status": "not_requested"}
    checks["storage_mount"] = is_directory and storage_mount_ok(root, mount)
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
            "is_directory": is_directory,
            "models_root": str(MODELS_ROOT),
            "ancestor": str(ancestor),
            "mount": mount,
            "write_probe": write_probe,
            "privacy": privacy.audit(root, deep=inventory, extra=list(evidence_dirs)),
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


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--require-access",
        action="store_true",
        help="Exit nonzero if a required or explicitly requested check fails",
    )
    parser.add_argument(
        "--probe-package-network",
        action="store_true",
        help="Query PyPI for the pinned mini-SWE-agent release and include it in the access checks",
    )
    parser.add_argument(
        "--probe-write",
        action="store_true",
        help="Test a temporary write in existing bulk root",
    )
    parser.add_argument(
        "--evidence-inventory", action="store_true",
        help="Inspect record permissions under known indexes, without reading contents",
    )
    parser.add_argument(
        "--evidence-dir", action="append", default=[], type=Path, metavar="PATH",
        help="Also check a staging or scratch directory boundary (repeatable)",
    )
    parser.add_argument("--report", type=Path, help="Save a new JSON report")
    args = parser.parse_args(argv)
    if args.report and args.report.exists():
        parser.error("Report exists; choose a fresh path")
    result = doctor(
        args.probe_write, probe_package_network=args.probe_package_network,
        inventory=args.evidence_inventory,
        evidence_dirs=[path.absolute() for path in args.evidence_dir],
    )
    if args.report:
        with open(args.report, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    print(f"Host profile: {result['host_profile'] or 'unset (CPU checks only)'}")
    print(f"Experiment store: {LAB_ROOT}")
    if not result["storage"]["is_directory"]:
        print("Missing or not a directory. Check LOCAL_HARNESS_ROOT before running setup.")
    print(f"Model store and GPU lease: {MODELS_ROOT}")
    audit = result["storage"]["privacy"]
    print(f"Evidence permissions ({audit['scope']}): {audit['root']['status']}")
    for name, entry in (audit["indexes"] | audit["extra"]).items():
        counts = " ".join(f"{key}={n}" for key, n in sorted(entry.get("counts", {}).items()))
        print(f"  {ascii(name)}: {entry['status']} {counts}".rstrip())
        for example in entry.get("examples", []):
            print(f"    inspect {ascii(example)}")
    if not args.evidence_inventory:
        print("Use --evidence-inventory to check existing records.")
    print(audit["limitations"])
    for name, passed in result["checks"].items():
        print(f"{'OK' if passed else 'FAIL'} {name}")
    if not args.probe_package_network:
        print("SKIP package_network (use --probe-package-network to query PyPI)")
    if not args.probe_write:
        print("Bulk write access untested; use --probe-write to check it.")
    print("This is an access check, not a candidate sandbox validation.")
    return int(args.require_access and not result["passed"])
