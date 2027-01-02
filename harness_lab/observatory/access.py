"""One browser credential per live loopback listener. Never accepts a URL token."""

import base64
import fcntl
import os
import secrets
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path


def runtime_directory():
    """Use a predictable filename only inside a private user runtime directory."""
    root = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    if root.is_absolute():
        try:
            info = root.lstat()
        except OSError:
            return None
        if (
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700
        ):
            return root
    return None


def password_name(port):
    return f"harness-lab-observe-{port}.password"


@contextmanager
def password_file(port):
    """Publish only after binding. Remove before releasing the port on normal exit."""
    password = secrets.token_urlsafe(24)
    expected = base64.b64encode(f"lab:{password}".encode())
    root = runtime_directory()
    prefix = f"harness-lab-observe-{port}"
    with tempfile.NamedTemporaryFile(
        dir=root or "/tmp", prefix=prefix + "-", delete=False
    ) as stream:
        path = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(password.encode() + b"\n")
            stream.flush()
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if root:
                destination = root / password_name(port)
                path.replace(destination)
                path = destination
            yield path, expected
        finally:
            path.unlink(missing_ok=True)


def allowed_origin(headers, port):
    hosts = headers.get_all("Host", [])
    if len(hosts) != 1 or hosts[0] not in (f"127.0.0.1:{port}", f"localhost:{port}"):
        return False
    return headers.get_all("Origin", []) in (
        [],
        ["http://" + hosts[0]],
    ) and headers.get_all("Sec-Fetch-Site", []) in ([], ["none"], ["same-origin"])


def authenticated(headers, expected):
    values = headers.get_all("Authorization", [])
    if len(values) != 1:
        return False
    scheme, _, encoded = values[0].partition(" ")
    return scheme.lower() == "basic" and secrets.compare_digest(
        encoded.encode("latin-1"), expected
    )
