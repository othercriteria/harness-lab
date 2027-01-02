"""Prepare a pinned Harbor package selection with resumable CPU controls."""

import argparse
import fcntl
import hashlib
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from uuid import uuid4

if __package__:
    from . import dabstep
    from .prepare import TASKS, check_preparation_reuse
    from .setup_tasks import controller_environment
else:
    import dabstep
    from prepare import TASKS, check_preparation_reuse
    from setup_tasks import controller_environment

EXAMPLE = Path(__file__).resolve().parent
SETUP = EXAMPLE / "setup_tasks.py"
ROLES = ("oracle", "nop", "worker-control")


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tree(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Missing or unsafe preparation at {root}")
    return {
        str(p.relative_to(root)): sha(p)
        for p in sorted(root.rglob("*"))
        if p.is_symlink() or not p.is_dir()
    }


def read(path):
    return json.loads(path.read_bytes())


def publish(path, value):
    temp = path.with_name(f".{path.name}-{uuid4().hex}")
    with temp.open("x") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
    temp.rename(path)


def receipt(root, task, label):
    """Check the three controls as a unit and bind their exact preparation."""
    if not re.fullmatch("[0-9a-f]{10}", label):
        raise ValueError("Invalid control label")
    check_preparation_reuse(root, task)
    prepared = root / "prepared" / task
    build = root / "build" / task
    images = read(build / "images.json")
    if (
        set(images) != {"agent", "verifier"}
        or len(set(images.values())) != 2
        or not all(re.fullmatch("sha256:[0-9a-f]{64}", v) for v in images.values())
    ):
        raise ValueError(f"Expected separate images for {task}")
    pin = TASKS[task]["package"]
    checksums = set()
    controls = {}
    for role in ROLES:
        trial = root / "trials" / f"hx-{task}-{role}-{label}"
        result = read(trial / "result.json")
        agent = result["config"]["agent"]
        if (
            result["trial_name"] != trial.name
            or result["task_name"] != pin.split("@")[0]
            or result["config"]["task"]["path"] != str(prepared)
            or result["exception_info"] is not None
            or result["reward_valid"] is not True
            or type(result["verifier_result"]["rewards"]["reward"]) not in (int, float)
            or result["verifier_result"]["rewards"] != {"reward": int(role == "oracle")}
            or read(trial / "image-binding.json")["images"] != images
        ):
            raise ValueError(f"Bad control result for {trial.name}")
        if role == "worker-control":
            if (
                agent["import_path"] != "harbor_worker:Worker"
                or agent["kwargs"]["control"] is not True
                or read(trial / "control-transfer.json")
                != {"output": "after\n", "returncode": 0}
            ):
                raise ValueError(f"Missing Worker transfer for {trial.name}")
        elif agent["name"] != role:
            raise ValueError(f"Wrong control for {trial.name}")
        for side, image in images.items():
            resources = read(trial / f"{side}-resources.json")
            main = [s["image"] for s in resources["services"] if s["service"] == "main"]
            if (
                resources["failures"] != {}
                or resources["remaining_containers"] != []
                or main != [image]
            ):
                raise ValueError(f"Bad {side} resources for {trial.name}")
        controls[trial.name] = sha(trial / "result.json")
        checksums.add(result["task_checksum"])
    if len(checksums) != 1 or not re.fullmatch(
        "[a-f0-9]{64}", checksum := checksums.pop()
    ):
        raise ValueError(f"Control task checksums disagree for {task}")
    return dict(
        pin=pin,
        task_checksum=checksum,
        controls=controls,
        images=images,
        prepared=tree(prepared),
        build=tree(build),
    )


def labels(root, task):
    pattern = re.compile(rf"hx-{re.escape(task)}-oracle-([0-9a-f]{{10}})")
    return {
        m[1] for p in (root / "trials").iterdir() if (m := pattern.fullmatch(p.name))
    }


def prepare_one(root, task, lock, retry):
    directory = root / "preparation" / task
    if directory.is_symlink():
        raise ValueError(f"Unexpected link for {task}")
    ready = directory / "ready.json"
    if ready.exists():
        stored = read(ready)
        if receipt(root, task, stored["label"]) != stored["evidence"]:
            raise ValueError(f"Completed preparation changed for {task}")
        return "reused"
    if directory.exists():
        if not retry:
            raise ValueError(f"Review incomplete preparation for {task} before retry")
        # Only a task owned by this plan can be archived, never prior scored evidence.
        archive = directory / f"incomplete-{uuid4().hex}"
        archive.mkdir()
        for name in ("prepared", "build"):
            path = root / name / task
            if path.exists():
                path.rename(archive / name)
    else:
        if any((root / d / task).exists() for d in ("prepared", "build")):
            raise ValueError(f"Unowned preparation for {task}")
        directory.mkdir()
    before = labels(root, task)
    log = directory / f"setup-{uuid4().hex}.log"
    started = time.monotonic()
    print(f"Preparing {task} → {log}", flush=True)
    with log.open("xb") as stream:
        subprocess.run(
            [root / ".venv/bin/python", "-B", SETUP, root, task],
            check=True,
            env=controller_environment(root),
            stdout=stream,
            stderr=subprocess.STDOUT,
            pass_fds=(lock,),
        )
    (label,) = labels(root, task) - before
    evidence = receipt(root, task, label)
    publish(
        ready,
        dict(
            label=label, evidence=evidence, elapsed_seconds=time.monotonic() - started
        ),
    )
    return "prepared"


def run(root, tasks, jobs, retry):
    for name in ("preparation", "trials", "build", "prepared", ".venv"):
        if (root / name).is_symlink():
            raise ValueError(f"Use a private suite root without a linked {name}")
    area = root / "preparation"
    area.mkdir(parents=True, exist_ok=True)
    with (area / "owner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        trials = root / "trials"
        trials.mkdir(exist_ok=True)
        if any(not p.name.startswith("hx-") for p in trials.iterdir()) or any(
            (root / name).exists()
            for name in ("freeze.json", "sessions", "benchmark.json")
        ):
            raise ValueError(
                "Use a fresh root. This panel is frozen or has non-control trials."
            )
        selection = dict(
            packages=[[t, TASKS[t]["package"]] for t in tasks],
            inputs={
                p.name: sha(p)
                for p in [
                    Path(__file__),
                    SETUP,
                    EXAMPLE / "control_probe.py",
                    EXAMPLE / "container_resources.py",
                    EXAMPLE / "overlays.toml",
                    EXAMPLE / "requirements.txt",
                    EXAMPLE / "prepare.py",
                    EXAMPLE / "trial.py",
                    EXAMPLE / "harbor_worker.py",
                    EXAMPLE / "offline_sidecar.py",
                    EXAMPLE / "quixbugs.py",
                    EXAMPLE / "answer_file.py",
                    EXAMPLE / "dabstep.py",
                    EXAMPLE / "dabstep-linux-amd64.txt",
                ]
            },
        )
        plan = area / "plan.json"
        if plan.exists():
            if read(plan) != selection:
                raise ValueError(
                    "Changed queue or preparation inputs. Use a fresh root."
                )
        else:
            if any((root / d).exists() for d in ("prepared", "build")) or any(
                trials.iterdir()
            ):
                raise ValueError("Use a fresh root for a resumable preparation")
            publish(plan, selection)
        # Install once, then run all independent lanes with the same pinned interpreter.
        staged = area / "staged.json"
        if not staged.exists():
            subprocess.run(
                [sys.executable, "-B", SETUP, root, *tasks, "--fetch-only"],
                check=True,
                pass_fds=(lock.fileno(),),
            )
            publish(staged, selection)
        elif read(staged) != selection:
            raise ValueError("Staging receipt differs from plan")
        if any(TASKS[task]["package"].startswith("adyen/") for task in tasks):
            dabstep.cache_context(root / "dabstep-data" / dabstep.REVISION)
        failures = []
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {}
            try:
                for task in tasks:
                    futures[
                        pool.submit(prepare_one, root, task, lock.fileno(), retry)
                    ] = task
                for future in as_completed(futures):
                    task = futures[future]
                    try:
                        print(task, future.result(), flush=True)
                    except Exception as exc:
                        print(task, exc, file=sys.stderr, flush=True)
                        failures.append(task)
            finally:
                for future in futures:
                    future.cancel()
        if failures:
            raise ValueError(f"Unfinished tasks: {', '.join(failures)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tasks", nargs="*", help="Explicit ordered package selection")
    parser.add_argument(
        "--quixbugs-python",
        action="store_true",
        help="All 40 Python pins in registry order",
    )
    parser.add_argument("--jobs", type=int, default=1, choices=range(1, 5))
    parser.add_argument(
        "--retry-incomplete",
        action="store_true",
        help="After checking cleanup, archive partial preparations and retry",
    )
    args = parser.parse_args()
    if args.quixbugs_python == bool(args.tasks):
        parser.error("Choose --quixbugs-python or a list of package overlays")
    tasks = (
        [t for t in TASKS if t.startswith("quix-")]
        if args.quixbugs_python
        else args.tasks
    )
    if len(set(tasks)) != len(tasks) or not all(
        "package" in TASKS.get(t, {}) for t in tasks
    ):
        parser.error("Use unique, supported package overlays")
    try:
        run(args.root.resolve(), tasks, args.jobs, args.retry_incomplete)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
