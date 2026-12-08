import os
from pathlib import Path
import tempfile
import unittest

from harness_lab.inference.endpoint import (
    EndpointOwnershipError,
    owned_listener,
    process_identity,
)


class ListenerBindingTests(unittest.TestCase):
    def test_only_owned_loopback_bindings_at_configured_port(self):
        pid, port = 123, 12345
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = root / str(pid)
            for subdir in ("ns", "net", "fd"):
                (proc / subdir).mkdir(parents=True)
            (proc / "stat").write_text("123 (model) S " + "0 " * 19)
            os.symlink("net:[1]", proc / "ns/net")
            os.symlink("socket:[100]", proc / "fd/4")
            owner = process_identity(pid, root)

            def set_listeners(table, *listeners):
                (proc / "net" / table).write_text(
                    "header\n"
                    + "".join(
                        f"0: {addr}:{port:04X} 0 0A 0 0 0 0 0 {inode}\n"
                        for addr, inode in listeners
                    )
                )

            loop = ("0100007F", 100)
            set_listeners("tcp", loop)
            self.assertEqual(
                owned_listener(owner, port, root)["listener_inodes"], ["100"]
            )
            for addr in ("00000000", "0101A8C0"):
                set_listeners("tcp", loop, (addr, 100))
                with self.assertRaisesRegex(EndpointOwnershipError, "non-loopback"):
                    owned_listener(owner, port, root)
            set_listeners("tcp", ("0100007F", 101))
            with self.assertRaisesRegex(EndpointOwnershipError, "another process"):
                owned_listener(owner, port, root)
            set_listeners("tcp", loop)
            set_listeners("tcp6", ("0" * 32, 100))
            with self.assertRaisesRegex(EndpointOwnershipError, "non-loopback"):
                owned_listener(owner, port, root)
            set_listeners("tcp6", ("0" * 24 + "01000000", 100))
            self.assertTrue(owned_listener(owner, port, root))
            set_listeners("tcp")
            self.assertFalse(owned_listener(owner, port, root))
