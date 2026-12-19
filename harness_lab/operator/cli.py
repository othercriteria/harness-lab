"""Local Harness Lab project conveniences. The pilot and ladder commands launch guarded GPU work."""

import argparse
import json
import os
import subprocess
import sys
from functools import cache
from importlib import import_module

from harness_lab.operator import PROJECT
from harness_lab.operator.checks import add_jobs
from harness_lab.runtime.cli import (
    add_pilot_arguments,
    add_run_arguments,
    add_selection,
)
from harness_lab.runtime.protocol import profiles, protocols, tasks


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("codex", help="Run outer Codex under a 32 GiB memory ceiling")
    sub.add_parser("diagnose", help="Run a bounded outer Bash diagnostic from stdin")
    if argv[:1] in (["codex"], ["diagnose"]):
        os.execv(
            sys.executable,
            [
                sys.executable,
                "-I",
                str(PROJECT / "scripts/guarded_host.py"),
                *argv,
            ],
        )
    # Each package command owns its argument parser. Load only the selected
    # command so inspecting results does not import the service controller.
    for name, module, help_text in (
        (
            "doctor",
            "harness_lab.operator.doctor",
            "Inspect local host access (PyPI optional)",
        ),
        (
            "session",
            "harness_lab.delegation.session",
            "Probe, open or restore a GPU session",
        ),
        (
            "registry",
            "harness_lab.inference.registry",
            "Inspect profiles, weights and timings",
        ),
        (
            "compare-recipes",
            "harness_lab.delegation.compare",
            "Compare ladder and Delegate recipes offline",
        ),
        (
            "observe",
            "harness_lab.observatory.server",
            "Serve the read-only loopback dashboard",
        ),
        (
            "results",
            "harness_lab.observatory.summarize_runs",
            "Read preserved campaign summaries",
        ),
    ):
        command_parser = sub.add_parser(name, help=help_text)
        if argv[:1] == [name]:
            return import_module(module).main(argv[1:], prog=command_parser.prog)
    sub.add_parser(
        "setup", help="Prepare bulk cache and lock/install Python dependencies"
    )
    check = sub.add_parser(
        "check",
        help="Run lint, types, Node tests, full Python discovery and host-eligible fixtures",
    )
    add_jobs(check)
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
        "prefix",
        help="Print the initial public Worker request offline (.venv required)",
    )
    add_selection(prefix, "task", "task", tasks)
    add_selection(prefix, "--profile", "profile", profiles, required=True)
    add_selection(prefix, "--protocol", "protocol", protocols, required=True)
    prefix.add_argument("--seed", type=int, default=42)
    pilot = sub.add_parser("pilot", help="Run a guarded, restoring GPU campaign")
    add_pilot_arguments(pilot)
    args = parser.parse_args(argv)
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
        split = json.loads((PROJECT / "tasks" / args.task / "task.json").read_text())[
            "split"
        ]
        pilot_args = [
            "--profile",
            selected["profile"],
            "--output",
            str(args.output),
            "--tasks",
            args.task,
            "--protocol",
            selected["protocol"],
            "--split",
            split,
            "--weight-verification",
            args.weight_verification,
            "--seeds",
            *map(str, args.seeds),
            "--warm-current-prefix",
        ]
    elif args.action == "pilot":
        pilot_args = argv[1:]
    if args.action in ("pilot", "ladder"):
        if args.dry_run:
            from harness_lab.runtime import campaign

            if args.action == "ladder":
                return campaign.run(
                    ladder, pilot.parse_args([*pilot_args, "--dry-run"])
                )
            return campaign.run(pilot, args)
        python = str(PROJECT / ".venv/bin/python")
        if not os.access(python, os.X_OK):
            launcher = ladder if args.action == "ladder" else pilot
            launcher.error(
                "Run python scripts/lab.py setup before launching, or use --dry-run."
            )
        os.execv(
            python, [python, str(PROJECT / "scripts/launch_pilot.py"), *pilot_args]
        )
    if args.action == "setup":
        from harness_lab.operator.doctor import prepare_storage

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
        jobs = ["--jobs", str(args.jobs)]
        commands = [
            ["poe", "lint"],
            ["poe", "typecheck"],
            ["poe", "test-js"],
            [str(python), "-m", "tests.run", "--full", *jobs],
            [sys.executable, "scripts/check_fixtures.py", "--host-eligible", *jobs],
        ]
    for command in commands:
        result = subprocess.run(command, cwd=PROJECT, env=env, check=False)
        if result.returncode:
            return result.returncode
    return 0
