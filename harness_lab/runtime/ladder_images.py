"""Run only the pinned PNG reader, with no workspace, host home or network."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from harness_lab.runtime.sandbox import checked_command, tool_path, write_json
from harness_lab.tools import png_decoder, read_file

# The flake output is pinned separately from the Worker Python environment.
PILLOW = Path("/nix/store/02wvj0v99xmxvaddbkvbbknh112d08jc-python3.13-pillow-12.3.0")
OUTPUT_CAP = 2560 * 1024
INVALID = "Use a readable single-frame PNG of at most 16 MiB and 8 megapixels."


class Decoder:
    def __init__(self, runtime, output):
        site = PILLOW / "lib/python3.13/site-packages"
        if not site.is_dir():
            raise RuntimeError(
                "Run nix build .#ladder-image-decoder before using view_image"
            )
        python_root = Path(runtime.python).parents[1]
        closure = checked_command(
            [
                tool_path("nix-store"),
                "--query",
                "--requisites",
                str(PILLOW),
                str(python_root),
            ]
        ).splitlines()
        args = [
            runtime.bwrap,
            "--unshare-all",
            "--unshare-user",
            "--die-with-parent",
            "--new-session",
            "--disable-userns",
            "--assert-userns-disabled",
            "--clearenv",
            "--cap-drop",
            "ALL",
        ]
        for path in sorted(set(closure)):
            if Path(path).parent != Path("/nix/store") or not Path(path).is_dir():
                raise ValueError("Invalid decoder dependency")
            args.extend(["--ro-bind", path, path])
        self.command = [
            *args,
            "--ro-bind",
            str(Path(png_decoder.__file__).resolve()),
            "/decode.py",
            "--remount-ro",
            "/",
            runtime.python,
            "-IBS",
            "/decode.py",
            str(site),
        ]
        write_json(output / "image-decoder.json", dict(argv=self.command))

    def __call__(self, workspace, arguments):
        path = read_file.validate(arguments)["path"]
        try:
            data = read_file.read_bytes(workspace, path)
        except (OSError, ValueError):
            return {"error": INVALID}
        with tempfile.TemporaryFile() as output:
            try:
                proc = subprocess.run(
                    self.command,
                    input=data,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                    check=False,
                    env={},
                )
            except subprocess.TimeoutExpired:
                return {"error": INVALID}
            if proc.returncode == 2:
                return {"error": INVALID}
            if proc.returncode:
                raise RuntimeError(f"Isolated image reader failed ({proc.returncode})")
            output.seek(0)
            raw = output.read(OUTPUT_CAP + 1)
        if len(raw) > OUTPUT_CAP:
            raise ValueError("Oversize decoder reply")
        result = json.loads(raw)
        if result["source_sha256"] != hashlib.sha256(data).hexdigest() or result[
            "source_bytes"
        ] != len(data):
            raise ValueError("Decoder source mismatch")
        return result
