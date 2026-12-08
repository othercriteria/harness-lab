"""Exec the dedicated inference backend with TCP and Unix socket restrictions."""

import ctypes
import errno
import os
import platform
import socket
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


def restrict_unix_sockets(libc):
    """Install a seccomp filter before exec, after no_new_privs is set."""
    # Linux UAPI audit architecture and native socket/socketpair numbers.
    arch, socket_nr, pair_nr, connect_nr = {
        "x86_64": (0xC000003E, 41, 53, 42),
        "aarch64": (0xC00000B7, 198, 199, 203),
    }[platform.machine()]
    if sys.byteorder != "little":
        raise RuntimeError("Unsupported seccomp argument layout")

    class Instruction(ctypes.Structure):
        _fields_ = [
            ("code", ctypes.c_ushort),
            ("jt", ctypes.c_ubyte),
            ("jf", ctypes.c_ubyte),
            ("value", ctypes.c_uint32),
        ]

    class Program(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ushort),
            ("filter", ctypes.POINTER(Instruction)),
        ]

    load, equal, at_least, ret = 0x20, 0x15, 0x35, 0x06
    deny = 0x00050000 | errno.EPERM
    instructions = [
        (load, 0, 0, 4),  # seccomp_data.arch
        (equal, 1, 0, arch),
        (ret, 0, 0, 0x80000000),  # kill on an unexpected ABI
        (load, 0, 0, 0),  # seccomp_data.nr
        (at_least, 0, 1, 0x40000000),  # reject x32 syscall numbering
        (ret, 0, 0, deny),
        (equal, 0, 1, 425),  # io_uring_setup
        (ret, 0, 0, deny),
        (equal, 0, 1, connect_nr),
        (ret, 0, 0, 0x00050000 | errno.EACCES),
        (equal, 1, 0, socket_nr),
        (equal, 0, 6, pair_nr),
        (load, 0, 0, 16),  # low word of address family
        (equal, 0, 4, socket.AF_UNIX),
        (load, 0, 0, 24),  # low word of socket type
        (0x54, 0, 0, 0x0F),  # ignore SOCK_CLOEXEC and SOCK_NONBLOCK
        (equal, 1, 0, socket.SOCK_SEQPACKET),  # CUDA binds a local UVM endpoint
        (ret, 0, 0, deny),
        (ret, 0, 0, 0x7FFF0000),  # allow
    ]
    filters = (Instruction * len(instructions))(
        *(Instruction(*i) for i in instructions)
    )
    program = Program(len(filters), filters)
    if libc.prctl(22, 2, ctypes.byref(program), 0, 0):  # PR_SET_SECCOMP, FILTER
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def restrict_backend(port):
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
        restrict_unix_sockets(libc)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        restrict_backend(int(sys.argv[1]))
    except (ValueError, OSError, RuntimeError) as error:
        sys.exit(
            f"Cannot enforce dedicated backend socket policy (requires Landlock ABI 4+ and seccomp): {error}"
        )
    os.execv(sys.argv[2], sys.argv[2:])
