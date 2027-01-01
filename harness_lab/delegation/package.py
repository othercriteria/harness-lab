"""Outer-only registration of reviewed public work and a pinned local recipe.

This is not a solver tool. A package includes private evaluator and harness bytes;
only runtime/tasks/delegated-task/public may be mounted into the solver.
"""

import errno
import hashlib
import json
import shutil
import uuid
from pathlib import Path

from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    encoded,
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
from harness_lab.delegation.receipt import (
    STORE,
    TASK,
    file_manifest,
    package_path,
    read,
    verify_contents,
    verify_package,
)
from harness_lab.inference.recovery_policy import supports_cancellation_accounting
from harness_lab.inference.sampling import validate_sampling
from harness_lab.runtime.paths import DEFAULT_LAB_ROOT
from harness_lab.runtime.protocol import (
    MINI_VERSION,
    WORKER_HARNESS,
    load_protocol,
    require_task_protocol,
)
from harness_lab.runtime.sources import copy_package, regular_source

PROJECT = Path(__file__).resolve().parents[2]


def read_pinned(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Recipe input changed: {path}")
    return json.loads(data)


def profile_dependencies(freeze, profile):
    # The shared freeze also captured GPT-OSS's external chat template. New
    # packages include that pin only when the selected backend consumes it.
    pins = freeze["runtime_dependencies"].copy()
    template = str(DEFAULT_LAB_ROOT / "research/gpt-oss20b-admission-001/tool-template.jinja")
    if all(template not in arg for arg in profile.get("server_args", [])):
        pins.pop(template, None)
    return pins


def copy_runtime_sources(project, runtime):
    """Freeze operator-selected modules and the launchers used by a delegated job."""
    copy_package(project, runtime, delegated=True)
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


def catalog(project):
    registry = read(project / "configs/delegate-recipes-v1.json")
    if "mini_runtime" not in registry:
        return registry["recipes"]
    return [
        dict(row, mini_runtime=registry["mini_runtime"]) for row in registry["recipes"]
    ]


def bind_mini_runtime(project, pin, freeze):
    """Refresh only mini's imported modules, retaining all other original pins."""
    mini = read_pinned(project / pin["path"], pin["sha256"])
    if mini["version"] != MINI_VERSION:
        raise ValueError("Wrong mini-SWE-agent runtime pin")
    dependencies = freeze["runtime_dependencies"].copy()
    previous = [name for name in dependencies if "/site-packages/minisweagent/" in name]
    roots = {name.split("/minisweagent/")[0] + "/minisweagent/" for name in previous}
    if len(roots) != 1:
        raise ValueError("Expected one frozen mini-SWE-agent installation")
    root = roots.pop()
    for name in previous:
        del dependencies[name]
    for name, checksum in mini["files"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Invalid mini-SWE-agent module path")
        dependencies[root + name] = checksum
    return {**freeze, "runtime_dependencies": dependencies}


def pinned_inputs(project, recipe):
    profiles = read_pinned(project / recipe["server_config_path"], recipe["server_config_sha256"])
    limits = read_pinned(project / recipe["protocol_path"], recipe["protocol_sha256"])
    freeze = read_pinned(project / recipe["runtime_freeze"], recipe["runtime_freeze_sha256"])
    name = recipe["profile"]
    server = profiles[name]
    validate_sampling(server.get("sampling"))
    if limits.get("interrupt_repeated_reasoning") and not supports_cancellation_accounting(
        name, server
    ):
        raise ValueError("Delegate recovery requires a qualified single-slot backend")
    if "mini_runtime" in recipe:
        freeze = bind_mini_runtime(project, recipe["mini_runtime"], freeze)
        limits["coding_harness"] = WORKER_HARNESS
    return server, limits, freeze


def delegated_limits(limits, seconds, reserve, checkpoint_progress=False):
    """Turn a pinned template into the protocol written at registration."""
    limits = limits.copy()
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
    if checkpoint_progress:
        limits["checkpoint_progress"] = True
    return limits


def register(specification, *, project=PROJECT, store=STORE, source_project=None):
    """Prepare only; no GPU/service/network/model activity or candidate execution."""
    s = specification
    plan, condition = validate_specification(s)
    seconds, reserve = s["task_seconds"], s["verification_seconds"]
    admission = s["admission"]
    mode = admission.get("mode", "blind_reviewed")
    notes_enabled = s.get("apprentice_notes", False)
    choices = [r for r in catalog(project) if r["id"] == s["recipe_id"]]
    if len(choices) != 1:
        raise ValueError("Select one registered recipe")
    recipe = choices[0]
    profile, limits, freeze = pinned_inputs(project, recipe)
    packages = store / "packages"
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    packages.mkdir(mode=0o700, exist_ok=True)
    pending = packages / (".preparing-" + uuid.uuid4().hex)
    pending.mkdir(mode=0o700)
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
            encoded({recipe["profile"]: profile})
        )
        limits = delegated_limits(limits, seconds, reserve, s.get("checkpoint_progress", False))
        if "tool_profile" in s:
            from harness_lab.tools.static_review import restrict

            restrict(limits, condition.checks[0].rule["fields"])
        (runtime / "configs/protocols/delegated-v1.json").write_bytes(encoded(limits))
        task = runtime / "tasks" / TASK
        shutil.copytree(pending / "source/public", task / "public")
        (task / "public/task.md").write_text(
            render_task(s["brief"], snapshot, notes_enabled, condition, s.get("tool_profile"))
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
        if "tool_profile" in s:
            metadata["tool_profile"] = s["tool_profile"]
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
            "runtime_dependencies": profile_dependencies(freeze, profile),
            "files": file_manifest(pending),
        }
        if condition is not None:
            record["public_conditions"] = condition.contract()
        if "tool_profile" in s:
            record["tool_profile"] = s["tool_profile"]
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
