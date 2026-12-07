"""Outer operator controls for a delegated-work session on the Lab workstation."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from harness_lab.delegation import job
from harness_lab.runtime import background, ollama, speech

CONTROLS = {"background": background.CONTROL, "voice": str(speech.CONTROL_PATH)}
VOICE = (speech.TARGET, *speech.UNITS)


def observe():
    states = background.state()
    for unit in VOICE:
        response = speech.systemctl("show", unit)
        if response["returncode"]:
            raise RuntimeError(f"Could not inspect {unit}")
        states[unit] = response["properties"]
    return {unit: [row["ActiveState"], row["SubState"]] for unit, row in states.items()}


def active_groups(states):
    groups = []
    for group, units in (("background", background.UNITS[:3]), ("voice", VOICE)):
        active = {states[unit][0] for unit in units}
        if active == {"active"}:
            groups.append(group)
        elif active != {"inactive"}:
            raise RuntimeError(f"Cannot restore mixed or transitional {group} group")
    if states[background.UNITS[-1]][0] != "inactive":
        raise RuntimeError("Background service is busy")
    return groups


def require_idle(states):
    servers = speech.inspected(["pgrep", "-x", "llama-server"])
    if servers["returncode"] not in (0, 1):
        raise RuntimeError("Could not inspect running inference servers")
    for pid in servers["stdout"].splitlines():
        groups = (Path("/proc") / pid / "cgroup").read_text().splitlines()
        if not any(row.endswith(":/system.slice/ollama.service") for row in groups):
            raise RuntimeError(f"Existing inference server {pid} needs its owner")
    speech.require_idle(
        speech.idle_snapshot(states["docker-kokoro.service"][0] == "active")
    )
    connections = ollama.connections()
    if connections["returncode"] or connections["stdout"].strip():
        raise RuntimeError("Cannot establish Ollama idleness")


def wait_for(check, expected):
    until = time.monotonic() + 60
    while True:
        states = observe()
        if check(states):
            return states
        if time.monotonic() >= until:
            raise RuntimeError(f"Timed out waiting for {expected}: {states}")
        time.sleep(0.5)


def control(group, action):
    subprocess.run([CONTROLS[group], action], check=True, timeout=180)


def restored_states(before, after):
    # A running timer can move between elapsed and waiting during restoration.
    return all(
        after[unit] == value
        or (unit == "weather-emoji.timer" and value[0] == after[unit][0] == "active")
        for unit, value in before.items()
    )


def restore(directory):
    plan = job.read(directory / "restoration-plan.json")
    if plan.get("owner") != "lab-session":
        raise ValueError(
            "Use the original operator's restoration procedure for this session"
        )
    receipt = directory / "restoration-verification.json"
    if receipt.exists():
        return job.read(receipt)
    state_file = directory / "active.json"
    attempted = job.read(state_file)["stop_attempted"] if state_file.exists() else []
    job.atomic(state_file, {"status": "restoring", "stop_attempted": attempted})
    before = plan["before"]
    now = observe()
    require_idle(now)
    for group in reversed(attempted):
        units = VOICE if group == "voice" else background.UNITS[:3]
        if any(now[unit][0] != "active" for unit in units):
            control(group, "start")
    after = wait_for(
        lambda current: restored_states(before, current), "session-entry states"
    )
    result = {"restored": True, "after": after, "session_id": directory.name}
    job.atomic(receipt, result)
    job.atomic(directory / "active.json", {"status": "restored"})
    return result


def preflight():
    for path in sorted(job.SESSIONS.glob("*/restoration-plan.json")):
        directory = path.parent
        if (directory / "restoration-verification.json").exists():
            if (
                job.read(directory / "restoration-verification.json").get("restored")
                is False
            ):
                raise RuntimeError(f"Unverified service restoration: {directory}")
            continue
        state = directory / "active.json"
        # Historical records lacking status cannot authorize a delegated job.
        if job.read(path).get("owner") == "lab-session" or (
            state.exists()
            and job.read(state).get("status") in {"quiet", "gating", "restoring"}
        ):
            raise RuntimeError(
                f"Session still owned or awaiting restoration: {directory}"
            )
    states = observe()
    groups = active_groups(states)
    require_idle(states)
    return states, groups


def operate(action, identifier=None):
    if os.environ.get("BIG_MODELS_GPU_LOCK_FD"):
        raise RuntimeError("Session operations require a fresh outer GPU lease")
    with ollama.gpu_experiment_lock():
        if action == "probe":
            states, groups = preflight()
            return {"entry_states": states, "would_gate": groups}
        job.validate_session_id(identifier)
        directory = job.SESSIONS / identifier
        if directory.is_symlink():
            raise ValueError("Aliased session directory")
        if action == "close":
            return restore(directory)
        before, groups = preflight()
        directory.mkdir(exist_ok=False)
        plan = {
            "owner": "lab-session",
            "before": before,
            "restoration_commands": [[CONTROLS[g], "start"] for g in reversed(groups)],
        }
        job.atomic(directory / "restoration-plan.json", plan)
        state = {"status": "gating", "stop_attempted": []}
        job.atomic(directory / "active.json", state)
        try:
            if observe() != before:
                raise RuntimeError("Service state changed during preflight")
            for group in groups:
                state["stop_attempted"].append(group)
                job.atomic(directory / "active.json", state)
                control(group, "stop")
            wait_for(
                lambda states: all(v[0] == "inactive" for v in states.values()),
                "quiet services",
            )
            job.atomic(directory / "active.json", state | {"status": "quiet"})
        except BaseException:
            restore(directory)
            raise
        return {
            "session_id": identifier,
            "status": "quiet",
            "plan": str(directory / "restoration-plan.json"),
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "probe", help="Check idle services, jobs and GPU lock without gating"
    )
    for name in ("open", "close"):
        actions.add_parser(name).add_argument("session_id")
    args = parser.parse_args(argv)
    result = operate(args.action, getattr(args, "session_id", None))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
