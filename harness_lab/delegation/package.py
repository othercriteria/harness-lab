"""Outer-only registration of reviewed public work and a pinned local recipe.

This is not a solver tool. A package includes private evaluator and harness bytes;
only runtime/tasks/delegated-task/public may be mounted into the solver.
"""

import errno
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path

from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    encoded,
    load_snapshot,
)
from harness_lab.delegation.contract import (
    public_contract_id as public_contract_id,
)
from harness_lab.delegation.contract import (
    render_task,
    validate_public_scope,
    validate_specification,
)
from harness_lab.delegation.contract import (
    task_text as task_text,
)
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT, LAB_ROOT, relocated_dependency
from harness_lab.runtime.protocol import load_protocol, require_task_protocol
from harness_lab.runtime.sources import copy_package, regular_source

PROJECT = Path(__file__).resolve().parents[2]
STORE = LAB_ROOT / "delegation"
TASK = "delegated-task"


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_pinned(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Recipe input changed: {path}")
    return json.loads(data)


def file_manifest(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if ".venv" in p.relative_to(root).parts or "__pycache__" in p.parts:
            continue
        if p.is_symlink():
            raise ValueError(f"Symlink in outer package: {p}")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = sha(p)
    return result


def package_path(identifier, store=STORE):
    if not isinstance(identifier, str) or not re.fullmatch("[a-f0-9]{64}", identifier):
        raise ValueError("Invalid package ID")
    path = store / "packages" / identifier
    if path.is_symlink():
        raise ValueError("Package aliases are forbidden")
    return path


def profile_dependencies(freeze, profile):
    # The shared freeze also captured GPT-OSS's external chat template. New
    # packages include that pin only when the selected backend consumes it.
    pins = freeze["runtime_dependencies"].copy()
    template = str(DEFAULT_LAB_ROOT / "research/gpt-oss20b-admission-001/tool-template.jinja")
    if all(template not in arg for arg in profile.get("server_args", [])):
        pins.pop(template, None)
    return pins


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
    dependencies = record["runtime_dependencies"]
    # Historical freezes store absolute paths. Identify their environment from
    # the pinned launcher without opening anything in the originating checkout.
    launchers = [
        path for path in map(Path, dependencies)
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


def copy_runtime_sources(project, runtime):
    """Freeze operator-selected modules and the launchers used by a delegated job."""
    copy_package(project, runtime, include_task_graders=False)
    scripts = project / "scripts"
    if scripts.is_symlink() or not scripts.is_dir():
        raise ValueError(f"Expected a regular scripts directory: {scripts}")
    selection = project / "harness_lab/delegated-entrypoints.txt"
    # The operating checkout must supply its list even if it is accidentally deleted.
    if project.resolve() == PROJECT or selection.exists() or selection.is_symlink():
        names = regular_source(selection).read_text(encoding="utf-8").splitlines()
        if not names or len(set(names)) != len(names) or any(
            not (name.endswith(".py") and name[:-3].isidentifier()) for name in names
        ):
            raise ValueError(f"Expected unique top-level Python filenames in {selection}")
    else:
        # Explicit historical Lab trees predate the selection file. Keep their
        # original registration semantics. Existing packages verify by receipt.
        names = sorted(path.name for path in scripts.glob("*.py"))
    destination = runtime / "scripts"
    destination.mkdir()
    for name in names:
        shutil.copyfile(regular_source(scripts / name), destination / name)


def register(specification, *, project=PROJECT, store=STORE, source_project=None):
    """Prepare only; no GPU/service/network/model activity or candidate execution."""
    s = specification
    selector, plan, condition = validate_specification(s)
    seconds, reserve = s["task_seconds"], s["verification_seconds"]
    admission = s["admission"]
    mode = admission.get("mode", "blind_reviewed")
    notes_enabled = s.get("apprentice_notes", False)
    index, key = (
        ("delegate-recipes-v1.json", "id") if selector == "recipe_id"
        else ("frontier-practical-recipes-v1.json", "task")
    )
    recipes = read(project / "configs" / index)["recipes"]
    choices = [r for r in recipes if r[key] == s[selector]]
    if len(choices) != 1:
        raise ValueError("Select one registered recipe")
    recipe = choices[0]
    profiles = read_pinned(project / recipe["server_config_path"], recipe["server_config_sha256"])
    limits = read_pinned(project / recipe["protocol_path"], recipe["protocol_sha256"])
    freeze = read_pinned(project / recipe["runtime_freeze"], recipe["runtime_freeze_sha256"])
    packages = store / "packages"
    packages.mkdir(parents=True, exist_ok=True)
    pending = packages / (".preparing-" + uuid.uuid4().hex)
    pending.mkdir()
    try:
        # Trusted outer callers may replay an explicitly selected earlier source
        # tree while freezing the current harness. The solver still sees only the
        # selected public files; application checks those bases against its target.
        snapshot = create_snapshot(
            project if source_project is None else Path(source_project),
            s["input_files"],
            s["allowed_write_paths"],
            pending / "source",
        )
        contract = snapshot["contract"]
        validate_public_scope(s, snapshot, condition)
        runtime = pending / "runtime"
        runtime.mkdir()
        copy_runtime_sources(project, runtime)
        (runtime / "configs/protocols").mkdir(parents=True)
        for name in ("agent.json", "python-test-libraries.json"):
            shutil.copyfile(project / "configs" / name, runtime / "configs" / name)
        for name in ("uv.lock", "flake.lock", "pyproject.toml"):
            shutil.copyfile(project / name, runtime / name)
        (runtime / "configs/servers.json").write_bytes(
            encoded({recipe["profile"]: profiles[recipe["profile"]]})
        )
        limits.pop("behavioral_gate", None)
        limits.pop("python_test_library", None)
        limits.update(
            protocol="delegated-v1",
            status="Real delegated work; outer review required",
            task_wall_seconds=seconds,
            agent_wall_seconds=seconds - reserve,
            verification_reserve_seconds=reserve,
            request_timeout_seconds=seconds - reserve,
            success="Outer reviewed useful patch; no benchmark canonical score",
            budget_note="New-task setup is charged in job total; no prefix warmup",
        )
        if s.get("checkpoint_progress", False):
            limits["checkpoint_progress"] = True
        (runtime / "configs/protocols/delegated-v1.json").write_bytes(encoded(limits))
        task = runtime / "tasks" / TASK
        shutil.copytree(pending / "source/public", task / "public")
        (task / "public/task.md").write_text(
            render_task(s["brief"], snapshot, notes_enabled, condition)
        )
        (task / "private").mkdir()
        # The export policy is outer-only. Check it before running any evaluator.
        shutil.copytree(pending / "source", task / "private/snapshot")
        (task / "private/checks.json").write_bytes(encoded(plan))
        if condition is not None:
            condition.install(task)
        for name, source in s["check_files"].items():
            p = Path(source)
            if p.is_symlink() or p.stat().st_size > 1024 * 1024:
                raise ValueError("Invalid outer check file")
            shutil.copyfile(p, task / "private" / name)
        metadata = {
            "name": TASK,
            "kind": "delegated-repository",
            "origin": "delegated",
            "split": "development",
            "admission_status": "admitted",
            "admission_mode": mode,
            "requires_outer_review": True,
        }
        (task / "task.json").write_bytes(encoded(metadata))
        require_task_protocol(metadata, load_protocol("delegated-v1", runtime))
        record = {
            "version": 1,
            "label": s["label"],
            "snapshot_id": snapshot["snapshot_id"],
            "profile": recipe["profile"],
            "protocol": "delegated-v1",
            "task_seconds": seconds,
            "recipe_source": recipe,
            "admission": admission,
            "apprentice_notes": {
                "enabled": notes_enabled,
                "path": "SUBAGENTS.md" if notes_enabled else None,
                "sha256": contract["inputs"].get("SUBAGENTS.md"),
                "editable": notes_enabled and "SUBAGENTS.md" in contract["allowed_write_paths"],
            },
            "venv": str(project / ".venv"),
            "runtime_dependencies": profile_dependencies(freeze, profiles[recipe["profile"]]),
            "files": file_manifest(pending),
        }
        if condition is not None:
            record["public_conditions"] = condition.contract()
        identifier = hashlib.sha256(encoded(record)).hexdigest()
        (pending / "package.json").write_bytes(encoded(record) + b"\n")
        (runtime / ".venv").symlink_to(project / ".venv")
        destination = package_path(identifier, store)
        if not destination.exists():
            verify_contents(pending, identifier)
            try:
                pending.rename(destination)
            except OSError as exc:
                # Another registration may have published this ID first.
                if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
        if pending.exists():
            verify_package(identifier, store)
            shutil.rmtree(pending)
        return {
            "package_id": identifier,
            "label": s["label"],
            "snapshot_id": snapshot["snapshot_id"],
        }
    except BaseException:
        shutil.rmtree(pending, ignore_errors=True)
        raise
