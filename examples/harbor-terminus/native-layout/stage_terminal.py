"""Fetch the pinned terminal packages in a disposable preparation container."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path


def matches(stage, pins):
    return all(
        (stage / name).is_file()
        and hashlib.sha256((stage / name).read_bytes()).hexdigest() == digest
        for name, digest in pins.items()
    )


def stage_packages(root, image):
    pins = json.loads(Path(__file__).with_name("terminal-packages.json").read_bytes())
    kit = root / "terminal-kit"
    kit.mkdir(exist_ok=True)
    output = kit / "stage"
    if output.exists():
        if matches(output, pins):
            return
        raise ValueError(f"Existing kit differs from the pin: {output}")
    # Only this preparation container contacts the distribution mirrors.
    cid = subprocess.check_output(
        [
            "docker",
            "create",
            "--pull=never",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--cpus",
            "1",
            "--pids-limit",
            "96",
            "--entrypoint",
            "sh",
            image,
            "-ec",
            "apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y --download-only --no-install-recommends install tmux asciinema",
        ],
        text=True,
    ).strip()
    try:
        subprocess.run(["docker", "start", "-a", cid], check=True, timeout=300)
        with tempfile.TemporaryDirectory(dir=kit) as temp:
            stage = Path(temp) / "stage"
            stage.mkdir()
            for name in pins:
                subprocess.run(
                    [
                        "docker",
                        "cp",
                        f"{cid}:/var/cache/apt/archives/{name}",
                        str(stage / name),
                    ],
                    check=True,
                )
            if not matches(stage, pins):
                raise ValueError("Fetched Debian packages differ from the pinned kit")
            stage.rename(output)
    finally:
        subprocess.run(
            ["docker", "rm", "-f", cid], check=True, stdout=subprocess.DEVNULL
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    stage_packages(
        args.root.resolve(),
        "harborframework/terminal-bench@sha256:94bae8fb705be000efe1ed75ac910dbbcc664f398bd7f0474e3cbe3a07b41f21",
    )
