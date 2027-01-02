"""Offline DABstep overlay. Pin the seven shared files once per panel."""

import hashlib
import shutil
import tomllib
import urllib.request
from pathlib import Path

BASE = "ghcr.io/laude-institute/t-bench/ubuntu-24-04:20250624@sha256:d34916434f1304da8b1fc7aeb547d1bee53770a4c4fe0ff4637eaca293d648d5"
REVISION = "6d9454869365da5aaf409b1c75b3dd34f471bc56"
DOCKERFILE = "c20a321f2d96924cb750829f2a9d08a317b0365ac914017bdff0350d6f44d14e"
CONTEXT = {
    "acquirer_countries.csv": "6744cf1962e4b5086342821e627f4557c32f06c3c58e8b0ff3b449dcc634f37f",
    "fees.json": "9a833666ae9be5a8e756dd1fe076c72e7c502d64161315ffa8fee9e5bf2599dc",
    "manual.md": "bb7f4ca6fdc759af1f480702b3a3b12e17e9293b0d38a1dbfbbc8ffc1e572d2c",
    "merchant_category_codes.csv": "83247d79f5ddcdd180e02f184b644f4912731942a2fc58d91f2a06b911d04b41",
    "merchant_data.json": "f158e834de27ee8407e99d9c32da690357981d2770958fd302a9bb79ced83581",
    "payments-readme.md": "8754b92d0b3127856ff72266ea482995d2a1f6a34d0a12732f7c26f527f2c4a5",
    "payments.csv": "5fbb26210a45427d7a6560cfab3a362a08e4067f27cd03695f211a51c47ffc25",
}


def cache_context(cache):
    cache.mkdir(parents=True, exist_ok=True)
    for filename, digest in CONTEXT.items():
        cached = cache / filename
        if not cached.exists():
            url = f"https://huggingface.co/datasets/adyen/DABstep/resolve/{REVISION}/data/context/{filename}"
            with urllib.request.urlopen(url, timeout=60) as response:
                content = response.read(32 * 1024 * 1024)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError(f"Unexpected DABstep download for {filename}")
            with cached.open("xb") as out:
                out.write(content)
        elif (
            cached.is_symlink()
            or hashlib.sha256(cached.read_bytes()).hexdigest() != digest
        ):
            raise ValueError(f"Unexpected cached DABstep data for {filename}")


def stage_context(cache, target):
    cache_context(cache)
    target.mkdir()
    for filename, digest in CONTEXT.items():
        cached = cache / filename
        staged = target / filename
        shutil.copyfile(cached, staged)
        if hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected cached DABstep data for {filename}")


def stage(source, dest, build, overlay, images):
    config = (source / "task.toml").read_text()
    parsed = tomllib.loads(config)
    if (
        parsed["task"]["name"] != overlay["package"].split("@")[0]
        or overlay["artifacts"] != ["/app/answer.txt"]
        or parsed.get("artifacts")
        or "environment" in parsed["verifier"]
        or "docker_image" in parsed["environment"]
        or config.count("allow_internet = true") != 1
        or hashlib.sha256((source / "environment/Dockerfile").read_bytes()).hexdigest()
        != DOCKERFILE
    ):
        raise ValueError("Unexpected DABstep transfer or environment")
    build.mkdir(parents=True)
    stage_context(build.parents[1] / "dabstep-data" / REVISION, build / "data")
    shutil.copytree(source, dest)
    shutil.copytree(source / "tests", build / "tests")
    shutil.copyfile(
        Path(__file__).with_name("dabstep-linux-amd64.txt"), build / "requirements.lock"
    )
    (build / "Dockerfile").write_text(f"""FROM {BASE} AS runtime
WORKDIR /app
FROM runtime AS agent
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y python3-pip curl && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /requirements.lock
RUN python3 -m pip install --break-system-packages --no-cache-dir --require-hashes --only-binary=:all: -r /requirements.lock
COPY data/ /app/data/
FROM runtime AS verifier
COPY tests /tests
""")
    config = config.replace(
        "allow_internet = true",
        f'allow_internet = false\ndocker_image = "{images["agent"]}"',
    )
    return (
        config
        + f'\n[verifier.environment]\nallow_internet = false\ndocker_image = "{images["verifier"]}"\n'
    )
