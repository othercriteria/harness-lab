"""Coverage of an explicitly selected Harbor Worker queue. No inference from directory names."""

import hashlib
import re
from collections import Counter

from harness_lab import strict_json

IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,180}")
DIGEST = re.compile(r"[0-9a-f]{64}")


def bounded(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Oversized declaration")
    return raw


def identifier(value):
    if not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid identifier")
    return value


def queue(raw, declaration):
    """Project only public identity fields from a potentially sensitive private freeze."""
    if (
        declaration["schema"] != "harbor-benchmark-v1"
        or hashlib.sha256(raw).hexdigest() != declaration["freeze_sha256"]
    ):
        raise ValueError("Unexpected declaration or changed freeze")
    scope = declaration["scope"]
    if (
        not isinstance(scope, str)
        or not 1 <= len(scope.strip()) <= 120
        or not scope.isprintable()
    ):
        raise ValueError("Expected a short scope label")
    freeze = strict_json.loads(raw)
    dataset = freeze["dataset"]
    if not isinstance(dataset["name"], str):
        raise ValueError("Invalid dataset name")
    org, name = dataset["name"].split("/")
    identifier(org)
    identifier(name)
    total = dataset["task_count"]
    if (
        type(total) is not int
        or not 1 <= total <= 10**7
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", dataset["version"])
    ):
        raise ValueError("Invalid dataset")
    cells = freeze["cells"]
    if not isinstance(cells, list) or not 1 <= len(cells) <= 5000:
        raise ValueError("Expected a bounded Worker queue")
    tasks = freeze["tasks"]
    selected = set()
    pins = set()
    planned = {}
    for cell in cells:
        task = identifier(cell["task"])
        label = identifier(cell["label"])
        trial = identifier(f"h79-{task}-{label}")
        checksum = tasks[task]["task_checksum"]
        pin = tasks[task]["pin"]
        if not DIGEST.fullmatch(checksum) or not re.fullmatch(
            r"[\w.-]+/[\w.-]+@sha256:[a-f0-9]{64}", pin
        ):
            raise ValueError("Missing package or prepared task digest")
        if (
            trial in planned
            or cell["runner"] != "worker"
            or type(cell["seed"]) is not int
        ):
            raise ValueError("Duplicate trial or unsupported Worker configuration")
        selected.add(task)
        pins.add(pin)
        planned[trial] = (task, identifier(cell["profile"]), cell["seed"], checksum)
    if len(selected) != len(pins) or len(selected) > total or selected != set(tasks):
        raise ValueError("Inconsistent task selection")
    return {
        "scope": scope,
        "dataset": dataset["name"],
        "version": dataset["version"],
        "freeze_sha256": declaration["freeze_sha256"],
        "dataset_size": total,
        "selected": len(selected),
        "expected": len(planned),
    }, planned


def load(root):
    path = root / "benchmark.json"
    if not path.is_symlink() and not path.exists():
        return None
    try:
        return queue(
            bounded(root / "freeze.json", 16 << 20),
            strict_json.loads(bounded(path, 2048)),
        )
    except (KeyError, TypeError, ValueError, OSError, RecursionError):
        return {
            "error": "Benchmark declaration unreadable, inconsistent or changed"
        }, {}


def client_time(trial, profile, task):
    from harness_lab.observatory.harbor_session import (
        Unresolved,
        owned_session,
        receipt,
    )

    try:
        sampling, session, launch = owned_session(trial)
        if sampling["profile"] == profile and [task, "worker"] in launch["schedule"]:
            return receipt(session / f"{trial.name}.client-time.json")[
                "dispatch_through_client_exit_seconds"
            ]
    except (
        Unresolved,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        RecursionError,
    ):
        pass
    return None


def project(plan, trials, bindings, observed, root):
    header, planned = plan
    if "error" in header:
        return header
    rows = {t["name"]: t for t in trials}
    counts = Counter()
    rewards = Counter()
    stops = Counter()
    clocks = {
        key: []
        for key in ("agent", "verifier", "trial", "warmup", "environment", "client")
    }
    entries = []
    for name, (task, profile, seed, checksum) in planned.items():
        row = rows.get(name)
        entry = {"task": task, "name": name, "profile": profile, "seed": seed}
        if row is None:
            status = "unreadable" if name in observed else "absent"
        else:
            actual_profile, actual_seed, result, present = bindings[name]
            status = row["reward_status"]
            if (
                row["task"] != task
                or row["runner"] != "Worker"
                or actual_profile != profile
                or type(actual_seed) is not int
                or actual_seed != seed
                or result is not None
                and result != (name, checksum, task, profile, seed)
            ):
                status = "mismatch"
            elif result is None and present:
                status = "unreadable"
            elif status == "valid":
                value = row["reward"]
                if type(value) in (float, int) and value in (0, 1):
                    rewards[value] += 1
                    entry["reward"] = value
                else:
                    status = "unsupported"
            if row["stop_kind"]:
                stops[row["stop_kind"]] += 1
                entry["stop"] = row["stop_kind"]
            if root is not None:
                for key, seconds in (
                    ("agent", row["seconds"]),
                    ("verifier", row["verifier_seconds"]),
                    ("trial", row["monotonic_trial_seconds"]),
                    ("environment", row["environment_seconds"]),
                    ("client", client_time(root / name, profile, task)),
                    ("warmup", (row["prefix_warmup"] or {}).get("seconds")),
                ):
                    if type(seconds) in (float, int) and 0 <= seconds < 1e9:
                        clocks[key].append(seconds)
        entry["status"] = status
        entries.append(entry)
        counts[status] += 1
    extras = sorted((observed | rows.keys()) - planned.keys())
    return {
        **header,
        "counts": dict(counts),
        "ones": rewards[1],
        "zeros": rewards[0],
        "stops": dict(stops),
        "extra": extras,
        "entries": entries,
        "timing": {
            k: {"seconds": sum(v), "recorded": len(v)} for k, v in clocks.items()
        },
    }


def caption(report):
    if "error" in report:
        return report["error"]
    valid = report["ones"] + report["zeros"]
    label = f"{report['scope']} · {valid}/{report['expected']} valid · {report['ones']} × 1 · {report['zeros']} × 0"
    if report["extra"]:
        label += f" · {len(report['extra'])} extra"
    if report["stops"]:
        label += f" · {sum(report['stops'].values())} stopped"
    return label


def identity(result):
    if not result:
        return None
    agent = (result.get("config") or {}).get("agent") or {}
    kwargs = agent.get("kwargs") or {}
    if (
        agent.get("import_path") != "harbor_worker:Worker"
        or kwargs.get("control") is not False
    ):
        return ()
    return (
        result.get("trial_name"),
        result.get("task_checksum"),
        kwargs.get("task_key"),
        kwargs.get("worker_profile"),
        kwargs.get("seed"),
    )
