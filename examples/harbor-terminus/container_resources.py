"""Read-only host evidence for local Docker on Linux with cgroup v2."""

import json
import subprocess
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
LIMITS = ("cpu.max", "memory.max", "memory.swap.max", "pids.max")


class VerifierResourceExhausted(RuntimeError):
    """A kernel resource denial makes the upstream reward inconclusive."""


def group(pid):
    line = next(
        row
        for row in Path(f"/proc/{pid}/cgroup").read_text().splitlines()
        if row.startswith("0::/")
    )
    path = CGROUP / line[4:]
    if ".." in path.parts or not path.is_relative_to(CGROUP):
        raise ValueError("Expected a local cgroup v2 path")
    return path


def counters(path):
    # Count hard denials. CPU throttling or successful memory reclaim alone
    # does not invalidate a score.
    result = {}
    for key in ("memory.events", "pids.events"):
        result[key] = {
            name: int(value)
            for name, value in (
                row.split() for row in (path / key).read_text().splitlines()
            )
        }
    for key in ("memory.peak", "pids.peak"):
        if (path / key).is_file():
            result[key] = int((path / key).read_text())
    return result


def denials(stats):
    memory = stats["memory.events"]
    return [key for key in ("oom", "oom_kill") if memory.get(key)] + (
        ["pids.max"] if stats["pids.events"].get("max") else []
    )


def service_record(info, controller):
    host = info["HostConfig"]
    path = group(info["State"]["Pid"])
    if path == CGROUP:
        raise ValueError("Expected a dedicated Docker cgroup")
    limits = {}
    current = path
    while current != CGROUP:
        limits[str(current.relative_to(CGROUP))] = {
            k: (current / k).read_text().strip()
            for k in LIMITS
            if (current / k).exists()
        }
        current = current.parent
    return {
        "service": info["Config"]["Labels"]["com.docker.compose.service"],
        "id": info["Id"],
        "image": info["Image"],
        "docker": {
            key: host.get(key)
            for key in (
                "Init",
                "NanoCpus",
                "CpuPeriod",
                "CpuQuota",
                "CpusetCpus",
                "Memory",
                "MemorySwap",
                "PidsLimit",
            )
        },
        "under_controller_cgroup": path.is_relative_to(controller),
        "cgroup": str(path.relative_to(CGROUP)),
        "limits": limits,
        "start": counters(path),
    }


def check_agent_pids(main, pids):
    effective = main["limits"][main["cgroup"]].get("pids.max")
    if main["docker"]["PidsLimit"] != pids or effective != str(pids):
        raise RuntimeError(f"Expected {pids} agent PID slots, got {effective}")


def check_limits(main, cpus, gib, pids):
    limits = main["limits"][main["cgroup"]]
    quota, period = limits["cpu.max"].split()
    if (
        quota == "max"
        or int(quota) != cpus * int(period)
        or limits["memory.max"] != str(gib << 30)
        or limits["memory.swap.max"] != "0"
        or limits["pids.max"] != str(pids)
    ):
        raise RuntimeError(f"Unexpected verifier cgroup limits: {limits}")


def project_ids(project):
    return subprocess.check_output(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            f"label=com.docker.compose.project={project}",
        ],
        text=True,
        timeout=10,
    ).split()


class Resources:
    def __init__(self, directory, project, role):
        self.path = directory / f"{role}-resources.json"
        controller = group("self")
        ids = project_ids(project)
        if not ids:
            raise RuntimeError(f"No containers for {project}")
        services = [
            service_record(info, controller)
            for info in json.loads(
                subprocess.check_output(["docker", "inspect", *ids], timeout=10)
            )
        ]
        self.data = {
            "project": project,
            "controller": str(controller.relative_to(CGROUP)),
            "services": services,
        }
        self.save()
        (self.main,) = [s for s in services if s["service"] == "main"]

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2) + "\n")

    def finish(self):
        failures = {}
        for service in self.data["services"]:
            try:
                stats = counters(CGROUP / service["cgroup"])
            except FileNotFoundError:
                failures[service["service"]] = ["cgroup disappeared"]
                continue
            service["end"] = stats
            if evidence := denials(stats):
                failures[service["service"]] = evidence
        self.data["failures"] = failures
        self.save()
        return failures
