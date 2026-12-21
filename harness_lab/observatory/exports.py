"""Interpret Harbor's collection receipts without changing recorded status or reward."""

import re

# The first climate campaign predates export-contract.json. Never infer this
# contract for another preparation from its task name or a passing reward.
CLIMATE = {
    "task": "terminal-bench/modernize-scientific-stack",
    "checksum": "116d0916e2280fca7cdfe52e7aa2f7cb49be6147b4bc20ad9c9afcf42fa7444c",
    "paths": [
        "/app/analyze_climate_modern.py",
        "/app/requirements.txt",
        "/app/pyproject.toml",
    ],
    "one_of": ["/app/requirements.txt", "/app/pyproject.toml"],
}


def absent(path, log):
    """Only accept the final engine error for this source and container."""
    src = re.escape(path)
    failure = re.compile(
        rf"RuntimeError: Engine cp failed \('([0-9a-f]{{12,64}}):{src}' -> '[^']+'\): "
        rf"Error response from daemon: Could not find the file {src} in container \1"
    )
    errors = [
        line
        for line in log.splitlines()
        if line.startswith("RuntimeError: Engine cp failed (") and f":{path}'" in line
    ]
    return len(errors) == 1 and failure.fullmatch(errors[0]) is not None


def export_review(result, manifest, contract, log):
    """Keep unresolved transfers visible even when another alternative arrived."""
    if not isinstance(manifest, list):
        return {}
    failed = [
        row["source"]
        for row in manifest
        if isinstance(row, dict)
        and row.get("status") == "failed"
        and isinstance(row.get("source"), str)
    ]
    review = {"failed_exports": failed}
    if contract is None:
        contract = CLIMATE
    config = result.get("config")
    paths = config.get("artifacts") if isinstance(config, dict) else None
    if not (
        isinstance(contract, dict)
        and isinstance(paths, list)
        and all(isinstance(p, str) and p.startswith("/") for p in paths)
        and len(set(paths)) == len(paths)
        and paths == contract.get("paths")
        and isinstance(result.get("task_name"), str)
        and result["task_name"] == contract.get("task")
        and isinstance(result.get("task_checksum"), str)
        and re.fullmatch("[0-9a-f]{64}", result["task_checksum"])
        and result["task_checksum"] == contract.get("checksum")
    ):
        return review
    group = contract.get("one_of")
    if not (
        isinstance(group, list)
        and len(group) > 1
        and all(p in paths for p in group)
        and len(group) == len(set(group))
    ):
        return review

    received, missing, unresolved = [], [], []
    for path in paths:
        matches = [
            r for r in manifest if isinstance(r, dict) and r.get("source") == path
        ]
        if len(matches) != 1 or matches[0].get("service") is not None:
            unresolved.append(path)
        elif matches[0].get("status") == "ok":
            received.append(path)
        elif matches[0].get("status") == "failed" and absent(path, log):
            missing.append(path)
        else:
            unresolved.append(path)
    supplied = [p for p in group if p in received]
    optional = [p for p in missing if p in group and supplied]
    review.update(
        failed_exports=[p for p in failed if p not in missing],
        export_choice={
            "paths": group,
            "received": supplied,
            "absent_alternatives": optional,
            "missing_required": [p for p in missing if p not in group],
            "unresolved": unresolved,
            "state": "satisfied"
            if supplied
            else "missing"
            if all(p in missing for p in group)
            else "unknown",
        },
    )
    return review
