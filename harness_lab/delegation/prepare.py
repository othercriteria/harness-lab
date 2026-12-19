"""Prepare a receiving assignment locally from maintainer-selected files."""

import json
import re
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from harness_lab.delegation.artifacts import create_snapshot
from harness_lab.delegation.contract import (
    public_contract_id,
    task_text,
    validate_public_scope,
    validate_specification,
)


def verify_revision(repo, revision, snapshot, public):
    """Compare the exact frozen bytes and Git modes to the named commit."""
    if not isinstance(revision, str) or not re.fullmatch(
        r"(?:[a-f0-9]{40}|[a-f0-9]{64})", revision
    ):
        raise ValueError("revision must be a full Git commit ID")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", repo, *args]
        )

    if (
        git("rev-parse", "--show-prefix").strip()
        or git("rev-parse", "HEAD").decode().strip() != revision
    ):
        raise ValueError(
            "source project must be the checkout root at the requested revision"
        )
    contract = snapshot["contract"]
    # Include ancestors so a new path beneath a tracked file or submodule cannot
    # appear to be creatable just because ls-tree has no entry for that path.
    paths = set(contract["base"])
    parents = {str(p) for name in paths for p in Path(name).parents if p != Path(".")}
    entries = {}
    by_depth = defaultdict(list)
    for name in sorted(paths | parents):
        by_depth[name.count("/")].append(name)
    for level in by_depth.values():
        for entry in git("ls-tree", "-z", revision, "--", *level).split(b"\0"):
            if entry:
                header, path = entry.split(b"\t", 1)
                entries[path.decode("ascii")] = header.split()
    for name in parents & entries.keys():
        if entries[name][1] != b"tree":
            raise ValueError(f"Invalid parent at the pinned revision: {name}")
    inputs = list(contract["inputs"])
    blobs = git(
        "hash-object",
        "--no-filters",
        "--",
        *(str(public.resolve() / name) for name in inputs),
    )
    blob_ids = dict(zip(inputs, blobs.splitlines(), strict=True))
    for name, expected in contract["base"].items():
        if expected is None and name not in entries:
            continue
        if expected is not None:
            mode = b"100755" if contract["executable_bits"][name] & 0o100 else b"100644"
            if entries.get(name) == [mode, b"blob", blob_ids[name]]:
                continue
        raise ValueError(f"Selected path differs from the pinned revision: {name}")


def prepare(manifest, repo, output):
    spec = json.loads(manifest.read_bytes())
    if not isinstance(spec, dict):
        raise ValueError("Expected a JSON assignment object")
    revision = spec.pop("revision")
    admission = spec["admission"]
    if not isinstance(admission, dict) or admission.get("approved") is not True:
        raise ValueError(
            "Record the Maintainer's explicit admission before preparing a spec"
        )

    output.mkdir(mode=0o700)
    try:
        source = output / "source"
        snapshot = create_snapshot(
            repo, spec["input_files"], spec["allowed_write_paths"], source
        )
        verify_revision(repo, revision, snapshot, source / "public")
        public_inputs = {
            (repo / name).resolve() for name in snapshot["contract"]["inputs"]
        }

        if manifest.resolve() in public_inputs:
            raise ValueError("The preparation manifest must stay outside public inputs")

        def private_path(value):
            path = manifest.parent / value
            if (
                path.is_symlink()
                or not path.is_file()
                or path.resolve() in public_inputs
            ):
                raise ValueError(
                    f"Private file must be separate from public inputs: {value}"
                )
            return str(path.resolve())

        for key in ("blind_review", "sealed_solution"):
            if key in admission:
                evidence = admission[key]
                evidence["path"] = private_path(evidence["path"])
        if not isinstance(spec["check_files"], dict):
            raise ValueError("Invalid private check selection")
        for name, value in spec["check_files"].items():
            path = private_path(value)
            if Path(path).stat().st_size > 1024 * 1024:
                raise ValueError("Private check file exceeds registration size limit")
            spec["check_files"][name] = path
        options = {key: spec.get(key) for key in ("public_conditions", "tool_profile")}
        contract = public_contract_id(snapshot["snapshot_id"], spec["brief"], **options)
        admission.setdefault("public_contract_sha256", contract)
        _, condition = validate_specification(spec)
        validate_public_scope(spec, snapshot, condition)
        task = task_text(
            spec["brief"], snapshot, spec.get("apprentice_notes", False), **options
        )
        (output / "task.md").write_text(task)
        (output / "spec.json").write_text(json.dumps(spec, indent=2) + "\n")
        return {
            "revision": revision,
            "snapshot_id": snapshot["snapshot_id"],
            "public_contract_sha256": contract,
        }
    except BaseException:
        shutil.rmtree(output)
        raise
