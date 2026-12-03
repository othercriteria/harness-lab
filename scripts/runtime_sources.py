"""Copy the Lab package into a new Worker runtime or trial input archive."""

import shutil

PACKAGE_FILES = ("__init__.py", "bounded_diff.py")


def copy_package(project, destination):
    source = project / "harness_lab"
    if source.is_symlink():
        raise ValueError(f"Symlink package source: {source}")
    # Flat historical trees predate both the package and this copier.
    if not source.exists() and not (project / "scripts/runtime_sources.py").exists():
        return
    if not source.is_dir():
        raise ValueError(f"Missing package directory: {source}")
    paths = [source / name for name in PACKAGE_FILES]
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular package source: {path}")
    target = destination / "harness_lab"
    target.mkdir()
    for path in paths:
        shutil.copyfile(path, target / path.name)
