"""Offline Ubuntu overlays where only /app/answer.txt crosses into grading."""

import hashlib
import shutil
import tomllib

if __package__:
    from . import dabstep
else:
    import dabstep

BASE = "ghcr.io/laude-institute/t-bench/ubuntu-24-04:20250624@sha256:d34916434f1304da8b1fc7aeb547d1bee53770a4c4fe0ff4637eaca293d648d5"
AIME_DOCKERFILE = "d637ec69ad42e6a832e8a6ea37867ef100fca8ffdd67f8240c5ff2faa0e55756"


def stage(source, dest, build, overlay, images):
    org = overlay["package"].split("/")[0]
    if org == "adyen":
        suite, dockerfile = "DABstep", dabstep.DOCKERFILE
    elif org == "aime":
        suite, dockerfile = "AIME", AIME_DOCKERFILE
    else:
        raise ValueError(f"Unsupported answer file package {org}")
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
        != dockerfile
    ):
        raise ValueError(f"Unexpected {suite} transfer or environment")
    build.mkdir(parents=True)
    setup = dabstep.agent_setup(build) if org == "adyen" else "ENV TEST_DIR=/tests\n"
    shutil.copytree(source, dest)
    shutil.copytree(source / "tests", build / "tests")
    (build / "Dockerfile").write_text(f"""FROM {BASE} AS runtime
WORKDIR /app
FROM runtime AS agent
{setup}FROM runtime AS verifier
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
