"""Copy explicitly listed package sources into a Worker runtime or trial freeze."""

import shutil


def regular_source(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular package source: {path}")
    return path


def manifest_sources(source, manifest, *, include_task_graders):
    names = regular_source(manifest).read_text(encoding="utf-8").splitlines()
    files = set(names)
    if len(files) != len(names) or "__init__.py" not in files:
        raise ValueError(f"Expected unique module paths and __init__.py in {manifest}")
    paths = []
    for name in names:
        *directories, filename = name.split("/")
        if not (
            filename.endswith(".py")
            and filename[:-3].isidentifier()
            and all(part.isidentifier() for part in directories)
        ):
            raise ValueError(f"Invalid Python module path in {manifest}: {name!r}")
        if not include_task_graders and directories[:1] == ["task_graders"]:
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


def copy_package(project, destination, *, include_task_graders=True):
    source = project / "harness_lab"
    if source.is_symlink():
        raise ValueError(f"Symlink package source: {source}")
    # Flat historical trees predate both the package and this copier.
    if not source.exists() and not any(
        (project / "scripts" / marker).exists()
        for marker in ("harness_lab.py", "runtime_sources.py")
    ):
        return
    if not source.is_dir():
        raise ValueError(f"Missing package directory: {source}")

    target = destination / "harness_lab"
    target.mkdir()
    manifest = source / "runtime-files.txt"
    if (
        not manifest.exists()
        and not manifest.is_symlink()
        and (project / "scripts/bounded_diff.py").is_file()
    ):
        # The first packaged layout used a fixed list and a per-module alias.
        paths = [
            regular_source(source / name) for name in ("__init__.py", "bounded_diff.py")
        ]
    else:
        paths = manifest_sources(source, manifest, include_task_graders=include_task_graders)
        if include_task_graders:
            shutil.copyfile(manifest, target / manifest.name)
        else:
            # Campaign and trial re-freezes can replay this manifest verbatim.
            (target / manifest.name).write_text(
                "".join(f"{path.relative_to(source).as_posix()}\n" for path in paths),
                encoding="utf-8",
            )
    for path in paths:
        output = target / path.relative_to(source)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, output)
