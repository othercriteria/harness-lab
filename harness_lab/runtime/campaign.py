"""Launch one reviewed GPU transaction; restoration owners remain outside caps."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from harness_lab.runtime import host_policy
from harness_lab.runtime.cli import add_pilot_arguments
from harness_lab.runtime.config_capture import copy_selected
from harness_lab.runtime.protocol import (
    RUNS_ROOT,
    admit_tasks,
    campaign_timeout,
    ladder_profile,
    load_protocol,
    require_task_protocol,
    server_resources,
)
from harness_lab.runtime.sandbox import write_json
from harness_lab.runtime.sources import copy_package, manifest

PROJECT = Path(__file__).resolve().parents[2]


def launch_plan(args, output, source):
    """Preview from the checkout or plan from the captured configuration."""
    host = host_policy.gpu_profile()
    inputs = output / "inputs"
    warmup = None
    if args.warm_current_prefix:
        warmup = inputs / "current-prefix.json"
    elif args.prefix_warmup_request:
        warmup = inputs / "fixed-prefix.json"
    if warmup and len(args.tasks) != 1:
        raise ValueError("Prefix warm-up requires one task per campaign")

    admit_tasks(args.tasks, args.split, source)
    limits = load_protocol(args.protocol, source)
    for task in args.tasks:
        metadata = json.loads((source / "tasks" / task / "task.json").read_text())
        require_task_protocol(metadata, limits)
    profile = ladder_profile(args.profile, limits, source)
    resources = server_resources(profile)
    budget = campaign_timeout(
        limits,
        len(args.tasks) * len(args.seeds),
        resources["setup_allowance_seconds"],
    )
    if warmup:
        from harness_lab.inference.prefix_warmup import TIMEOUT_SECONDS

        budget += TIMEOUT_SECONDS + 30
    python = str(PROJECT / ".venv/bin/python")
    command = [
        python,
        str(inputs / "scripts/serve_trial.py"),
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
            str(inputs / "scripts" / script),
            "--output",
            str(output / name),
            *flags,
            "--",
            *command,
        ]
    return command


def capture_configs(args, output):
    source = PROJECT / "configs"
    target = output / "inputs/configs"
    # Only this path has been qualified with a reduced catalog. In particular,
    # mvp uses pilot.json and mixed batches may have other dependencies.
    if (
        set(args.tasks) == {"release-channel"}
        and args.protocol != "mvp"
        and not load_protocol(args.protocol, PROJECT).get("view_image")
    ):
        provenance = copy_selected(source, target, args.profile, args.protocol)
        write_json(output / "config-source.json", provenance)
    else:
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))


def capture(args, output, fixed_request):
    output.mkdir(mode=0o700, parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    shutil.copytree(
        PROJECT / "scripts", inputs / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    capture_configs(args, output)
    (inputs / "tasks").mkdir()
    for task in dict.fromkeys(args.tasks):
        shutil.copytree(
            PROJECT / "tasks" / task,
            inputs / "tasks" / task,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        if task in {"reservation-proof", "reservation-batch", "reservation-loop"}:
            from harness_lab.task_graders.reservation import freeze_guest

            freeze_guest(inputs / "tasks" / task)
    for name in ("uv.lock", "flake.lock", "pyproject.toml"):
        shutil.copyfile(PROJECT / name, inputs / name)
    copy_package(PROJECT, inputs, task_names=args.tasks)
    if args.warm_current_prefix:
        # Render with the same captured imports as the scored first turn.
        request = subprocess.check_output(
            [
                str(PROJECT / ".venv/bin/python"),
                str(inputs / "scripts/lab.py"),
                "prefix",
                args.tasks[0],
                "--protocol",
                args.protocol,
                "--profile",
                args.profile,
                "--seed",
                str(args.seeds[0]),
            ]
        )
        write_json(inputs / "current-prefix.json", json.loads(request))
    elif fixed_request is not None:
        (inputs / "fixed-prefix.json").write_bytes(fixed_request)
    write_json(output / "inputs.json", manifest(inputs))
    return inputs


def run(parser, args):
    try:
        output = args.output.resolve()
        if not output.is_relative_to(RUNS_ROOT) or output.exists():
            raise ValueError(f"Use a fresh output directory under {RUNS_ROOT}")
        command = launch_plan(args, output, PROJECT)
        fixed_request = None
        if args.prefix_warmup_request:
            from harness_lab.inference.prefix_warmup import read_request

            fixed_request, _ = read_request(args.prefix_warmup_request)
        if args.dry_run:
            print(json.dumps(command, indent=2))
            return
        inputs = capture(args, output, fixed_request)
        # Recheck admission and derive guard budgets from the captured bytes.
        command = launch_plan(args, output, inputs)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    write_json(output / "command.json", command)
    os.execv(command[0], command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_pilot_arguments(parser)
    return run(parser, parser.parse_args())


if __name__ == "__main__":
    main()
