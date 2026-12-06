"""Stage a self-contained Harbor task from the sealed release-channel v2 files."""

import argparse
import hashlib
import shutil
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parents[1] / "tasks" / "release-channel"
FROZEN = {
    "public/task.md": "8c09d314f4db5864472bf1f7ce68200df5100ee128e56d387ccee05854628b64",
    "public/current-release.cjs": "dda124494453d0d671638681236694fbfefb167861f48e7993c851b0f93405b0",
    "public/tests/public.cjs": "5c93595e1d6927f850187e967f7f3ef965855784b87f01bb55500acbf4c25c96",
    "private/cases.json": "0b71500e2c04a6f815c2d1ea8e42bc56e86a0c6b9d7f0a3691c953c4bfec89cd",
    "private/probe.cjs": "7679e786e7fc2ae83a91f26d058ffc4740272aa97db3f6b37cb73a9154d1a9a9",
    "private/reference/current-release.cjs": "d0eb0abdd1310fe520583874bcdc1793ce0bafe1e244fb4ea34119719bdd14f7",
}


def stage(destination):
    if destination.exists():
        raise FileExistsError(f"Use a new directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        package = Path(tmp) / "task"
        for name, expected in FROZEN.items():
            data = (TASK / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Frozen release-channel input differs: {name}")
            if name.startswith("public/"):
                targets = [f"environment/{name}", f"tests/{name}"]
                if name == "public/task.md":
                    targets.append("instruction.md")
            elif name.startswith("private/reference/"):
                targets = ["solution/reference/current-release.cjs"]
            else:
                targets = ["tests/" + Path(name).name]
            for relative in targets:
                target = package / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        for name in (
            "task.toml",
            "environment/Dockerfile",
            "solution/solve.sh",
            "tests/Dockerfile",
            "tests/test.sh",
            "tests/score.cjs",
        ):
            shutil.copy2(HERE / name, package / name)
        for role in ("environment", "tests"):
            shutil.copyfile(
                HERE / "offline.yaml", package / role / "docker-compose.yaml"
            )
        package.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New output task directory")
    stage(parser.parse_args().destination.resolve())
