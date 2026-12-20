"""Collect fixed-file timing evidence or summarize a local JSONL receipt offline."""

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path

from harness_lab.delegation.artifacts import digest, read_file

from .timing_report import summarize

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results"
EIGEN = "largest-eigenval"
MJCF = "tune-mjcf"
TASKS = {
    EIGEN: {
        "file": "eigen.py",
        "probe": "audit_eigen.py",
        "image": json.loads((RESULTS / "harbor-pip-328.json").read_bytes())["images"][
            "verifier"
        ],
        "pins": {
            "/tests/test_outputs.py": "cdc58e3aa0960dac2e12a12b1cfa4131237d697762a6a78ebf33f80d2eb168ce",
            "/tests/test.sh": "646d39788770addc2108c797b7b6828870fa830b5ff2c37453480aa4035c3437",
        },
        "seeds": {"paired_correctness": 24026, "paired_timing": 24027, "upstream": 0},
    },
    MJCF: {
        "file": "model.xml",
        "probe": "audit_mjcf.py",
        "image": json.loads((RESULTS / "harbor-discovery-357.json").read_bytes())[
            "tasks"
        ][MJCF]["images"]["verifier"],
        "pins": {
            "/tests/test_outputs.py": "3f20e17eb16bb51e236a9321ddc1331345838467473c5a6faf7e1c762af10bbc",
            "/tests/test.sh": "7232a7f958de985f93c97d5c5ca44c02517737a4fc59fddccdf06f9f46410027",
            "/tests/model_ref.xml": "f3561cbea5bb024886e9627e795c8f60a3984bd749853073bbd433d0e49bf0b7",
        },
        "seeds": {"paired": list(range(12)), "upstream": "uncontrolled random draws"},
    },
}
LIMITS = [
    "--network=none",
    "--read-only",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--user=10001:10001",
    "--memory=4g",
    "--memory-swap=4g",
    "--ulimit=cpu=150:160",
    "--ulimit=fsize=16777216:16777216",
    "--tmpfs=/tmp:rw,noexec,size=64m",
    "--tmpfs=/app:rw,noexec,size=64m,mode=1777",
    "--tmpfs=/logs/verifier:rw,noexec,size=16m,mode=1777",
    "-e",
    "OPENBLAS_NUM_THREADS=1",
    "-e",
    "OMP_NUM_THREADS=1",
    "-e",
    "PYTHONDONTWRITEBYTECODE=1",
]
SECONDS = 180
PYTHON = "/usr/local/bin/python3.13"


def prepare(task, artifact, expected, image, reference, regrades):
    spec = TASKS[task]
    image = image or spec["image"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Supply a trusted local verifier image ID")
    data = read_file(artifact.parent, artifact.name, limit=2_000_000)
    if digest(data) != expected:
        raise ValueError("Candidate SHA-256 mismatch")
    files = {spec["file"]: data}
    if task == MJCF:
        ref = reference or artifact.with_name("model_ref.xml")
        files["model_ref.xml"] = read_file(ref.parent, ref.name, limit=2_000_000)
        if digest(files["model_ref.xml"]) != spec["pins"]["/tests/model_ref.xml"]:
            raise ValueError("Expected the unchanged model_ref.xml from the submission")
    elif reference is not None:
        raise ValueError("Only tune-mjcf takes a reference file")
    probe = (HERE / spec["probe"]).read_bytes()
    bootstrap = (HERE / "timing_container.py").read_bytes()
    metadata = {
        "task": task,
        "image": image,
        "pins": spec["pins"],
        "seeds": spec["seeds"],
        "artifact_sha256": {name: digest(data) for name, data in files.items()},
        "probe_sha256": digest(probe),
        "bootstrap_sha256": digest(bootstrap),
        "controller_sha256": digest(Path(__file__).read_bytes()),
        "regrades_requested": regrades,
        "docker_options": LIMITS,
        "seconds_per_command": SECONDS,
    }
    return metadata, files, probe, bootstrap


def run(metadata, files, probe, bootstrap, paired):
    eigen = metadata["task"] == EIGEN
    cpus, pids = (1, 64) if eigen and paired else (2, 256)
    if paired:
        command = [PYTHON, "-IB", "-c", probe.decode()]
    else:
        command = [
            "python" if eigen else PYTHON,
            "-m",
            "pytest",
            "--ctrf",
            "/logs/verifier/ctrf.json",
            "/tests/test_outputs.py",
            "-rA",
        ]
    argv = [
        "docker",
        "run",
        "--rm",
        "--init",
        "--pull=never",
        "--log-driver=none",
        *LIMITS,
        f"--cpus={cpus}",
        f"--pids-limit={pids}",
        "--workdir=/app",
        "--entrypoint=/usr/bin/timeout",
        "-i",
        metadata["image"],
        "-k",
        "3",
        str(SECONDS + 10),
        PYTHON,
        "-IBS",
        "-c",
        bootstrap.decode(),
    ]
    request = {
        "pins": metadata["pins"],
        "command": command,
        "seconds": SECONDS,
        "cpus": cpus,
        "pids": pids,
        "files": {k: base64.b64encode(v).decode() for k, v in files.items()},
    }
    process = subprocess.run(
        argv,
        input=json.dumps(request).encode(),
        stdout=subprocess.PIPE,
        timeout=SECONDS + 35,
    )
    if process.returncode:
        raise RuntimeError(f"Verifier bootstrap failed (exit {process.returncode})")
    row = json.loads(process.stdout)
    row.update(
        kind="paired" if paired else "upstream",
        command=command[:3] if paired else command,
        transcript_sha256=digest(row["transcript"].encode()),
    )
    return row


def collect(args):
    prepared = prepare(
        args.task,
        args.artifact,
        args.sha256,
        args.verifier_image,
        args.reference,
        args.regrades,
    )
    with args.output.open("x") as stream:
        print(json.dumps(prepared[0]), file=stream, flush=True)
        for i in range(args.regrades + 1):
            row = run(*prepared, paired=i == 0)
            print(json.dumps(row), file=stream, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(required=True, dest="mode")
    launch = modes.add_parser(
        "collect",
        help="Run one paired diagnostic and optional unchanged upstream pytest repetitions",
    )
    launch.add_argument("task", choices=TASKS)
    launch.add_argument("artifact", type=Path)
    launch.add_argument(
        "--sha256",
        required=True,
        help="Expected artifact digest from a trusted receipt",
    )
    launch.add_argument(
        "--reference",
        type=Path,
        help="Transferred model_ref.xml (default: sibling of model.xml)",
    )
    launch.add_argument(
        "--verifier-image",
        help="Trusted local sha256: verifier image ID for a different build",
    )
    launch.add_argument("--regrades", type=int, default=0, metavar="N")
    launch.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New JSONL receipt, created before execution",
    )
    modes.add_parser(
        "report", help="Read an existing receipt without Docker"
    ).add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "collect":
            if not 0 <= args.regrades <= 20:
                parser.error("Choose 0 to 20 upstream regrades")
            collect(args)
        with args.output.open() as stream:
            report = summarize(stream)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (
        KeyError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as exc:
        parser.error(f"Replay incomplete: {exc}")


if __name__ == "__main__":
    main()
