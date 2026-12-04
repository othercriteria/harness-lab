"""Verify a packed Nix store projection before substituting it for member binds."""

import os
import re
import stat
from pathlib import Path

STORE = Path("/nix/store")
VIEW_NAME = re.compile(
    r"[0-9abcdfghijklmnpqrsvwxyz]{32}-harness-lab-worker-runtime-store"
)


def same_bytes(original, copy):
    with original.open("rb") as left, copy.open("rb") as right:
        while block := left.read(1024 * 1024):
            if block != right.read(len(block)):
                return False
        return not right.read(1)


def attributes(path):
    return {
        key: os.getxattr(path, key, follow_symlinks=False)
        for key in os.listxattr(path, follow_symlinks=False)
    }


def verify_member(original, copy):
    left, right = original.lstat(), copy.lstat()
    if os.path.samestat(left, right):
        return
    if (
        left.st_mode != right.st_mode
        or left.st_uid != right.st_uid
        or left.st_gid != right.st_gid
        or left.st_mtime_ns != right.st_mtime_ns
        or attributes(original) != attributes(copy)
    ):
        raise ValueError(f"Store view metadata differs: {original}")
    if stat.S_ISDIR(left.st_mode):
        names = os.listdir(original)
        if set(names) != set(os.listdir(copy)):
            raise ValueError(f"Store view directory differs: {original}")
        for name in names:
            verify_member(original / name, copy / name)
    elif stat.S_ISLNK(left.st_mode):
        if os.readlink(original) != os.readlink(copy):
            raise ValueError(f"Store view symlink differs: {original}")
    elif stat.S_ISREG(left.st_mode):
        if left.st_size != right.st_size or not same_bytes(original, copy):
            raise ValueError(f"Store view file differs: {original}")
    else:
        raise ValueError(f"Unsupported store member: {original}")


def verified_store_view(configured, closure):
    if not configured:
        return None
    view = Path(configured)
    if (
        view.parent != STORE
        or not VIEW_NAME.fullmatch(view.name)
        or view.resolve(strict=True) != view
        or not view.is_dir()
    ):
        raise ValueError("Worker runtime store must be a direct immutable Nix output")
    if set(os.listdir(view)) != {Path(member).name for member in closure}:
        # A different interpreter or toolchain retains its own exact member binds.
        return None
    for member in closure:
        original = Path(member)
        verify_member(original, view / original.name)
    return view
