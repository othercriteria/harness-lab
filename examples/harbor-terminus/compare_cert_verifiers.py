"""Rehearse shared and separate Harbor verification using only the reference and nop."""

import argparse
import asyncio
import json
import shutil
import subprocess
import tomllib
from pathlib import Path
from uuid import uuid4

from harbor.models.trial.config import TrialConfig
from harbor.trial.hooks import TrialEvent
from harbor.trial.trial import Trial
from prepare import TASKS, offline_verifier
from setup_tasks import fetch

TASK = "openssl-selfsigned-cert"
CHECKER = "/app/check_cert.py"
# Run inside the verifier, immediately before the unchanged pytest invocation.
PROBE = """{
    test ! -f /tmp/lab-phase-marker || echo marker
    test ! -f /app/check_cert.py || echo checker
    if test -f /app/ssl/server.key; then stat -c 'key-mode=%a' /app/ssl/server.key; fi
} > /logs/verifier/state.txt
"""


def common_image(build, prepared, output):
    images = json.loads((build / "images.json").read_bytes())
    agent = prepared["environment"]["docker_image"]
    verifier = prepared["verifier"]["environment"]["docker_image"]
    for role, tag in (("agent", agent), ("verifier", verifier)):
        info = subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", tag], text=True
        )
        if info.strip() != images[role]:
            raise ValueError(f"Image differs from preparation: {role}")
    tag = f"harness085/cert-modes:{uuid4().hex}"
    dockerfile = f"FROM {verifier} AS deps\nFROM {agent}\nCOPY --from=deps /usr/local /usr/local\nRUN ldconfig && test ! -e /tests\n"
    subprocess.run(
        ["docker", "build", "--network=none", "-t", tag, "-"],
        input=dockerfile,
        text=True,
        check=True,
    )
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", tag], text=True
    ).strip()
    (output / "image.json").write_text(
        json.dumps({"tag": tag, "id": image_id, "inputs": images}, indent=2) + "\n"
    )
    return tag


async def rehearse(source, output, image, mode, agent, omit_checker):
    case = f"{mode}-{agent}" + ("-omit-checker" if omit_checker else "")
    task = output / "packages" / case / TASK
    shutil.copytree(source, task)
    manifest = task / "task.toml"
    original = manifest.read_text()
    fields = tomllib.loads(original)
    if fields["artifacts"] or "environment" in fields["verifier"]:
        raise ValueError("Expected the pinned legacy manifest")
    config = original.replace(fields["environment"]["docker_image"], image).replace(
        "allow_internet = true", "allow_internet = false"
    )
    if mode == "separate":
        config = config.replace(
            "[verifier]\n", '[verifier]\nenvironment_mode = "separate"\n'
        )
    fields["environment"].update(docker_image=image, allow_internet=False)
    if mode == "separate":
        fields["verifier"]["environment_mode"] = "separate"
    if tomllib.loads(config) != fields:
        raise ValueError("CPU manifest differs from the intended offline configuration")
    manifest.write_text(config)
    wrapper = task / "tests/test.sh"
    wrapper.write_text(
        offline_verifier(wrapper.read_text()).replace(
            "#!/bin/bash\n", "#!/bin/bash\n" + PROBE, 1
        )
    )

    artifacts = TASKS[TASK]["artifacts"]
    if omit_checker:
        artifacts = [path for path in artifacts if path != CHECKER]
    trial = await Trial.create(
        TrialConfig.model_validate(
            {
                "task": {"path": str(task)},
                "artifacts": artifacts,
                "agent": {"name": agent},
                "environment": {"type": "docker", "kwargs": {"auto_mounting": False}},
                "trial_name": case,
                "trials_dir": str(output / "trials"),
            }
        )
    )

    async def mark_agent_environment(event):
        check = await trial.agent_environment.exec(
            command="test ! -e /tests && touch /tmp/lab-phase-marker"
        )
        if check.return_code:
            raise RuntimeError(
                "CPU control requires tests absent during the agent phase"
            )

    trial.add_hook(TrialEvent.AGENT_START, mark_agent_environment)
    result = await trial.run()
    if result.exception_info:
        raise RuntimeError(f"Inspect {case}: {result.exception_info.exception_type}")
    verifier = output / "trials" / case / "verifier"
    state = set((verifier / "state.txt").read_text().splitlines())
    checks = json.loads((verifier / "ctrf.json").read_bytes())["results"]["summary"]
    checker_visible = agent == "oracle" and (mode == "shared" or not omit_checker)
    expected = (
        ({"marker"} if mode == "shared" else set())
        | ({"checker"} if checker_visible else set())
        | ({"key-mode=600"} if agent == "oracle" else set())
    )
    reward = result.verifier_result.rewards["reward"]
    passed = 6 if checker_visible else 5 if agent == "oracle" else 0
    if (
        state != expected
        or reward != int(checker_visible)
        or (checks["passed"], checks["tests"]) != (passed, 6)
    ):
        raise ValueError(f"Inspect {case}: {state=}, {reward=}, {checks=}")
    print(
        f"{case}: {passed}/6, reward {reward:g}, verifier state {sorted(state)}",
        flush=True,
    )


async def main(root, output):
    root, output = root.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    prepared = tomllib.loads((root / "prepared" / TASK / "task.toml").read_text())
    source = (await fetch(root, [TASK]))[TASK]
    image = common_image(root / "build" / TASK, prepared, output)
    for agent, omit_checker, modes in (
        ("oracle", False, ("shared", "separate")),
        ("nop", False, ("separate", "shared")),
        ("oracle", True, ("shared", "separate")),
    ):
        for mode in modes:
            await rehearse(source, output, image, mode, agent, omit_checker)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="Prepared openssl-selfsigned-cert experiment"
    )
    parser.add_argument(
        "output", type=Path, help="Fresh bulk directory for the controls"
    )
    args = parser.parse_args()
    asyncio.run(main(args.root, args.output))
