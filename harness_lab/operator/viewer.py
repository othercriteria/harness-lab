"""Find credentials published by live local Observatory listeners."""

import argparse
import fcntl
import os
import re
import stat
import sys

from harness_lab.observatory.access import password_name, runtime_directory

WORKER = 8765
HARBOR = 8766


def lookup(port):
    """Read a private locked file. Never send credentials to probe a listener."""
    root = runtime_directory()
    if root is None:
        raise ValueError(
            "No private runtime directory. Use the file printed at startup."
        )
    try:
        fd = os.open(
            root / password_name(port), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
        )
    except FileNotFoundError:
        raise ValueError(
            "No published password. Check the viewer and its startup message."
        ) from None
    except OSError:
        raise ValueError("Cannot open a trusted password file.") from None
    try:
        info = os.fstat(fd)
        if not (
            stat.S_ISREG(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
        ):
            raise ValueError("Unsafe password file.")
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            pass  # The publishing viewer holds an exclusive lock.
        else:
            raise ValueError(
                "Unlocked password file. Stale or older viewer. Check startup."
            )
        data = os.read(fd, 34)
        if not re.fullmatch(rb"[A-Za-z0-9_-]{32}\n", data):
            raise ValueError("Invalid password file.")
        return data[:-1].decode("ascii")
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "password", "harbor-password"))
    parser.add_argument("--port", type=int, help="Override the usual local port")
    args = parser.parse_args(argv)
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if args.action == "status":
        for port in [args.port] if args.port else [WORKER, HARBOR]:
            try:
                lookup(port)
                state = "viewer holds a password file"
            except ValueError as error:
                state = str(error)
            print(f"http://127.0.0.1:{port}  {state}")
        return
    if not sys.stdout.isatty():
        parser.exit(1, "Reveal the password only in a private terminal.\n")
    port = args.port or (HARBOR if args.action == "harbor-password" else WORKER)
    try:
        print(lookup(port))
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
