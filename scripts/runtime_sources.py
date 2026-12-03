"""Copy explicitly listed package sources into a Worker runtime or trial freeze."""

import shutil


def regular_source(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular package source: {path}")
    return path


def copy_package(project, destination):
    source = project / "harness_lab"
    if source.is_symlink():
        raise ValueError(f"Symlink package source: {source}")
    # Flat historical trees predate both the package and this copier.
    if not source.exists() and not (project / "scripts/runtime_sources.py").exists():
        return
    if not source.is_dir():
        raise ValueError(f"Missing package directory: {source}")

    manifest = source / "runtime-files.txt"
    if (
        not manifest.exists()
        and not manifest.is_symlink()
        and (project / "scripts/bounded_diff.py").is_file()
    ):
        # The first packaged layout used a fixed list and a per-module alias.
        names = ["__init__.py", "bounded_diff.py"]
        paths = []
    else:
        names = regular_source(manifest).read_text(encoding="utf-8").splitlines()
        if (
            "__init__.py" not in names
            or len(set(names)) != len(names)
            or any(not n.endswith(".py") or not n[:-3].isidentifier() for n in names)
        ):
            raise ValueError(f"Expected unique Python module filenames in {manifest}")
        paths = [manifest]
    paths.extend(regular_source(source / name) for name in names)
    target = destination / "harness_lab"
    target.mkdir()
    for path in paths:
        shutil.copyfile(path, target / path.name)
