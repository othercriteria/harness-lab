"""Freeze and run one serial, resumable Worker pass over an admitted package queue."""

import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import tomllib
from datetime import UTC, datetime
from itertools import groupby
from pathlib import Path

import pair
from suite_setup import EXAMPLE, TASKS, read, receipt, sha
from worker_profile import registered_profile, worker_sampling_policy

from harness_lab import strict_json
from harness_lab.observatory import benchmark
from harness_lab.operator.harbor_benchmark import declare
from harness_lab.runtime.ollama import gpu_experiment_lock

# The pinned selections in overlays.toml come from the pinned Harbor manifests.
DATASETS = {
    "aime": (
        "aime/aime",
        60,
        "534167df6e50234cdc0aa9c40a7dc6a60f27aeffc18ac981577f5e3272da3589",
    ),
    "quixbugs": (
        "quixbugs/quixbugs",
        80,
        "ca0bfa8d0092da50f9421e94e2c77c34be92bd2b2e50e562c6547d92edb896d1",
    ),
    "adyen": (
        "adyen/dabstep",
        450,
        "0edf62c0bdf7003b1d1f934f1547df1c051877e076d5b6f6a2d99caf8b6432b3",
    ),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controller(root, tasks):
    # One controller process for the entire selection, not one import per task.
    code = """
import importlib.metadata as metadata, json, sys
from harbor.publisher.packager import Packager
from pathlib import Path
for pin in Path(sys.argv[1]).read_text().splitlines():
    name, version = pin.split('==')
    if metadata.version(name) != version:
        raise ValueError('Controller dependency differs: ' + name)
print(json.dumps(["sha256:" + Packager.compute_content_hash(Path(path))[0] for path in sys.argv[2:]]))
"""
    return json.loads(
        subprocess.check_output(
            [
                root / ".venv/bin/python",
                "-IB",
                "-c",
                code,
                EXAMPLE / "requirements.txt",
                *(root / "prepared" / task for task in tasks),
            ]
        )
    )


def images(root, tasks):
    names = {}
    for task, evidence in tasks.items():
        config = tomllib.loads((root / "prepared" / task / "task.toml").read_text())
        for side, section in (("agent", config), ("verifier", config["verifier"])):
            image = section["environment"]["docker_image"]
            require(
                image.startswith(f"harness078/{task}-{side}:"), "Unexpected image tag"
            )
            names[image] = evidence["images"][side]
    actual = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", *names], text=True
    )
    require(
        actual.splitlines() == list(names.values()),
        "Installed images differ from control bindings",
    )


def inputs(root, profile, seed, group_size):
    area = root / "preparation"
    plan = read(area / "plan.json")
    require(plan == read(area / "staged.json"), "Staged packages differ")
    for filename, digest in plan["inputs"].items():
        require(
            Path(filename).name == filename and sha(EXAMPLE / filename) == digest,
            "Preparation inputs changed",
        )
    packages = dict(plan["packages"])
    require(
        packages and len(plan["packages"]) == len(packages),
        "Empty or duplicate task selection",
    )
    for task, pin in packages.items():
        require(TASKS[task]["package"] == pin, f"Pin changed for {task}")
    (org,) = {pin.split("/")[0] for pin in packages.values()}
    name, total, version = DATASETS[org]
    require(
        worker_sampling_policy(profile) == "registry-v1",
        "Expected a registry-sampled Worker profile",
    )
    settings = registered_profile(profile)
    require(
        type(seed) is int and 0 <= seed < 2**32 - 1, "Expected a fixed unsigned seed"
    )
    tasks = {}
    cells = []
    for index, (task, digest) in enumerate(
        zip(packages, controller(root, packages), strict=True)
    ):
        pair.validate_runner(profile, "worker", task=task)
        ready = read(area / task / "ready.json")
        current = receipt(root, task, ready["label"])
        require(
            current == ready["evidence"]
            and all(
                read(root / "trials" / name / "lock.json")["task"]["digest"] == digest
                for name in current["controls"]
            ),
            f"Changed preparation for {task}",
        )
        tasks[task] = current | {"digest": digest}
        cells.append(
            dict(
                task=task,
                runner="worker",
                label=f"batch-{index // group_size + 1:03d}",
                profile=profile,
                seed=seed,
                requested=settings["sampling"] | {"seed": seed},
            )
        )
    images(root, tasks)
    files = {
        str(p.relative_to(pair.LAB)): sha(p)
        for directory in (EXAMPLE, pair.LAB / "harness_lab")
        for p in directory.rglob("*")
        if p.suffix
        in {
            ".py",
            ".toml",
            ".txt",
            ".json",
            ".yaml",
            ".yml",
            ".sh",
            ".j2",
            ".jinja",
            ".mjs",
            ".js",
        }
    }
    return dict(
        dataset=dict(name=name, version="sha256:" + version, task_count=total),
        tasks=tasks,
        profiles={profile: settings},
        cells=cells,
        adapter=files,
    )


def freeze(root, scope, profile, seed, group_size):
    require(
        not (root / "benchmark.json").exists() and not (root / "freeze.json").exists(),
        "Panel already frozen",
    )
    require(
        not (root / "sessions").exists()
        and not (root / "warm").exists()
        and all(p.name.startswith("hx-") for p in (root / "trials").iterdir()),
        "Use a panel without scored trials",
    )
    settings = dict(profile=profile, seed=seed, group_size=group_size)
    snapshot = inputs(root, **settings)
    snapshot.update(
        schema="worker-pass-v1", frozen=datetime.now(UTC).isoformat(), settings=settings
    )
    raw = (json.dumps(snapshot, indent=2, allow_nan=False) + "\n").encode()
    digest = hashlib.sha256(raw).hexdigest()
    benchmark.queue(
        raw, dict(schema="harbor-benchmark-v1", scope=scope, freeze_sha256=digest)
    )
    with (root / "freeze.json").open("xb") as stream:
        stream.write(raw)
    declare(root, scope)
    print(f"Frozen {len(snapshot['cells'])} attempts · {digest}")


def verify(root):
    raw = benchmark.bounded(root / "freeze.json", 16 << 20)
    benchmark.queue(
        raw, strict_json.loads(benchmark.bounded(root / "benchmark.json", 2048))
    )
    snapshot = strict_json.loads(raw)
    require(snapshot["schema"] == "worker-pass-v1", "Expected a suite dispatch freeze")
    require(
        type(snapshot["settings"]["group_size"]) is int
        and snapshot["settings"]["group_size"] > 0,
        "Invalid group size",
    )
    for key, value in inputs(root, **snapshot["settings"]).items():
        require(snapshot[key] == value, f"Frozen {key} changed")
    return snapshot


def trial_name(cell):
    return "h79-" + cell["task"] + "-" + cell["label"]


def check_result(root, snapshot, cell, session):
    name = trial_name(cell)
    directory = root / "trials" / name
    task = cell["task"]
    info = snapshot["tasks"][task]
    result = read(directory / "result.json")
    expected = (name, info["task_checksum"], task, cell["profile"], cell["seed"])
    require(
        benchmark.identity(result) == expected
        and read(directory / "lock.json")["task"]["digest"] == info["digest"],
        f"Unexpected trial identity: {name}",
    )
    reward = (result.get("verifier_result") or {}).get("rewards", {}).get("reward")
    failure = (result.get("exception_info") or {}).get("exception_type")
    require(
        result["reward_valid"] is True
        and type(reward) in (float, int)
        and reward in (0, 1)
        and failure in (None, "AgentTimeoutError"),
        f"Inspect trial result: {name}",
    )
    require(
        (session / f"{name}.log").is_file()
        and read(session / f"{name}.client-time.json")["returncode"] == 0,
        f"Client error: {name}",
    )
    require(
        read(directory / "image-binding.json")["images"] == info["images"],
        f"Changed images: {name}",
    )
    for side, image in info["images"].items():
        resources = read(directory / f"{side}-resources.json")
        require(
            resources["failures"] == {}
            and resources["remaining_containers"] == []
            and [s["image"] for s in resources["services"] if s["service"] == "main"]
            == [image],
            f"Inspect {side} cleanup: {name}",
        )
    sample = read(directory / "sampling.json")
    require(
        sample["profile"] == cell["profile"]
        and sample["backend"]["source"] == f"sessions/{session.name}/server.log"
        and sample["scored"]
        and all(
            s["requested"] == cell["requested"]
            for s in [sample["warmup"], *sample["scored"]]
        ),
        f"Sampling mismatch: {name}",
    )
    return reward


def remaining(root, snapshot):
    """Resume only after a closed server and a contiguous verified prefix."""
    cells = snapshot["cells"]
    planned = {trial_name(c): c for c in cells}
    clients = {}
    sessions = root / "sessions"
    if sessions.exists():
        for session in sessions.iterdir():
            launch = read(session / "launch.json")
            label = launch.get("trial_label", session.name)
            closed = read(session / "server-closed.json")
            require(
                type(closed["returncode"]) is int, f"Unclosed session: {session.name}"
            )
            scheduled = {
                f"h79-{t}-{label}" for t, r in launch["schedule"] if r == "worker"
            }
            require(
                scheduled
                and launch["profile"] == snapshot["settings"]["profile"]
                and scheduled <= planned.keys()
                and len(scheduled) == len(launch["schedule"]),
                f"Unrecognized schedule: {session.name}",
            )
            for path in session.iterdir():
                if path.name == "server.log" or not path.name.endswith(
                    (".log", ".client-time.json")
                ):
                    continue
                name = path.name.removesuffix(".log").removesuffix(".client-time.json")
                require(
                    name in scheduled and clients.setdefault(name, session) == session,
                    f"Unexpected or duplicate client: {name}",
                )
    observed = {
        p.name for p in (root / "trials").iterdir() if not p.name.startswith("hx-")
    }
    warmed = {p.name for p in (root / "warm").glob("*")}
    require(
        observed == clients.keys() == warmed == set(list(planned)[: len(observed)]),
        "Ambiguous, extra or non-prefix attempts. Inspect trials, warm-ups and client logs.",
    )
    for name, session in clients.items():
        check_result(root, snapshot, planned[name], session)
    return cells[len(clients) :]


def dispatch(root, snapshot, pending, limit):
    for label, group in groupby(pending[:limit], key=lambda c: c["label"]):
        first, *others = group
        batch = {c["task"]: c for c in [first, *others]}
        session = label
        suffix = 1
        while (root / "sessions" / session).exists():
            suffix += 1
            session = f"{label}-part-{suffix}"

        def checked(task, name, output):
            reward = check_result(root, snapshot, batch[task], output)
            print(f"{name} · upstream reward {reward:g}", flush=True)

        print(f"Launching {session} · {', '.join(batch)}", flush=True)
        pair.run(
            root,
            session,
            first["task"],
            "worker",
            worker_profile=first["profile"],
            seed=first["seed"],
            also_worker_task=[c["task"] for c in others],
            trial_label=label,
            check_trial=checked,
        )
        require(
            type(read(root / "sessions" / session / "server-closed.json")["returncode"])
            is int,
            "Missing closure",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    modes = parser.add_subparsers(dest="mode", required=True)
    new = modes.add_parser("freeze")
    new.add_argument("--scope", required=True)
    new.add_argument("--profile", required=True)
    new.add_argument("--seed", type=int, required=True)
    new.add_argument("--group-size", type=int, default=5)
    modes.add_parser("check")
    run = modes.add_parser("run")
    run.add_argument("--max-tasks", type=int)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        with (root / "preparation/owner.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.mode == "freeze":
                require(args.group_size > 0, "Group size must be positive")
                return freeze(
                    root, args.scope, args.profile, args.seed, args.group_size
                )
            snapshot = verify(root)
            pending = remaining(root, snapshot)
            print(
                f"{len(pending)} of {len(snapshot['cells'])} tasks remaining",
                flush=True,
            )
            if args.mode == "run" and pending:
                require(
                    args.max_tasks is None or args.max_tasks > 0,
                    "Expected a positive task limit",
                )
                require(
                    "BIG_MODELS_GPU_LOCK_FD" in os.environ,
                    "Use the restoring GPU transaction",
                )
                with gpu_experiment_lock():
                    dispatch(root, snapshot, pending, args.max_tasks)
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        subprocess.CalledProcessError,
    ) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
