"""Fetch pinned Harbor packages and rehearse supported offline task overlays."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.request
from pathlib import Path
from uuid import uuid4

if __package__:
    from .prepare import REVISION, TASKS, prepare_task, upgrade_preparation
else:
    from prepare import REVISION, TASKS, prepare_task, upgrade_preparation

EXAMPLE = Path(__file__).resolve().parent
MANIFEST_SHA256 = "d90b4389992d07ed6f4ab8de963a70241eaa4b60072eeaec4c3b261b6c4a6dd8"


def dataset_pins(root):
    path = root / f"terminal-bench-{REVISION}.toml"
    if path.exists():
        raw = path.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/harbor-framework/terminal-bench-2-1/{REVISION}/tasks/dataset.toml"
        with urllib.request.urlopen(url, timeout=30) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Terminal-Bench dataset manifest differs from the pin")
    if not path.exists():
        path.write_bytes(raw)
    return {
        task["name"]: task["digest"] for task in tomllib.loads(raw.decode())["tasks"]
    }


async def fetch(root, names):
    from harbor.models.task.id import PackageTaskId
    from harbor.publisher.packager import Packager
    from harbor.tasks.client import TaskClient

    refs = [TASKS.get(name, {}).get("package", name) for name in names]
    pins = dataset_pins(root) if any("/" not in n for n in refs) else {}
    ids = []
    for name in refs:
        if "/" in name:
            package, digest = name.split("@")
        else:
            package = f"terminal-bench/{name}"
            if package not in pins:
                raise ValueError(f"No {package} in the pinned Terminal-Bench dataset")
            digest = pins[package]
        org, task = package.split("/")
        ids.append(PackageTaskId(org=org, name=task, ref=digest))
    cache = root / "packages"
    package_paths = [
        cache / pkg.org / pkg.name / pkg.ref.removeprefix("sha256:") for pkg in ids
    ]
    missing = [
        pkg for pkg, path in zip(ids, package_paths, strict=True) if not path.exists()
    ]
    if missing:
        await TaskClient().download_tasks(missing, output_dir=cache)
    paths = {}
    for name, pkg, path in zip(names, ids, package_paths, strict=True):
        for entry in path.rglob("*"):
            if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
                raise ValueError(f"Unexpected package entry: {entry}")
        digest, files = Packager.compute_content_hash(path)
        if f"sha256:{digest}" != pkg.ref or set(files) != {
            p for p in path.rglob("*") if p.is_file()
        }:
            raise ValueError(
                f"Package contents differ from {pkg.org}/{pkg.name}@{pkg.ref}: {path}"
            )
        print(f"{pkg.org}/{pkg.name}@{pkg.ref} → {path}", flush=True)
        paths[name] = path
    return paths


def inspect_image(task, source):
    """Report candidate pins from the named upstream tag without executing the image."""
    config = tomllib.loads((source / "task.toml").read_text())
    image = config["environment"]["docker_image"]
    if not re.fullmatch(rf"alexgshaw/{re.escape(task)}:[a-zA-Z0-9_.-]+", image):
        raise ValueError(f"Unexpected Terminal-Bench upstream image: {image}")
    subprocess.run(["docker", "pull", image], check=True)
    info = json.loads(subprocess.check_output(["docker", "image", "inspect", image]))[0]
    repo = image.split(":")[0]
    digests = [
        ref.split("@")[1] for ref in info["RepoDigests"] if ref.startswith(repo + "@")
    ]
    if len(digests) != 1:
        raise ValueError(f"Expected one digest for {image}: {digests}")
    print(
        json.dumps(
            {
                "task": task,
                "image": image,
                "digest": digests[0],
                "workdir": info["Config"]["WorkingDir"],
                "upstream_artifacts": config["artifacts"],
            },
            indent=2,
        ),
        flush=True,
    )


def controller_environment(root):
    home = root / "controller-home"
    home.mkdir(parents=True, exist_ok=True)
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "HARBOR_SMOKE_ROOT": str(root),
        "HARBOR_TELEMETRY": "0",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    }


def controls(root, tasks, env):
    label = uuid4().hex[:10]
    for task in tasks:
        for agent in ("oracle", "nop", "worker-control"):
            name = f"hx-{task}-{agent}-{label}"
            print(f"{task} / {agent} → {root / 'trials' / name}", flush=True)
            subprocess.run(
                [
                    root / ".venv/bin/python",
                    EXAMPLE / "trial.py",
                    task,
                    agent,
                    name,
                    "--prepared-images",
                    "--task-timeout",
                ],
                env=env,
                check=True,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Experiment directory on bulk storage")
    parser.add_argument(
        "tasks",
        nargs="+",
        help="Lab overlay names, or org/name@sha256:… for fetch-only",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--fetch-only",
        action="store_true",
        help="Download and verify public inputs for inspection, without building images or running controls",
    )
    modes.add_argument(
        "--controls-only",
        action="store_true",
        help="Repeat CPU controls in an already prepared experiment",
    )
    modes.add_argument(
        "--inspect-image",
        action="store_true",
        help="Fetch a named task and report the upstream image digest, workdir and artifact declaration",
    )
    modes.add_argument(
        "--stage-wheels",
        action="store_true",
        help="Prepare an offline pip source instead of preinstalling the declared wheels",
    )
    modes.add_argument(
        "--upgrade-verifier-from",
        type=Path,
        metavar="EXISTING_ROOT",
        help="Reuse a trusted separate-verifier preparation and its installed images, update agent and verifier Compose policies and run CPU controls",
    )
    args = parser.parse_args()
    tasks = list(dict.fromkeys(args.tasks))
    simple = r"[a-z0-9][a-z0-9._-]*"
    if not all(
        re.fullmatch(simple, t)
        or re.fullmatch(rf"{simple}/{simple}@sha256:[a-f0-9]{{64}}", t)
        for t in tasks
    ):
        parser.error("Expected a task name or a digest-pinned Harbor package")
    if args.inspect_image and any(
        "/" in task or "package" in TASKS.get(task, {}) for task in tasks
    ):
        parser.error("--inspect-image accepts short names from the pinned dataset")
    prepare_images = not (args.fetch_only or args.inspect_image or args.controls_only)
    if (prepare_images or args.controls_only) and set(tasks).difference(TASKS):
        parser.error(
            "Supported overlays: "
            + ", ".join(sorted(TASKS))
            + ". Use --fetch-only to inspect other tasks."
        )
    if args.stage_wheels and any(not TASKS[task].get("pip") for task in tasks):
        parser.error("--stage-wheels requires declared pip dependencies for each task")
    root = args.root.resolve()
    env = controller_environment(root)
    if args.controls_only:
        controls(root, tasks, env)
        return
    if prepare_images:
        for task in tasks:
            if any(
                (root / directory / task).exists()
                for directory in ("prepared", "build")
            ):
                parser.error(
                    f"Preparation exists for {task}. Use --controls-only for a completed preparation or choose a fresh root."
                )
        # Observatory can follow preparation before Harbor creates its first trial.
        (root / "trials").mkdir(exist_ok=True)
    venv = root / ".venv"
    if Path(sys.prefix).resolve() != venv.resolve():
        if venv.is_symlink():
            parser.error(
                "Choose a root with its own Harbor environment for installation"
            )
        if not venv.exists():
            subprocess.run(["uv", "venv", "--python", "3.13", venv], check=True)
        python = venv / "bin/python"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                python,
                "-r",
                EXAMPLE / "requirements.txt",
            ],
            check=True,
        )
        os.execve(
            python,
            [str(python), "-B", str(Path(__file__).resolve()), *sys.argv[1:]],
            env,
        )
    if args.upgrade_verifier_from:
        for task in tasks:
            upgrade_preparation(root, task, args.upgrade_verifier_from)
        controls(root, tasks, env)
        return
    paths = asyncio.run(fetch(root, tasks))
    if args.inspect_image:
        for task, source in paths.items():
            inspect_image(task, source)
    if prepare_images:
        for task, source in paths.items():
            prepare_task(root, task, source, stage_wheels=args.stage_wheels)
        controls(root, tasks, env)


if __name__ == "__main__":
    main()
