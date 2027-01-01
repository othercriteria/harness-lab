"""Read and verify sealed delegated packages using their original receipts."""

import hashlib
import json
import re
from pathlib import Path

from harness_lab.delegation.artifacts import encoded, load_snapshot
from harness_lab.runtime.paths import LAB_ROOT, relocated_dependency

STORE = LAB_ROOT / "delegation"
TASK = "delegated-task"


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def file_manifest(root):
    result = {}
    for p in sorted(root.rglob("*")):
        relative = p.relative_to(root)
        if ".venv" in relative.parts or "__pycache__" in relative.parts:
            continue
        if p.is_symlink():
            raise ValueError(f"Symlink in outer package: {p}")
        if p.is_file():
            result[relative.as_posix()] = sha(p)
    return result


def package_path(identifier, store=STORE):
    if not isinstance(identifier, str) or not re.fullmatch("[a-f0-9]{64}", identifier):
        raise ValueError("Invalid package ID")
    path = store / "packages" / identifier
    if path.is_symlink():
        raise ValueError("Package aliases are forbidden")
    return path


def verify_package(identifier, store=STORE):
    root = package_path(identifier, store)
    return root, verify_contents(root, identifier)


def verify_contents(root, identifier):
    record = read(root / "package.json")
    if hashlib.sha256(encoded(record)).hexdigest() != identifier:
        raise ValueError("Package identity mismatch")
    actual = file_manifest(root)
    actual.pop("package.json")
    if actual != record["files"]:
        raise ValueError("Package file integrity mismatch")
    runtime_venv = root / "runtime/.venv"
    if runtime_venv.resolve() != Path(record["venv"]).resolve():
        raise ValueError("Changed runtime environment link")
    if not (runtime_venv / "bin/python").is_file():
        raise ValueError(
            f"Registered runtime unavailable at {record['venv']}. Restore the original "
            "operator installation and Nix closure before using this package."
        )
    dependencies = record["runtime_dependencies"]
    # Historical freezes store absolute paths. Identify their environment from
    # the pinned launcher without opening anything in the originating checkout.
    launchers = [
        path
        for path in map(Path, dependencies)
        if path.parts[-3:] == (".venv", "bin", "python")
    ]
    if len(launchers) != 1:
        raise ValueError("Expected one frozen .venv/bin/python launcher")
    frozen_venv = launchers[0].parents[1]
    for name, expected_digest in dependencies.items():
        path = Path(name)
        if path.is_relative_to(frozen_venv):
            path = runtime_venv / path.relative_to(frozen_venv)
        else:
            path = relocated_dependency(path)
        if sha(path) != expected_digest:
            raise ValueError(f"Changed harness dependency: {path}")
    snapshot, _ = load_snapshot(root / "source")
    if snapshot["snapshot_id"] != record["snapshot_id"]:
        raise ValueError("Registered snapshot mismatch")
    # File hashes already cover the bytes. Both task copies must also carry the
    # execute bits admitted for each input in the authoritative source snapshot.
    task = root / "runtime/tasks" / TASK
    for public in (task / "public", task / "private/snapshot/public"):
        for name, expected in snapshot["contract"]["executable_bits"].items():
            if ((public / name).stat().st_mode & 0o111) != expected:
                raise ValueError(f"Changed input execute permissions: {public / name}")
    return record
