"""Install the pinned operator source once. Invoked by the Nix wrapper only."""

import fcntl
import os
import shutil
import sys
import tempfile
from pathlib import Path


def directory(path: Path, *, private: bool = False) -> None:
    info = path.lstat()
    if path.is_symlink() or not path.is_dir() or info.st_uid != os.geteuid():
        raise ValueError(f"Expected an operator-owned directory: {path}")
    if info.st_mode & (0o077 if private else 0o022):
        raise ValueError(f"Unsafe directory permissions: {path}")


def install(root: Path, source: Path, package: Path) -> Path:
    directory(root)
    parent = root / "operators"
    parent.mkdir(mode=0o700, exist_ok=True)
    directory(parent)
    target = parent / package.name
    # Serialize only publication. No descriptor is passed to the requested command.
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if not os.path.lexists(target):
            with tempfile.TemporaryDirectory(dir=parent) as staging:
                tree = Path(staging) / "source"
                shutil.copytree(source, tree, symlinks=True)
                tree.chmod(0o700)
                (tree / ".lab-source").write_text(str(source))
                tree.rename(target)
        directory(target, private=True)
        if (target / ".lab-source").read_text() != str(source):
            raise ValueError(f"Wrong operator installation for this pin: {target}")
        return target
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        for key in ("LOCAL_HARNESS_ROOT", "BIG_MODELS_ROOT"):
            value = Path(os.environ.get(key, ""))
            if not value.is_absolute() or ".." in value.parts or value == Path("/"):
                raise ValueError(f"Set {key} to a dedicated absolute directory")
        print(
            install(
                Path(os.environ["LOCAL_HARNESS_ROOT"]),
                Path(os.environ["HARNESS_LAB_SOURCE"]),
                Path(os.environ["HARNESS_LAB_OPERATOR"]),
            )
        )
    except (OSError, ValueError) as error:
        sys.exit(f"harness-lab-operator: {error}")
