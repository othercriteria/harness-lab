"""Copy explicitly listed package sources into a Worker runtime or trial freeze."""

import hashlib
import json
import shutil
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]

# Trusted module paths, relative to task_graders/. Never infer a filename
# from a task, submission, or import discovered inside a candidate workspace.
GRADER_MODULES = {
    "switchyard-visual": ("switchyard.py", "_observations.py"),
    "switchyard-text": ("switchyard.py", "_observations.py"),
    "status-board-visual": ("status_board.py", "_observations.py"),
    "status-board-text": ("status_board.py", "_observations.py"),
    "release-channel": ("release_channel.py",),
    "reservation-loop": ("reservation.py", "reservation_loop.py", "reservation_probe.py"),
    "reservation-proof": ("reservation.py", "reservation_probe.py"),
    "reservation-batch": ("reservation.py", "reservation_probe.py"),
    "tabreport-maintenance": ("tabreport.py",),
    "tabreport-diff": ("tabreport_diff.py",),
}


def manifest(root):
    files = {}
    for path in sorted(root.rglob("*")):
        if "__pycache__" in path.relative_to(root).parts:
            continue
        if path.is_symlink():
            raise ValueError(f"Symlink in fixture: {path}")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {"sha256": digest, "files": files}


def regular_source(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular package source: {path}")
    return path


def manifest_sources(source, manifest, *, delegated, task_names=()):
    names = regular_source(manifest).read_text(encoding="utf-8").splitlines()
    files = set(names)
    if len(files) != len(names) or "__init__.py" not in files:
        raise ValueError(f"Expected unique module paths and __init__.py in {manifest}")
    selected = set(task_names)
    graders = {
        "task_graders/" + module
        for task in selected
        for module in GRADER_MODULES.get(task, ())
    }
    if missing := graders - files:
        raise ValueError(f"Missing required graders in {manifest}: {sorted(missing)}")
    # An unqualified task keeps the full inventory, including in a mixed batch.
    narrow = bool(selected) and selected <= GRADER_MODULES.keys()
    graders.add("task_graders/__init__.py")
    paths = []
    for name in names:
        *directories, filename = name.split("/")
        if not (
            filename.endswith(".py")
            and filename[:-3].isidentifier()
            and all(
                part.isidentifier() and part != "__pycache__" for part in directories
            )
        ):
            raise ValueError(f"Invalid Python module path in {manifest}: {name!r}")
        if delegated and directories[:1] == ["task_graders"]:
            if manifest.name == "delegated-modules.txt":
                raise ValueError("Delegated modules cannot include ladder graders")
            # Historical Lab trees used the full list minus ladder graders.
            continue
        if narrow and directories[:1] == ["task_graders"] and name not in graders:
            continue
        package = source
        for part in directories:
            package = package / part
            initializer = (package / "__init__.py").relative_to(source).as_posix()
            if package.is_symlink() or initializer not in files:
                raise ValueError(
                    f"Expected a regular package with a listed initializer: {package}"
                )
        paths.append(regular_source(source / name))
    return paths


def copy_package(project, destination, *, delegated=False, task_names=()):
    source = project / "harness_lab"
    if source.is_symlink():
        raise ValueError(f"Symlink package source: {source}")
    # Only explicitly supplied historical trees may predate the selection.
    modules = source / "delegated-modules.txt"
    selected = delegated and (
        project.resolve() == PROJECT or modules.exists() or modules.is_symlink()
    )
    if (
        not selected
        and not source.exists()
        and not any(
            (project / "scripts" / marker).exists()
            for marker in ("harness_lab.py", "runtime_sources.py")
        )
    ):
        return
    if not source.is_dir():
        raise ValueError(f"Missing package directory: {source}")

    target = destination / "harness_lab"
    target.mkdir()
    listing = modules if selected else source / "runtime-files.txt"
    if (
        not selected
        and not listing.exists()
        and not listing.is_symlink()
        and (project / "scripts/bounded_diff.py").is_file()
    ):
        # The first packaged layout used a fixed list and a per-module alias.
        paths = [
            regular_source(source / name) for name in ("__init__.py", "bounded_diff.py")
        ]
    else:
        paths = manifest_sources(
            source, listing, delegated=delegated, task_names=task_names
        )
        # Both campaign and trial re-freezes read the exact shipped inventory.
        inventory = target / "runtime-files.txt"
        if not delegated and not task_names:
            shutil.copyfile(listing, inventory)
        else:
            inventory.write_text(
                "".join(f"{path.relative_to(source).as_posix()}\n" for path in paths),
                encoding="utf-8",
            )
    for path in paths:
        output = target / path.relative_to(source)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, output)
