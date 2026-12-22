"""Build only the client image. Never install a client into the task or host."""

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = {
    "o1": (
        "opencode-linux-x64@1.19.6",
        "SUQS023u46+2+wMUej1Cm8VSFpHUd2c6cO4m2r7suRaCgrdIjR1iXr7ebl31xb/gHzaYS65xnj1fxRqHpzhU1A==",
    ),
    "o2": (
        "@opencode/cli-linux-x64@2.6.6",
        "Hf7kfkEGVWB4DVRNYoVuGv6kGZXOeRmyeQQEoRJC1Y8ucGrxjlrdIg5TH8ovSnjq1v/y3PBG3lQolvMNbyVjwA==",
    ),
}


def unpack(archive, digest, dest):
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha512").digest() != base64.b64decode(
            digest, validate=True
        ):
            raise ValueError("OpenCode archive digest mismatch")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r:gz") as tar:
            binary = tar.getmember("package/bin/opencode")
            if not binary.isfile() or binary.size > 300 * 1024 * 1024:
                raise ValueError("Unexpected OpenCode binary")
            with tar.extractfile(binary) as data, dest.open("xb") as output:
                shutil.copyfileobj(data, output)
    dest.chmod(0o755)


def build(root):
    receipt = root / "client-image.json"
    if receipt.exists():
        raise FileExistsError(receipt)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        tmp = Path(temp)
        context = tmp / "context"
        (context / "rlm").mkdir(parents=True)
        shutil.copyfile(HERE / "Dockerfile", context / "Dockerfile")
        shutil.copyfile(HERE / "requirements.txt", context / "rlm/requirements.txt")
        for name, (package, digest) in PACKAGES.items():
            (context / name).mkdir()
            subprocess.run(
                [
                    "npm",
                    "pack",
                    "--ignore-scripts",
                    "--cache",
                    str(tmp / "cache"),
                    package,
                ],
                cwd=tmp,
                check=True,
            )
            (archive,) = tmp.glob("*.tgz")
            unpack(archive, digest, context / name / "cli")
            archive.unlink()
        iid = tmp / "id"
        subprocess.run(
            ["docker", "build", "--iidfile", str(iid), str(context)], check=True
        )
        image = subprocess.check_output(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                "{{.Id}}",
                iid.read_text().strip(),
            ],
            text=True,
        ).strip()
        with receipt.open("x") as out:
            json.dump({"image": image}, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    build(parser.parse_args().root.resolve(strict=True))
