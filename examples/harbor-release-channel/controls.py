"""Run reference and negative controls with the pinned Harbor release and its Docker backend."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from harbor.agents.nop import NopAgent
from harbor.environments.docker.docker import DockerEnvironment
from harbor.models.trial.config import TrialConfig
from harbor.trial.trial import Trial

HERE = Path(__file__).resolve().parent
MUTANT = "28e3e9c5688d27d2fa52941f772d0f8820b2a8918daf9ecfaa340b4970092ecc"


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ObserveDocker(DockerEnvironment):
    """Inspect each real Docker service after its normal Harbor startup."""

    async def start(self, force_build):
        await super().start(force_build)
        role = "verifier" if "__verifier__" in self.session_id else "agent"
        cid = subprocess.check_output(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                f"label=com.docker.compose.project={self.session_id}",
                "--filter",
                "label=com.docker.compose.service=main",
            ],
            text=True,
        ).strip()
        (data,) = json.loads(subprocess.check_output(["docker", "inspect", cid]))
        config = data["HostConfig"]
        check = "test ! -e /solution && test ! -e /var/run/docker.sock"
        if role == "agent":
            check += " && test ! -e /tests && test -f /workspace/current-release.cjs && test -f /workspace/tests/public.cjs"
        else:
            check += " && test -f /tests/test.sh && test -f /tests/cases.json && test ! -e /workspace"
        inspected = await self.exec(command=check)
        evidence = {
            "container": data["Id"],
            "image": data["Image"],
            "project": self.session_id,
            "network": config["NetworkMode"],
            "mounts": data["Mounts"],
            "privileged": config["Privileged"],
            "memory_bytes": config["Memory"],
            "cpu_quota": config["CpuQuota"],
            "nano_cpus": config["NanoCpus"],
            "pids_limit": config["PidsLimit"],
            "init": config["Init"],
            "entry_boundary_check": inspected.return_code,
        }
        write(
            Path(os.environ["RELEASE_CONTROL_CAPTURE"]) / f"{role}-boundary.json",
            evidence,
        )
        if (
            inspected.return_code
            or config["NetworkMode"] != "none"
            or config["Privileged"]
            or data["Mounts"]
        ):
            raise RuntimeError(f"{role} did not satisfy the offline container boundary")


class FixtureAgent(NopAgent):
    """Transfer the sealed control file to a genuine agent environment."""

    def __init__(self, *args, fixture, extra=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fixture = Path(fixture)
        self.extra = extra

    async def run(self, instruction, environment, context):
        await environment.upload_file(self.fixture, "/workspace/current-release.cjs")
        if self.extra:
            outcome = await environment.exec(command="touch /workspace/extra.txt")
            if outcome.return_code:
                raise RuntimeError("Could not create the extra scope-control file")


def mutant(task, out):
    panel = read(HERE.parent / "checking-release-verifier" / "panel.json")
    (entry,) = [item for item in panel if item["id"] == "record-annotation"]
    source = (task / "solution/reference/current-release.cjs").read_text()
    for edit in entry["edits"]:
        if source.count(edit["find"]) != 1:
            raise ValueError("Sealed edit differs from the current source")
        source = source.replace(edit["find"], edit["replace"])
    candidate = out / "record-annotation.cjs"
    candidate.write_text(source)
    if digest(candidate) != MUTANT or entry["candidate_sha256"] != MUTANT:
        raise ValueError("Mutation control differs from its original seal")
    return candidate


def validate_checks(label, checks):
    if label == "extra-file":
        if checks["transport"] is not None or any(
            v is not None for v in checks["checks"].values()
        ):
            raise ValueError("The out-of-scope tree reached candidate execution")
        return
    baseline_name = {
        "oracle": "reference",
        "nop": "starter",
        "record-annotation": "record-annotation",
    }[label]
    baseline = read(HERE.parents[1] / "results/release-channel-sensitivity-001.json")[
        "matrix"
    ][baseline_name]["v2"]
    failed = [name for name, passed in checks["checks"].items() if not passed]
    transport = checks["transport"]
    if (
        failed != baseline["failed_cases"]
        or not transport
        or transport["exit_code"] != 0
        or transport["output_limit"]
    ):
        raise ValueError(f"{label} differs from the frozen canonical observations")


async def control(task, root, label, agent, expected):
    capture = root / (label + "-evidence")
    capture.mkdir()
    os.environ["RELEASE_CONTROL_CAPTURE"] = str(capture)
    name = "release-" + label + "-" + root.name
    config = TrialConfig.model_validate(
        {
            "trial_name": name,
            "trials_dir": str(root / "trials"),
            "task": {"path": str(task)},
            "agent": agent,
            "environment": {
                "type": "docker",
                "import_path": "controls:ObserveDocker",
                "kwargs": {"auto_mounting": False},
            },
        }
    )
    start = time.monotonic()
    trial = await Trial.create(config)
    result = await trial.run()
    elapsed = time.monotonic() - start
    trial_dir = root / "trials" / name
    if result.exception_info or result.verifier_result is None:
        raise ValueError(f"{label} failed in Harbor; see {trial_dir / 'result.json'}")
    reward = result.verifier_result.rewards
    checks = read(trial_dir / "verifier/checks.json")
    manifest = read(trial_dir / "artifacts/manifest.json")
    workspace = trial_dir / "artifacts/workspace"
    source = (
        {
            "oracle": task / "solution/reference/current-release.cjs",
            "nop": task / "environment/public/current-release.cjs",
            "record-annotation": root / "record-annotation.cjs",
            "extra-file": task / "solution/reference/current-release.cjs",
        }
    )[label]
    received = digest(workspace / "current-release.cjs")
    if reward != {"reward": expected} or received != digest(source):
        raise ValueError(f"Unexpected {label} reward or transferred source")
    if (workspace / "extra.txt").exists() != (label == "extra-file"):
        raise ValueError(f"Unexpected {label} extra-file transfer")
    if (
        checks["allowed_paths_only"] != (label != "extra-file")
        or len(checks["checks"]) != 13
    ):
        raise ValueError(f"Unexpected {label} scope or canonical case count")
    validate_checks(label, checks)
    boundaries = {
        role: read(capture / (role + "-boundary.json"))
        for role in ("agent", "verifier")
    }
    if boundaries["agent"]["container"] == boundaries["verifier"]["container"]:
        raise ValueError("Verifier reused the agent container")
    for boundary in boundaries.values():
        left = subprocess.check_output(
            [
                "docker",
                "ps",
                "-aq",
                "--filter",
                f"label=com.docker.compose.project={boundary['project']}",
            ],
            text=True,
        ).strip()
        if left:
            raise ValueError(f"Harbor left containers from {boundary['project']}")
    phases = {}
    for key in ("environment_setup", "agent_setup", "agent_execution", "verifier"):
        phase = getattr(result, key, None)
        if phase is not None and phase.started_at and phase.finished_at:
            phases[key] = (phase.finished_at - phase.started_at).total_seconds()
    row = {
        "label": label,
        "trial": name,
        "reward": reward,
        "checks": checks,
        "artifact_sha256": received,
        "artifact_manifest": manifest,
        "whole_seconds": elapsed,
        "phase_seconds": phases,
        "boundaries": boundaries,
        "post_trial_containers": 0,
        "result_sha256": digest(trial_dir / "result.json"),
    }
    write(capture / "receipt.json", row)
    print(label, reward, round(elapsed, 2), flush=True)
    return row


async def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package", type=Path)
    ap.add_argument("output", type=Path, help="New directory for Harbor results")
    args = ap.parse_args()
    task, root = args.package.resolve(), args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    bad = mutant(task, root)
    scenarios = [
        ("oracle", {"name": "oracle"}, 1),
        ("nop", {"name": "nop"}, 0),
        (
            "record-annotation",
            {"import_path": "controls:FixtureAgent", "kwargs": {"fixture": str(bad)}},
            0,
        ),
        (
            "extra-file",
            {
                "import_path": "controls:FixtureAgent",
                "kwargs": {
                    "fixture": str(task / "solution/reference/current-release.cjs"),
                    "extra": True,
                },
            },
            0,
        ),
    ]
    rows = []
    for label, agent, expected in scenarios:
        rows.append(await control(task, root, label, agent, expected))
    write(root / "controls.json", rows)


if __name__ == "__main__":
    asyncio.run(main())
