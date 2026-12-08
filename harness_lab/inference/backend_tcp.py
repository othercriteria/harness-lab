"""Exec the dedicated inference backend with a Linux Landlock TCP policy."""

import ctypes
import os
import platform
import sys

# Linux UAPI, include/uapi/linux/landlock.h. TCP rights require ABI 4.
_BIND_TCP = 1
_CONNECT_TCP = 2
_RULE_NET_PORT = 2
_PR_SET_NO_NEW_PRIVS = 38


class Ruleset(ctypes.Structure):
    _fields_ = [
        ("handled_access_fs", ctypes.c_uint64),
        ("handled_access_net", ctypes.c_uint64),
    ]


class NetPort(ctypes.Structure):
    _fields_ = [("allowed_access", ctypes.c_uint64), ("port", ctypes.c_uint64)]


def restrict_tcp(port):
    if not 1 <= port <= 65535:
        raise ValueError("Expected an explicit TCP listener port")
    # Syscall numbers below are shared by these native 64-bit Linux ABIs.
    if (
        sys.platform != "linux"
        or platform.machine() not in {"x86_64", "aarch64"}
        or ctypes.sizeof(ctypes.c_void_p) != 8
    ):
        raise RuntimeError("Dedicated backend requires native x86-64 or arm64 Linux")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long

    def checked(result):
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        return result

    # Request the needed rights directly. An older or disabled kernel refuses
    # the ruleset, so the executable cannot start with silently weaker rights.
    rules = Ruleset(0, _BIND_TCP | _CONNECT_TCP)
    fd = checked(libc.syscall(444, ctypes.byref(rules), ctypes.sizeof(rules), 0))
    try:
        listener = NetPort(_BIND_TCP, port)
        checked(libc.syscall(445, fd, _RULE_NET_PORT, ctypes.byref(listener), 0))
        checked(libc.prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        checked(libc.syscall(446, fd, 0))
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        restrict_tcp(int(sys.argv[1]))
    except (ValueError, OSError, RuntimeError) as error:
        sys.exit(
            f"Cannot enforce dedicated backend TCP policy (requires Landlock ABI 4+): {error}"
        )
    os.execv(sys.argv[2], sys.argv[2:])
