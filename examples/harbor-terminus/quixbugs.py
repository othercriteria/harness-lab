"""Prepare pinned QuixBugs Python packages for separate, offline verification."""

import hashlib
import re
import shutil
import tomllib
from pathlib import Path

PYTHON = "python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf"
TEST_SH = "e1aaacf8f4ab3b98bce12f7f263729c24b9f2f04937859bc3a5ca980f5e2a0ea"


def stage(source, dest, build, overlay, images):
    """Leave the original in both images. Only the fixed copy crosses the boundary."""
    package = overlay["package"].split("@")[0]
    match = re.fullmatch(r"quixbugs/python-([a-z][a-z0-9_]*)", package)
    if not match:
        raise ValueError("Expected a Python QuixBugs package")
    filename = match[1] + ".py"
    config = (source / "task.toml").read_text()
    parsed = tomllib.loads(config)
    if (
        parsed["task"]["name"] != package
        or overlay["artifacts"] != [f"/app/fixed_{filename}"]
        or parsed.get("artifacts")
        or "environment" in parsed["verifier"]
        or "docker_image" in parsed["environment"]
        or config.count("allow_internet = true") != 1
    ):
        raise ValueError(f"Unexpected QuixBugs transfer or environment for {package}")
    script = (source / "tests/test.sh").read_bytes()
    if hashlib.sha256(script).hexdigest() != TEST_SH:
        raise ValueError("Review the QuixBugs verifier installer before proceeding")
    # Keep the test invocation, flags and reward handling, removing runtime uv setup.
    verifier = (
        script.decode()
        .replace(
            "# Initialize uv and add pytest\nuv init\nuv add pytest pytest-timeout\n\n",
            "",
        )
        .replace("if uv run pytest ", "if python -m pytest ")
    )
    config = config.replace(
        "allow_internet = true",
        f'allow_internet = false\ndocker_image = "{images["agent"]}"',
    )
    config += f'\n[verifier.environment]\nallow_internet = false\ndocker_image = "{images["verifier"]}"\n'
    shutil.copytree(source, dest)
    build.mkdir(parents=True)
    shutil.copyfile(source / "environment" / filename, build / filename)
    shutil.copyfile(
        Path(__file__).with_name("quixbugs-verifier-linux-amd64.txt"),
        build / "requirements.lock",
    )
    shutil.copytree(source / "tests", build / "tests")
    for directory in (dest, build):
        (directory / "tests/test.sh").write_text(verifier)
    # Never execute the upstream curl | sh bootstrap. Keep pytest and the
    # original grading files off the agent image, including its parent layers.
    (build / "Dockerfile").write_text(f"""FROM {PYTHON} AS runtime
WORKDIR /app
ENV PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1
FROM runtime AS agent
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends tmux asciinema curl && rm -rf /var/lib/apt/lists/*
COPY {filename} /app/
FROM runtime AS verifier
COPY requirements.lock /requirements.lock
RUN PIP_NO_INDEX=0 python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r /requirements.lock
COPY {filename} /app/
COPY tests /tests
""")
    return config
