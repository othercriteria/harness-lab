"""One sealed AnTT module per disposable x86-64 KVM guest."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from harness_lab.runtime.control import deadline
from harness_lab.runtime.sandbox import write_json

NAMES = {"z", "s", "f", "q", "plus", "minus", "grant"}
PROOF = {"full", "idle", "grow", "certify"}
PASS, REJECT = 21, 23  # isa-debug-exit encodes (value << 1) | 1


def reconstruct(template, candidate):
    """Keep all trusted bytes and limit edits to the task's expression vocabulary."""
    if b"abbrev loop :" in template:
        from harness_lab.task_graders.reservation_loop import reconstruct_loop

        return reconstruct_loop(template, candidate)

    lines = template.split(b"\n")
    actual = candidate.split(b"\n")
    if len(lines) != len(actual):
        raise ValueError("Keep the original lines and final newline")
    batch = b"abbrev tally :" in template
    terms = []
    for n, (line, edit) in enumerate(zip(lines, actual), 1):
        if not line.endswith(b"= ?"):
            if line != edit:
                raise ValueError(f"Line {n} is fixed")
            continue
        head = line[:-1]
        body = edit[len(head) :]
        if not edit.startswith(head) or not re.fullmatch(rb"[a-z ()]{1,200}", body):
            raise ValueError(f"Line {n} needs one expression in place of ?")
        allowed = NAMES
        if not head.startswith(b"grant "):
            allowed = NAMES | PROOF
            if batch:
                allowed |= {"single", "tally", "a", "b"}
        if set(re.findall("[a-z]+", body.decode())) - allowed:
            raise ValueError(f"Line {n} contains an unknown name")
        terms.append(body.decode())
        lines[n - 1] = head + body
    if len(terms) != (9 if batch else 6):
        raise RuntimeError("Unexpected AnTT fixture")
    return b"\n".join(lines), terms[:3]


# Linux PR_SET_THP_DISABLE survives exec. Apply it only to the VMM process.
# Under fragmented RAM, direct compaction on QEMU faults exhausted a 10 s
# check budget even for the reference. Never relax the system-wide policy.
_SMALL_PAGES = """
import ctypes, os, sys
if ctypes.CDLL(None).prctl(41, 1, 0, 0, 0):
    raise SystemExit("Cannot disable THP for the AnTT guest")
os.execvp(sys.argv[1], sys.argv[1:])
"""


def guest_check(guest, source, timeout):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        lib = root / "work/src/Lib.antt"
        lib.parent.mkdir(parents=True)
        lib.write_bytes(source)
        lib.chmod(0o644)  # The unprivileged guest checker must be able to read it.
        with (root / "image").open("wb") as image:
            image.write(guest.base)
            subprocess.run(
                ["cpio", "-o", "-H", "newc", "--quiet", "--owner=0:0"],
                input=b"work/src/Lib.antt\n",
                stdout=image,
                cwd=root,
                check=True,
                timeout=2,
            )
        (root / "kernel").write_bytes(guest.kernel)
        command = [
            sys.executable,
            "-IS",
            "-c",
            _SMALL_PAGES,
            "prlimit",
            "--as=2147483648",
            "--cpu=8",
            "--fsize=65536",
            "--core=0",
            "--",
            "qemu-system-x86_64",
            "-no-user-config",
            "-nodefaults",
            "-no-reboot",
            "-machine",
            "pc,accel=kvm",
            "-cpu",
            "host",
            "-smp",
            "2",
            "-m",
            "512",
            "-display",
            "none",
            "-monitor",
            "none",
            "-nic",
            "none",
            "-serial",
            "file:serial",
            "-device",
            "isa-debug-exit,iobase=0xf4,iosize=4",
            "-sandbox",
            "on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny",
            "-kernel",
            "kernel",
            "-initrd",
            "image",
            "-append",
            "console=ttyS0 quiet panic=-1 random.trust_cpu=on",
        ]
        with (root / "stderr").open("wb") as errors:
            result = subprocess.run(
                command,
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=errors,
                timeout=min(10, timeout),
                env={"PATH": os.environ["PATH"]},
            )
        if result.returncode not in (PASS, REJECT):
            raise RuntimeError(
                f"AnTT guest exit {result.returncode}: "
                + (root / "stderr").read_text(errors="replace")[:500]
            )
        log = (root / "serial").read_text(errors="replace")
        if result.returncode == REJECT and not re.search(
            r"^/antt(?:-core)? rc=1 ", log, re.M
        ):
            raise RuntimeError("AnTT checker failure: " + log[:500])
        if result.returncode == PASS and "/antt-core rc=0 " not in log:
            raise RuntimeError("Incomplete AnTT core receipt")
        return result.returncode == PASS, log


def guest_directory():
    if not os.environ.get("LAB_ANTT_GUEST"):
        raise RuntimeError("Set LAB_ANTT_GUEST as described in examples/antt-guest")
    return Path(os.environ["LAB_ANTT_GUEST"])


def freeze_guest(task):
    # Bind the provisioned image before opening the GPU. No binaries in a trial.
    path = guest_directory()
    (task / "private/guest.sha256").write_bytes((path / "SHA256SUMS").read_bytes())


class Guest:
    def __init__(self, starter, output):
        path = guest_directory()
        self.template = starter.read_bytes()
        self.kernel = (path / "kernel").read_bytes()
        self.base = (path / "base.cpio").read_bytes()
        hashes = {
            k: hashlib.sha256(v).hexdigest()
            for k, v in (("kernel", self.kernel), ("base.cpio", self.base))
        }
        pinned = starter.parents[1] / "private/guest.sha256"
        expected = pinned if pinned.exists() else path / "SHA256SUMS"
        if expected.read_text() != "".join(f"{h}  {k}\n" for k, h in hashes.items()):
            raise RuntimeError("AnTT guest integrity mismatch")
        write_json(
            output / "antt-guest.json",
            {
                **hashes,
                "qemu": shutil.which("qemu-system-x86_64"),
            },
        )

    def check(self, workspace, prefix, timeout):
        started = time.monotonic()
        write_json(
            prefix.with_suffix(".request.json"),
            {
                "mode": "tool",
                "name": "execute",
                "arguments": {"command": "antt check"},
                "timeout": timeout,
            },
        )
        try:
            file = workspace / "Lib.antt"
            if file.is_symlink() or not file.is_file() or file.stat().st_size > 4096:
                raise ValueError("Expected one bounded regular Lib.antt")
            source, terms = reconstruct(self.template, file.read_bytes())
        except ValueError as exc:
            passed, log, terms = False, str(exc), None
        else:
            passed, log = guest_check(self, source, timeout)
        result = {
            "ok": passed,
            "returncode": 0 if passed else 1,
            "stdout": log,
            "stderr": "",
            "wall_seconds": time.monotonic() - started,
        }
        write_json(prefix.with_suffix(".result.json"), result)
        return result, terms


def verify(runtime, workspace, task, output, remaining):
    with deadline(remaining):
        proof, terms = runtime.antt.check(workspace, output / "proof", remaining)
        if terms is None:
            return {"passed": False, "proof": proof, "behavior": None}
        evaluation = output / "evaluation"
        evaluation.mkdir()
        shutil.copyfile(
            Path(__file__).with_name("reservation_probe.py"), evaluation / "probe.py"
        )
        write_json(evaluation / "grant.json", terms)
        result, _ = runtime.sandbox(
            workspace,
            {
                "mode": "grade",
                "argv": ["/bin/python3", "-IS", "/evaluation/probe.py"],
                "timeout": min(3, remaining),
            },
            output / "verification",
            evaluation=(evaluation, "/evaluation"),
        )
        behavior = result["ok"] and result["stdout"].strip() == "matched"
        return {
            "passed": proof["ok"] and behavior,
            "proof": proof,
            "behavior": behavior,
            "transport": result,
        }
