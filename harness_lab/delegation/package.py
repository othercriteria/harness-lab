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
from harness_lab.delegation.conditions import MemoLength
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT, LAB_ROOT, relocated_dependency
from harness_lab.runtime.protocol import load_protocol, require_task_protocol
from harness_lab.runtime.sources import copy_package
from harness_lab.verification.delegated import validate_plan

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


def public_contract_id(snapshot_id, brief, *, public_conditions=None):
    if not isinstance(brief, str):
        raise ValueError("Invalid public brief")
    condition = (
        MemoLength.from_conditions(public_conditions)
        if public_conditions is not None
        else None
    )
    return _contract_id(snapshot_id, brief, condition)


def _contract_id(snapshot_id, brief, condition):
    identity = {"snapshot_id": snapshot_id, "brief_sha256": digest(brief.encode())}
    if condition is not None:
        identity["public_conditions"] = condition.contract()
    return digest(encoded(identity))


def task_text(brief, snapshot, apprentice_notes=False, *, public_conditions=None):
    """Render the public assignment for preview with the same rules as registration."""
    condition = (
        MemoLength.from_conditions(public_conditions)
        if public_conditions is not None
        else None
    )
    return _task_text(brief, snapshot, apprentice_notes, condition)


def _task_text(brief, snapshot, apprentice_notes, condition):
    contract = snapshot["contract"]
    lines = [
        brief.rstrip("\n"),
        "",
        "## Edit scope",
        "",
        "Only the listed paths may be added, modified, or deleted; no other file changes are accepted.",
        "",
    ]
    lines += [f"- editable: {name}" for name in contract["allowed_write_paths"]]
    read_only = sorted(set(contract["inputs"]) - set(contract["allowed_write_paths"]))
    if read_only:
        lines.append("")
        lines.append("All other supplied files are read-only:")
        lines += [f"- read-only: {name}" for name in read_only]
    else:
        lines.append("")
        lines.append("All other supplied files are read-only.")
    if apprentice_notes:
        lines += [
            "", "## Apprentice notebook", "",
            "Read SUBAGENTS.md for this repository's working notes. The task brief"
            " and enforced edit scope govern this assignment; notes are advisory"
            " and may be incomplete or stale.",
        ]
        if "SUBAGENTS.md" in contract["allowed_write_paths"]:
            lines.append(
                "You may propose a concise notebook revision when this task gives"
                " useful new evidence. Keep it relevant to future work and identify"
                " the proposed revision in your handoff. Revisions require outer"
                " review before use in later jobs. No revision is required."
            )
    if condition is not None:
        lines.extend(condition.brief_lines())
    return "\n".join(lines) + "\n"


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


def validate_specification(specification):
    """Check the outer contract independently of the operator runtime."""
    required = {
        "label",
        "input_files",
        "allowed_write_paths",
        "brief",
        "task_seconds",
        "verification_seconds",
        "checks",
        "check_files",
        "admission",
    }
    if (
        not isinstance(specification, dict)
        or not required <= set(specification)
        or set(specification) - required - {
            "checkpoint_progress", "apprentice_notes", "recipe_task", "recipe_id",
            "public_conditions",
        }
    ):
        raise ValueError("Invalid outer job specification")
    s = specification
    selectors = {"recipe_task", "recipe_id"} & set(s)
    if len(selectors) != 1:
        raise ValueError("Select exactly one of recipe_task or recipe_id")
    selector = next(iter(selectors))
    if not isinstance(s[selector], str) or not 1 <= len(s[selector]) <= 120:
        raise ValueError("Invalid recipe selector")
    if type(s.get("checkpoint_progress", False)) is not bool:
        raise ValueError("checkpoint_progress must be a boolean")
    notes_enabled = s.get("apprentice_notes", False)
    if type(notes_enabled) is not bool:
        raise ValueError("apprentice_notes must be a boolean")
    if not isinstance(s["label"], str) or not 1 <= len(s["label"]) <= 120:
        raise ValueError("Invalid job label")
    if not isinstance(s["brief"], str) or not 1 <= len(s["brief"].encode()) <= 32768:
        raise ValueError("Invalid public brief")
    seconds, reserve = s["task_seconds"], s["verification_seconds"]
    if type(seconds) is not int or not 30 <= seconds <= 600:
        raise ValueError("Invalid delegated task ceiling")
    if type(reserve) is not int or not 5 <= reserve <= min(120, seconds // 2):
        raise ValueError("Invalid independent verification reserve")
    admission = s["admission"]
    if not isinstance(admission, dict) or admission.get("approved") is not True:
        raise ValueError("Outer public-contract admission required")
    # These are outer-owned attestations, not candidate-provided claims. The
    # experimental mode records absent pre-review honestly; application still
    # requires independent acceptance and the exact source/write-policy match.
    mode = admission.get("mode", "blind_reviewed")
    if mode == "outer_only_experimental":
        if set(admission) != {
            "approved", "mode", "public_contract_sha256", "reason"
        } or not isinstance(admission.get("reason"), str) or not (
            admission["reason"].strip() and len(admission["reason"]) <= 2000
        ):
            raise ValueError("Experimental admission requires an explicit reason and no blind evidence")
    elif mode == "blind_reviewed":
        for key in ("blind_review", "sealed_solution"):
            entry = admission.get(key, {})
            if set(entry) != {"path", "sha256"} or sha(entry["path"]) != entry["sha256"]:
                raise ValueError("Missing or changed blind admission evidence")
    else:
        raise ValueError("Unsupported delegated admission mode")
    plan = validate_plan({"version": 1, "checks": s["checks"]})
    condition = MemoLength.from_conditions(s.get("public_conditions", {}))
    if condition is not None:
        plan = validate_plan(
            {"version": 1, "checks": [condition.verifier_check(), *plan["checks"]]}
        )
    if not isinstance(s["check_files"], dict) or len(s["check_files"]) > 32:
        raise ValueError("Invalid private check selection")
    for name in s["check_files"]:
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]+\.(py|json|txt)", name)
            or name == "checks.json"
        ):
            raise ValueError("Invalid private check filename")
    return selector, plan, condition


def validate_public_scope(s, snapshot, condition):
    contract = snapshot["contract"]
    if s.get("apprentice_notes", False):
        if "SUBAGENTS.md" not in contract["inputs"]:
            raise ValueError("Enabled apprentice notes require SUBAGENTS.md as an explicit input")
    elif "SUBAGENTS.md" in contract["base"]:
        raise ValueError("Disabled apprentice notes require omitting SUBAGENTS.md from inputs and writes")
    if condition is not None and condition.path not in contract["allowed_write_paths"]:
        raise ValueError("memo-length path must be an allowed write path")
    if s["admission"].get("public_contract_sha256") != _contract_id(
        snapshot["snapshot_id"], s["brief"], condition
    ):
        raise ValueError("Admission describes a different public contract")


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
        (runtime / "scripts").mkdir(parents=True)
        for p in sorted((project / "scripts").glob("*.py")):
            if p.is_symlink():
                raise ValueError("Untrusted harness source alias")
            shutil.copyfile(p, runtime / "scripts" / p.name)
        copy_package(project, runtime)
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
            _task_text(s["brief"], snapshot, notes_enabled, condition)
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
