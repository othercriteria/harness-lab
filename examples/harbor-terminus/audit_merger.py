"""Audit a completed Harbor merger trial using its locally sealed verifier image."""

import argparse
import hashlib
import json
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

ARTIFACTS = ("merged_users.parquet", "conflicts.json")


def audit(trial):
    pins = json.loads((trial / "image-binding.json").read_bytes())
    image = pins["images"]["verifier"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected a local prepared verifier image ID")
    script = Path(__file__).with_name("check_merger.py").read_bytes()
    receipt = {
        "verifier_image": image,
        "checker_sha256": hashlib.sha256(script).hexdigest(),
        "artifacts": {},
    }
    with tempfile.TemporaryDirectory() as directory:
        sanitized = Path(directory)
        sanitized.chmod(0o755)
        for name in ARTIFACTS:
            path = trial / "artifacts" / "app" / name
            if any(p.is_symlink() for p in (path.parent.parent, path.parent, path)):
                raise ValueError("Unexpected symlink in sealed artifact path")
            if not path.exists():
                receipt["artifacts"][name] = None
                continue
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024 * 1024:
                raise ValueError("Expected bounded regular data file")
            data = path.read_bytes()
            target = sanitized / name
            target.write_bytes(data)
            target.chmod(0o444)
            receipt["artifacts"][name] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        # Only the sanitized bytes enter this fresh container. The checker is
        # supplied via stdin; Python ignores the submission as an import path.
        container = "merger-audit-" + uuid4().hex
        argv = [
            "docker",
            "run",
            "--rm",
            "--name",
            container,
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            "--pids-limit",
            "32",
            "--cpus",
            "1",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--ulimit",
            "nofile=128:128",
            "-e",
            "OPENBLAS_NUM_THREADS=1",
            "--mount",
            f"type=bind,source={sanitized},target=/input,readonly",
            "-i",
            image,
            "/usr/local/bin/python3.13",
            "-I",
            "-",
        ]
        try:
            run = subprocess.run(
                argv, input=script, capture_output=True, check=True, timeout=45
            )
        finally:
            # A cancelled/timed-out Docker CLI may leave its container running.
            state = subprocess.check_output(
                ["docker", "ps", "-aq", "--filter", f"name=^/{container}$"], timeout=15
            )
            if state.strip():
                subprocess.run(
                    ["docker", "rm", "-f", container],
                    capture_output=True,
                    check=True,
                    timeout=15,
                )
        receipt["result"] = json.loads(run.stdout)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.trial.resolve()), sort_keys=True, indent=2))
