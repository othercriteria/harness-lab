import ctypes
import errno
import json
import platform
import socket
import subprocess
import sys
import tempfile
import unittest

from harness_lab.inference import backend_tcp


class DedicatedBackendTcpTests(unittest.TestCase):
    def launch(self, port, source, *args):
        return subprocess.run(
            [
                sys.executable,
                "-IBS",
                backend_tcp.__file__,
                str(port),
                sys.executable,
                "-IBS",
                "-c",
                source,
                *map(str, args),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_policy_error_prevents_exec(self):
        result = self.launch(0, "print('launched')")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Cannot enforce dedicated backend socket policy", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_backend_can_serve_but_cannot_connect_or_bind_another_port(self):
        if (
            sys.platform != "linux"
            or platform.machine() not in {"x86_64", "aarch64"}
            or ctypes.sizeof(ctypes.c_void_p) != 8
        ):
            self.skipTest("requires a supported native Linux ABI")
        if ctypes.CDLL(None).syscall(444, None, 0, 1) < 4:
            self.skipTest("kernel does not expose Landlock TCP rights")

        with socket.socket() as target:
            target.bind(("127.0.0.1", 0))
            target.listen()
            destination = target.getsockname()
            with socket.create_connection(destination, timeout=2), target.accept()[0]:
                pass
            with socket.socket() as reserve:
                reserve.bind(("127.0.0.1", 0))
                port = reserve.getsockname()[1]
            probe = """
import json, socket, sys
port, target = map(int, sys.argv[1:3])
with socket.socket() as server, socket.socket() as client, socket.socket() as extra:
    server.bind(("127.0.0.1", port))
    server.listen()
    denied = client.connect_ex(("127.0.0.1", target))
    try:
        extra.bind(("127.0.0.1", 0))
    except OSError as error:
        bind = error.errno
    else:
        bind = 0
    print(json.dumps([server.getsockname()[1], denied, bind]))
"""
            # The unrestricted control reaches our own Unix listener. The same
            # interpreter under the production launcher cannot reach it.
            unix_probe = """
import errno
for open_socket in (lambda: socket.socket(socket.AF_UNIX),
                    lambda: socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM), socket.socketpair):
    try:
        open_socket()
    except OSError as error:
        assert error.errno == errno.EPERM, error
    else:
        sys.exit("unexpected Unix socket access")
with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
    assert client.connect_ex(sys.argv[3]) == errno.EACCES
"""
            with (
                tempfile.TemporaryDirectory() as root,
                socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as local,
            ):
                path = root + "/admin.sock"
                local.bind(path)
                local.listen()
                with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
                    client.connect(path)
                    local.accept()[0].close()
                result = self.launch(port, probe + unix_probe, port, destination[1], path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(result.stdout), [port, errno.EACCES, errno.EACCES]
            )
