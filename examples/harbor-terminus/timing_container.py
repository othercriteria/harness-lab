"""Trusted bootstrap for a single disposable timing container. No host execution."""

import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    request = json.load(sys.stdin)
    limits = {
        name: (Path("/sys/fs/cgroup") / name).read_text().strip()
        for name in ("cpu.max", "memory.max", "memory.swap.max", "pids.max")
    }
    quota, period = map(int, limits["cpu.max"].split())
    if (
        quota != request["cpus"] * period
        or limits["memory.max"] != str(4 * 1024**3)
        or limits["memory.swap.max"] != "0"
        or limits["pids.max"] != str(request["pids"])
    ):
        raise ValueError("Verifier cgroup limits differ from the requested limits")
    for name, expected in request["pins"].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Wrong verifier input: {name}")
    for name, encoded in request["files"].items():
        with Path(name).open("xb") as stream:
            stream.write(base64.b64decode(encoded, validate=True))
        Path(name).chmod(0o444)
    # Capture untrusted output in bounded tmpfs. Never let a submitted module
    # share a Python interpreter with the process recording the exit status.
    with tempfile.TemporaryFile() as log:
        try:
            status = subprocess.run(
                request["command"],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=request["seconds"],
            ).returncode
        except subprocess.TimeoutExpired:
            status = None
        log.seek(0)
        data = log.read(2_000_001)
    print(
        json.dumps(
            {
                "limits": limits,
                "exit": status,
                "truncated": len(data) > 2_000_000,
                "transcript": data[:2_000_000].decode(errors="replace"),
            }
        )
    )


if __name__ == "__main__":
    main()
