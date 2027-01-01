"""Read-only Linux mode checks for known evidence boundaries, without opening payloads."""

import os
import re
import stat
from collections import Counter
from contextlib import ExitStack, contextmanager
from pathlib import Path

# The index and a representative file inside each record. Never walk workspaces.
INDEXES = {
    "delegation/packages": (
        r"(?:[a-f0-9]{64}|\.preparing-[a-f0-9]{32})",
        "package.json",
    ),
    "delegation/jobs": (r"[a-f0-9]{32}", "request.json"),
    "delegation/keys": (r"[a-f0-9]{64}\.json", None),
    "runs": (r"[^/]+", "inputs.json"),
}
LIMIT = 10000
SAMPLES = 3


def mount_id(fd: int) -> str:
    for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines():
        if line.startswith("mnt_id:"):
            return line.split()[1]
    raise OSError("No mount identity")


@contextmanager
def directory(parent: int | None, name: str, mount: str | None = None):
    fd = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=parent)
    try:
        if mount is not None and mount_id(fd) != mount:
            raise OSError("Separate mount")
        yield fd
    finally:
        os.close(fd)


def private(st: os.stat_result) -> bool:
    if st.st_uid != os.geteuid():
        raise OSError("Different owner")
    return not st.st_mode & 0o077


def record_status(
    fd: int, name: str, marker: str | None, mount: str, protected: bool
) -> str:
    if marker is not None:
        with directory(fd, name, mount) as child:
            info = os.fstat(child)
            if private(info):
                return "private"
            if protected:
                return "protected_by_parent"
            if not info.st_mode & 0o011:
                return "inspect"
            status = record_status(child, marker, None, mount, False)
            # An owner-only marker cannot vouch for its siblings.
            return "inspect" if status == "private" else status
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        return "unknown"
    if private(info):
        return "private"
    if protected:
        return "protected_by_parent"
    return "possibly_readable" if info.st_mode & 0o044 else "inspect"


def inventory(fd: int, index: str, protected: bool) -> dict:
    pattern, marker = INDEXES[index]
    counts: Counter[str] = Counter()
    samples: list[str] = []
    mount = mount_id(fd)
    with os.scandir(fd) as entries:
        for i, entry in enumerate(entries):
            if i >= LIMIT:
                counts["truncated"] += 1
                break
            if not re.fullmatch(pattern, entry.name):
                counts["unrecognized"] += 1
                continue
            try:
                status = record_status(fd, entry.name, marker, mount, protected)
            except OSError:
                status = "unknown"
            counts[status] += 1
            if (
                status not in ("private", "protected_by_parent")
                and len(samples) < SAMPLES
            ):
                samples.append(entry.name)
    return {"counts": dict(counts), "examples": samples}


def inspect_path(path: Path, index: str | None = None, *, deep: bool = False) -> dict:
    """Start at the filesystem root, carrying an owner-only ancestor through the walk."""
    with ExitStack() as stack:
        try:
            if not path.is_absolute() or ".." in path.parts or path.anchor != "/":
                return {"status": "unknown"}
            fd = stack.enter_context(directory(None, "/"))
            parent_private = protected = False
            mount = None
            parts = path.parts[1:]
            if index:
                parts += Path(index).parts
            for i, part in enumerate(parts):
                if i == len(path.parts) - 1:
                    mount = mount_id(fd)
                fd = stack.enter_context(directory(fd, part, mount))
                info = os.fstat(fd)
                parent_private = protected
                protected |= info.st_uid == os.geteuid() and not info.st_mode & 0o077
            info = os.fstat(fd)
            if private(info):
                status = "private"
            elif parts and parent_private:
                status = "protected_by_parent"
            else:
                status = "inspect"
            result: dict = {
                "status": status,
                "mode": f"{stat.S_IMODE(info.st_mode):04o}",
            }
            if deep and index:
                result.update(inventory(fd, index, protected))
            return result
        except FileNotFoundError:
            return {"status": "missing"}
        except OSError:
            return {"status": "unknown"}


def audit(root: Path, *, deep: bool, extra: list[Path]) -> dict:
    return {
        "scope": "inventory" if deep else "directories",
        "root": inspect_path(root),
        "indexes": {name: inspect_path(root, name, deep=deep) for name in INDEXES},
        "extra": {str(path): inspect_path(path) for path in extra},
        "limitations": (
            "Mode bits only. No ACL, group membership, viewer or same-user assessment. "
            "Samples check representative metadata, never the entire tree."
        ),
    }
