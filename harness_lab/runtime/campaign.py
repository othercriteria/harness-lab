"""Launch one reviewed GPU transaction; restoration owners remain outside caps."""

import argparse
import json
import os
import shutil
from pathlib import Path

from harness_lab.runtime import host_policy
from harness_lab.runtime.cli import add_pilot_arguments
from harness_lab.runtime.protocol import (
    RUNS_ROOT,
    admit_tasks,
    campaign_timeout,
    load_protocol,
    require_task_protocol,
    server_resources,
)
from harness_lab.runtime.sandbox import write_json
from harness_lab.runtime.sources import copy_package, manifest

PROJECT = Path(__file__).resolve().parents[2]


def launch_plan(args):
    """Validate the selections and construct the exact command without side effects."""
    host = host_policy.gpu_profile()
    output = args.output.resolve()
    warmup = args.prefix_warmup_request
    if (args.warm_current_prefix or warmup) and len(args.tasks) != 1:
        raise ValueError("Prefix warm-up requires one task per campaign")
    if args.warm_current_prefix:
        warmup = output / "current-prefix.json"
    elif warmup:
        from harness_lab.inference.prefix_warmup import initial_request

        warmup = warmup.resolve(strict=True)
        initial_request(json.loads(warmup.read_text()))

    admit_tasks(args.tasks, args.split)
    limits = load_protocol(args.protocol)
    for task in args.tasks:
        metadata = json.loads((PROJECT / "tasks" / task / "task.json").read_text())
        require_task_protocol(metadata, limits)
    profile = json.loads((PROJECT / "configs/servers.json").read_text())[args.profile]
    resources = server_resources(profile)
    budget = campaign_timeout(
        limits,
        len(args.tasks) * len(args.seeds),
        resources["setup_allowance_seconds"],
    )
    if warmup:
        from harness_lab.inference.prefix_warmup import TIMEOUT_SECONDS

        budget += TIMEOUT_SECONDS + 30
    if not output.is_relative_to(RUNS_ROOT) or output.exists():
        raise ValueError(f"Use a fresh output directory under {RUNS_ROOT}")
    python = str(PROJECT / ".venv/bin/python")
    command = [
        python,
        str(PROJECT / "scripts/serve_trial.py"),
        "--profile",
        args.profile,
        "--output",
        str(output / "experiment"),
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
    if warmup:
        command.extend(["--prefix-warmup-request", str(warmup)])
    wrappers = [
        (
            "with_memory_scope.py",
            "memory",
            [
                "--memory-max-gib",
                str(resources["memory_max_gib"]),
                "--minimum-available-gib",
                str(resources["minimum_available_gib"]),
                "--command-timeout",
                str(budget),
                "--shutdown-timeout",
                "90",
                "--require-inherited-gpu-lock",
                "--whole-command-global-guard",
            ],
        ),
    ]
    if host == "dedicated":
        wrappers.append(("with_dedicated_gpu.py", "", []))
    else:
        wrappers += [
            (
                "with_ollama_released.py",
                "ollama",
                ["--command-timeout", str(budget + 120)],
            ),
            (
                "with_speech_released.py",
                "voice",
                ["--command-timeout", str(budget + 300)],
            ),
            (
                "with_background_released.py",
                "background",
                ["--command-timeout", str(budget + 600)],
            ),
        ]
    for script, name, flags in wrappers:
        command = [
            python,
            str(PROJECT / "scripts" / script),
            "--output",
            str(output / name),
            *flags,
            "--",
            *command,
        ]
    return output, command


def run(parser, args):
    try:
        output, command = launch_plan(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.dry_run:
        print(json.dumps(command, indent=2))
        return
    output.mkdir(parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    for name in ("scripts", "configs"):
        shutil.copytree(
            PROJECT / name, inputs / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    (inputs / "tasks").mkdir()
    for task in dict.fromkeys(args.tasks):
        shutil.copytree(
            PROJECT / "tasks" / task,
            inputs / "tasks" / task,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    for name in ("uv.lock", "flake.lock", "pyproject.toml"):
        shutil.copyfile(PROJECT / name, inputs / name)
    copy_package(PROJECT, inputs, task_names=args.tasks)
    if args.warm_current_prefix:
        from harness_lab.inference.prefix_warmup import current_request

        request = current_request(
            inputs, args.tasks[0], args.protocol, args.profile, args.seeds[0]
        )
        write_json(output / "current-prefix.json", request)
    write_json(output / "inputs.json", manifest(inputs))
    write_json(output / "command.json", command)
    os.execv(command[0], command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_pilot_arguments(parser)
    return run(parser, parser.parse_args())


if __name__ == "__main__":
    main()
