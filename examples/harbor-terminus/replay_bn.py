"""Replay a completed bn-fit-modify success in four separate local CPU verifiers."""

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path

from harness_lab.delegation.artifacts import read_file

from . import bn_controls as controls

TASK = "bn-fit-modify"
DISCOVERY = Path(__file__).resolve().parents[2] / "results/harbor-discovery-357.json"
# Offline pytest launcher from the preparation, distinct from upstream's online wrapper.
WRAPPER = "5f885ba19f71658368d62f1483323282229eed14419d56610f58fc68f1a63285"


def load_trial(trial, image, discovery):
    task = discovery["tasks"][TASK]
    result_bytes = read_file(trial, "result.json")
    result = json.loads(result_bytes)
    paths = [f"/app/{name}" for name in controls.FILES]
    if (
        result["trial_name"] != trial.name
        or result["task_name"] != "terminal-bench/" + TASK
        or not result["finished_at"]
        or result["exception_info"] is not None
        or result["reward_valid"] is not True
        or result["verifier_result"]["rewards"]["reward"] != 1
        or result["verifier_environment_mode"] != "separate"
        or sorted(result["config"]["artifacts"]) != sorted(paths)
    ):
        raise ValueError(
            "Expected a completed, successful bn-fit-modify trial with separate verification"
        )

    binding = json.loads(read_file(trial, "image-binding.json"))["images"]
    recorded = json.loads(read_file(trial, "verifier-resources.json"))["services"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image) or (
        binding["verifier"] != image
        or [s["image"] for s in recorded if s["service"] == "main"] != [image]
    ):
        raise ValueError("Verifier image differs from trial or trusted local image ID")

    manifest = json.loads(read_file(trial, "artifacts/manifest.json"))
    transfers = [entry for entry in manifest if entry["type"] == "file"]
    if sorted(entry["source"] for entry in transfers) != sorted(paths) or any(
        entry["status"] != "ok" or entry["destination"] != "artifacts" + entry["source"]
        for entry in transfers
    ):
        raise ValueError("Expected three successful CSV transfers")
    files = {
        name: read_file(trial, "artifacts/app/" + name, limit=2_000_000)
        for name in controls.FILES
    }
    hashes = {name: controls.sha(data) for name, data in files.items()}
    receipt = next(
        (r for r in discovery["attempts"] if r["trial"] == trial.name),
        task["controls"].get(trial.name),
    )
    if receipt is not None and (
        controls.sha(result_bytes) != receipt["result_sha256"]
        or result["task_checksum"] != task["task_checksum"]
        or binding != task["images"]
    ):
        raise ValueError("Trial differs from the published result")
    if receipt and "artifacts" in receipt:
        if hashes != {k: v["sha256"] for k, v in receipt["artifacts"].items()}:
            raise ValueError("Transferred CSV differs from the published result")
        provenance = "matched published artifact hashes"
    else:
        provenance = "measured at replay only"
    return files, {
        "trial": trial.name,
        "task_checksum": result["task_checksum"],
        "result_sha256": controls.sha(result_bytes),
        "matched_published_result": receipt is not None,
        "source_sha256": hashes,
        "artifact_binding": provenance,
        "verifier_image": image,
    }


def run_case(image, script, pins, files, case):
    # No host mounts, shell interpolation, mutable tags or implicit image pulls.
    # The inner timeout terminates the process even if the Docker client goes away.
    argv = [
        "docker",
        "run",
        "--rm",
        "--init",
        "--pull=never",
        "--network=none",
        "--cpus=2",
        "--memory=4g",
        "--memory-swap=4g",
        "--pids-limit=256",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--ulimit=fsize=100000000",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
        "-e",
        "OMP_NUM_THREADS=1",
        "-e",
        "PIP_NO_INDEX=1",
        "-e",
        "PIP_DISABLE_PIP_VERSION_CHECK=1",
        "--entrypoint=/usr/bin/timeout",
        "-i",
        image,
        "-k",
        "5",
        "90",
        "/usr/local/bin/python3.13",
        "-IB",
        "-c",
        script,
    ]
    request = {
        "case": case,
        "pins": pins,
        "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()},
    }
    process = subprocess.run(
        argv, input=json.dumps(request).encode(), stdout=subprocess.PIPE, timeout=120
    )
    if process.returncode:
        raise RuntimeError(f"{case} verifier exited {process.returncode}")
    return json.loads(process.stdout)


def replay(trial, image=None):
    discovery = json.loads(DISCOVERY.read_bytes())
    task = discovery["tasks"][TASK]
    if image is None:
        image = task["images"]["verifier"]
    files, source = load_trial(trial, image, discovery)
    pins = {
        "/app/" + controls.INPUT: task["blind_public"]["public/" + controls.INPUT],
        "/tests/test_outputs.py": task["prepared_sha256"]["tests/test_outputs.py"],
        "/tests/test.sh": WRAPPER,
    }
    script = Path(controls.__file__).read_bytes()
    record = dict(
        source,
        verifier_pins=pins,
        controls_sha256=controls.sha(script),
        replay_sha256=controls.sha(Path(__file__).read_bytes()),
        cases={},
    )
    for case in controls.CASES:
        record["cases"][case] = run_case(image, script.decode(), pins, files, case)
    if load_trial(trial, image, discovery) != (files, source):
        raise ValueError("Source trial changed during replay")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path, help="Completed Harbor trial directory")
    parser.add_argument(
        "--verifier-image",
        help="Trusted local sha256: ID for a fresh preparation (default: original discovery image)",
    )
    args = parser.parse_args()
    try:
        report = replay(args.trial, args.verifier_image)
    except (
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as error:
        parser.error(f"Replay incomplete: {error}")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
