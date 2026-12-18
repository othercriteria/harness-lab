"""Replay an extract-elf trial on x86-64 fixtures, outside the upstream score."""

import argparse
import hashlib
import json
import re
import stat
import struct
import subprocess
from pathlib import Path
from uuid import uuid4

SOURCE = b"""
const unsigned words[] = { 0xfedcba98, 0x12345678, 0xffffffff };
volatile unsigned index_value = 1;
unsigned scratch[41];
int main(void) { return words[index_value] + scratch[17]; }
"""


def regions(binary):
    """Read only trusted little-endian ELF64 fixtures, never a submission."""
    if binary[:6] != b"\x7fELF\x02\x01":
        raise ValueError("Expected ELF64 little endian")
    ph, sh = struct.unpack_from("<QQ", binary, 32)
    ps, pn, ss, sn, strings = struct.unpack_from("<5H", binary, 54)
    names = struct.unpack_from("<Q", binary, sh + strings * ss + 24)[0]
    reference, mapped = {}, {}

    def words(target, address, data):
        for i in range(0, len(data) - 3, 4):
            target[str(address + i)] = struct.unpack_from("<I", data, i)[0]

    for i in range(sn):
        name, address, offset, size = struct.unpack_from(
            "<I12xQQQ", binary, sh + i * ss
        )
        if binary[names + name :].partition(b"\0")[0] in (
            b".text",
            b".data",
            b".rodata",
        ):
            words(reference, address, binary[offset : offset + size])
    for i in range(pn):
        kind, offset, address, size, memory = struct.unpack_from(
            "<I4xQQ8xQQ", binary, ph + i * ps
        )
        if kind == 1:
            if not 0 <= size <= memory <= 1 << 20 or address % 4:
                raise ValueError("Unexpected load segment")
            words(mapped, address, binary[offset : offset + size].ljust(memory, b"\0"))
    if not reference or not reference.items() <= mapped.items():
        raise ValueError("Unexpected reference sections")
    return reference, mapped


def compare(output, reference, mapped):
    if not isinstance(output, dict) or any(type(v) is not int for v in output.values()):
        raise ValueError("Expected an object with integer values")
    shared = reference.keys() & output.keys()
    extra = (mapped.keys() & output.keys()) - reference.keys()

    def signed_only(keys):
        return sum(mapped[k] >= 2**31 and output[k] == mapped[k] - 2**32 for k in keys)

    return {
        "reference": len(reference),
        "matched": sum(output[k] == reference[k] for k in shared),
        "wrong": sum(output[k] != reference[k] for k in shared),
        "wrong_signed_only": signed_only(shared),
        "missing": len(reference) - len(shared),
        "extra_correct": sum(output[k] == mapped[k] for k in extra),
        "extra_wrong": sum(output[k] != mapped[k] for k in extra),
        "extra_wrong_signed_only": signed_only(extra),
        "outside": len(output.keys() - mapped.keys()),
        "mapped": len(mapped),
    }


def isolated(image, command, data=b""):
    name = "elf-audit-" + uuid4().hex
    args = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--pull",
        "never",
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=32m,noexec",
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
        "fsize=2097152",
        "-i",
        image,
        "sh",
        "-ec",
        command,
    ]
    try:
        return subprocess.run(
            args, input=data, stdout=subprocess.PIPE, timeout=30, check=True
        ).stdout
    except BaseException:
        subprocess.run(["docker", "rm", "-f", name], timeout=15, capture_output=True)
        raise


def audit(trial):
    image = json.loads((trial / "image-binding.json").read_bytes())["images"]["agent"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected a pinned agent image ID")
    path = trial / "artifacts/app/extract.js"
    if any(p.is_symlink() for p in (path.parent.parent, path.parent, path)):
        raise ValueError("Symlink in artifact path")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 1 << 20:
        raise ValueError("Expected a bounded regular file")
    script = path.read_bytes()
    fixtures = {
        "public": isolated(image, "cat /app/a.out"),
        "non_pie": isolated(
            image, "gcc -no-pie -x c -o /tmp/example - && cat /tmp/example", SOURCE
        ),
    }
    # Post-hoc address-width control. Link the same tiny image twice, changing
    # just the high word of its base. No fixture is executed.
    for label, base in (("low", "0x400000"), ("high", "0x100400000")):
        fixtures[label] = isolated(
            image,
            "gcc -nostdlib -no-pie -Wl,-e,main "
            f"-Wl,-Ttext-segment={base} -x c -o /tmp/example - && cat /tmp/example",
            SOURCE,
        )
    cases = {}
    for label, binary in fixtures.items():
        reference, mapped = regions(binary)
        if label == "high" and min(map(int, mapped)) != 0x100400000:
            raise ValueError("Unexpected high-address fixture")
        # Neither the checker nor the reference lives in the candidate container.
        output = isolated(
            image,
            f"head -c {len(binary)} >/tmp/input; cat >/tmp/extract.js; "
            "node /tmp/extract.js /tmp/input >/tmp/out 2>/tmp/err; head -c 2097152 /tmp/out",
            binary + script,
        )
        cases[label] = {
            "binary_sha256": hashlib.sha256(binary).hexdigest(),
            "output_sha256": hashlib.sha256(output).hexdigest(),
            **compare(json.loads(output), reference, mapped),
        }
    return {
        "agent_image": image,
        "script_sha256": hashlib.sha256(script).hexdigest(),
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    print(json.dumps(audit(parser.parse_args().trial.resolve()), indent=2))
