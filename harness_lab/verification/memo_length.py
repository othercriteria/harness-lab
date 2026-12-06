"""Standalone public checker. Both sandboxes run these bytes with Python -I -S."""

import os
import re
import stat
import sys

# Delegate's maximum exported workspace size. Bound reads in the live workspace too.
MAX_BYTES = 16 * 1024 * 1024


def check(path, maximum):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as memo:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("expected a regular file")
            data = memo.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("file exceeds workspace size limit")
        text = data.decode("utf-8")
    except (OSError, ValueError) as exc:
        print(f"FAIL memo-length: {path}: {exc}")
        return 1
    count = sum(1 for _ in re.finditer(r"\S+", text))
    passed = count <= maximum
    message = (
        f"{'PASS' if passed else 'FAIL'} memo-length: {count} words, maximum {maximum}"
    )
    if not passed:
        message += f", cut at least {count - maximum}"
    print(message)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(check(sys.argv[1], int(sys.argv[2])))
