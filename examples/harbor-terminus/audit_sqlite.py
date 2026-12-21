"""Check a sealed sqlite-with-gcov trial independently of its Harbor reward."""

import argparse
import hashlib
import json
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4


def stage(trial, target):
    """Copy only the resolved executable and bounded regular notes, never counters."""
    artifacts = trial / "artifacts"
    app = artifacts / "app"
    tree = app / "sqlite"
    for path in (artifacts, app, tree):
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise ValueError("Expected real artifact directories")
    transfer = json.loads((trial / "path-transfer.json").read_bytes())
    match = re.fullmatch(
        r"(/[^\n]+)\n([0-9a-f]{64})  /app/\.lab-path-sqlite3\n?",
        transfer["output"],
    )
    if transfer["returncode"] != 0 or not match:
        raise ValueError("No successful PATH export")
    hashes = {}
    remaining = 128 << 20

    def copy(path, dest, executable=False):
        nonlocal remaining
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or (executable and not info.st_mode & 0o111):
            raise ValueError("Expected a regular executable or coverage note")
        remaining -= info.st_size
        if remaining < 0 or len(hashes) >= 257:
            raise ValueError("SQLite audit input exceeds 128 MiB or 256 notes")
        data = path.read_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o555 if executable else 0o444)
        hashes[str(path.relative_to(app))] = hashlib.sha256(data).hexdigest()

    copy(app / ".lab-path-sqlite3", target / "sqlite3", executable=True)
    if hashes[".lab-path-sqlite3"] != match[2]:
        raise ValueError("Collected executable differs from PATH export")
    for directory, _, files in tree.walk(on_error=raise_walk_error):
        for name in sorted(files):
            if name.endswith(".gcno"):
                path = directory / name
                copy(path, target / "notes" / path.relative_to(tree))
    # The container runs as a different uid, even with a private operator umask.
    for directory, _, _ in target.walk():
        directory.chmod(0o755)
    return {"path": match[1], "sha256": hashes}


def raise_walk_error(error):
    raise error


def audit(trial):
    image = json.loads((trial / "image-binding.json").read_bytes())["images"]["agent"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected a pinned SQLite agent image ID")
    script = Path(__file__).with_name("check_sqlite.py").read_bytes()
    name = "sqlite-audit-" + uuid4().hex
    with tempfile.TemporaryDirectory() as directory:
        # Keep the host parent private even though the container uid needs
        # traversal rights on the directory mounted inside it.
        inputs = Path(directory) / "input"
        receipt = stage(trial, inputs)
        receipt.update(
            agent_image=image, checker_sha256=hashlib.sha256(script).hexdigest()
        )
        args = [
            "docker",
            "run",
            "--rm",
            "--init",
            "--name",
            name,
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--user",
            "10001:10001",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--cpus",
            "1",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--pids-limit",
            "32",
            "--ulimit",
            "cpu=20",
            "--ulimit",
            "fsize=67108864",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,nodev,size=192m",
            "--mount",
            f"type=bind,source={inputs},target=/input,readonly",
            "-i",
            image,
            "python3",
            "-IBS",
            "-",
        ]
        try:
            run = subprocess.run(
                args, input=script, capture_output=True, check=True, timeout=40
            )
        finally:
            # The Docker client may have timed out while its container was live.
            if subprocess.check_output(
                ["docker", "ps", "-aq", "--filter", f"name=^/{name}$"], timeout=15
            ).strip():
                subprocess.run(
                    ["docker", "rm", "-f", name],
                    check=True,
                    capture_output=True,
                    timeout=15,
                )
        receipt["result"] = json.loads(run.stdout)
        return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    print(json.dumps(audit(parser.parse_args().trial), indent=2))
