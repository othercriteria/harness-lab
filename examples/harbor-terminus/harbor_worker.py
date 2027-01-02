"""Harbor external agent entry point. Only the selected public helper files enter the container."""

import asyncio
import json
import subprocess
from pathlib import Path

import control_probe
from container_resources import (
    Resources,
    VerifierResourceExhausted,
    check_agent_pids,
    check_limits,
)
from harbor.agents.base import BaseAgent
from harbor.environments.docker.docker import DockerEnvironment
from harbor.verifier.verifier import Verifier
from prepare import (
    AGENT_PIDS,
    BOUNDED_AGENT,
    BOUNDED_VERIFIER,
    CONTAINER_TOOL_MODULES,
    CONTROL_FILE,
    SERVICE_INIT,
    VERIFIER_CPUS,
    VERIFIER_GIB,
    VERIFIER_PIDS,
    WORKDIR,
)
from worker_profile import QWEN_PROFILE, budget_arguments, loop_flags, starter_flags

EXAMPLE = Path(__file__).resolve().parent
LAB = EXAMPLE.parents[1]


# Only for the pinned Ubuntu WordNet image, before any untrusted action.
# Neither the normal uid nor the job uid can replace the copied inputs.
STARTER_SETUP = """
root=/opt/starter-root
mkdir -m 700 "$root"
cp -a /usr /bin /lib /lib64 "$root/"
mkdir "$root/app" "$root/tmp"
cp /app/my-sql-query.sql /app/oewn.sqlite "$root/app/"
chmod 444 "$root/app/"*
ln -s /app "$root/workspace"
mkdir "$root/tmp/worker-home"
chown 10002:10002 "$root/tmp" "$root/tmp/worker-home"
chgrp 10002 "$root"
chmod 710 "$root"
chmod 700 "$root/tmp"
test ! -e /starter.stdout
"""


class Worker(BaseAgent):
    def __init__(
        self,
        *args,
        task_key,
        endpoint,
        budget_seconds=600,
        control=False,
        worker_profile=QWEN_PROFILE,
        seed=19550,
        worker_total_tokens=None,
        worker_request_limit=None,
        worker_tool_limit=None,
        starter_bash="off",
        reasoning_loop=None,
        preloop_recovery=None,
        paragraph_copies=None,
        pi_reasoning_tokens=None,
        **kwargs,
    ):
        self.task_key = task_key
        self.endpoint = endpoint
        self.budget_seconds = budget_seconds
        self.control = control
        self.worker_profile = worker_profile
        self.seed = seed
        self.worker_total_tokens = worker_total_tokens
        self.worker_request_limit = worker_request_limit
        self.worker_tool_limit = worker_tool_limit
        self.starter = starter_flags(starter_bash, task_key, "worker")
        self.preloop_recovery = preloop_recovery
        self.paragraph_copies = paragraph_copies
        self.reasoning_loop = reasoning_loop
        self.pi_reasoning_tokens = pi_reasoning_tokens
        super().__init__(*args, **kwargs)

    @staticmethod
    def name():
        return "harness-lab-worker"

    def version(self):
        return "1"

    async def setup(self, environment):
        cwd = WORKDIR[self.task_key]
        tool_dir = "/opt/harness-worker"
        # The C4 sample is readable input. Recursive chown would copy every
        # shard into the writable container layer before the first request.
        recursive = "" if self.task_key == "reshard-c4-data" else "-R "
        # The committed upstream fixture uses the image's Git identity. Give the unprivileged
        # task account that same task-local identity, without forwarding the operator's Git config.
        command = f"""set -eu
test ! -e /tests
test ! -e /solution
test "$(pwd -P)" = "{cwd}"
command -v setpriv >/dev/null
mkdir -p {tool_dir}/harness_lab/tools /checks /tmp/worker-home
mkdir -m 755 /drafts
if test "{cwd}" != /workspace; then
    test ! -e /workspace
    test ! -L /workspace
    ln -sT "{cwd}" /workspace
fi
if test -f /root/.gitconfig; then cp /root/.gitconfig /tmp/worker-home/.gitconfig; fi
chown {recursive}10001:10001 "{cwd}"
chown -R 10001:10001 /tmp/worker-home
"""
        # Only the trusted setup can mark a verified container. Native and
        # historical environments keep the per-user fallback.
        command += f"test ! -e {tool_dir}/bounded-pids\n"
        if getattr(environment, "bounded_agent_pids", False):
            command += f"touch {tool_dir}/bounded-pids\n"
        if self.starter:
            command += STARTER_SETUP
        check = await environment.exec(command=command)
        if check.return_code:
            raise RuntimeError("Worker task setup failed: " + str(check.stderr))
        await environment.upload_file(
            EXAMPLE / "container_tool.py", f"{tool_dir}/container_tool.py"
        )
        await environment.upload_file(
            LAB / "harness_lab/runtime/sandbox_worker.py",
            f"{tool_dir}/sandbox_worker.py",
        )
        # Ship only the package sources used by the container-side tools.
        for name in CONTAINER_TOOL_MODULES:
            await environment.upload_file(
                LAB / "harness_lab" / name, f"{tool_dir}/harness_lab/{name}"
            )

    def task_container(self, environment):
        cid = subprocess.check_output(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                "label=com.docker.compose.project=" + environment.session_id,
                "--filter",
                "label=com.docker.compose.service=main",
            ],
            text=True,
        ).strip()
        if not cid or "\n" in cid:
            raise RuntimeError("Expected one task container")
        info = json.loads(subprocess.check_output(["docker", "inspect", cid]))[0]
        if (
            info["HostConfig"]["PidMode"] not in (None, "", "private")
            or info["Mounts"]
            or info["HostConfig"]["Privileged"]
        ):
            raise RuntimeError("Unexpected task container isolation")
        expected = json.loads(
            (self.logs_dir.parent / "agent-boundary.json").read_text()
        )
        if (
            info["Image"] != expected["image"]
            or info["HostConfig"]["NetworkMode"] != expected["network_mode"]
        ):
            raise RuntimeError("Task boundary changed")
        return cid

    async def run(self, instruction, environment, context):
        cid = self.task_container(environment)
        output = self.logs_dir / "worker"
        with (self.logs_dir / "worker.log").open("wb") as log:
            child = await asyncio.create_subprocess_exec(
                str(LAB / ".venv/bin/python"),
                str(EXAMPLE / "worker_loop.py"),
                "control" if self.control else "model",
                self.task_key,
                self.endpoint,
                cid,
                str(output),
                str(self.budget_seconds),
                self.worker_profile,
                str(self.seed),
                *([str(self.worker_total_tokens)] if self.worker_total_tokens else []),
                *self.starter,
                *budget_arguments(
                    "worker",
                    None,
                    None,
                    self.worker_request_limit,
                    self.worker_tool_limit,
                ),
                *loop_flags(
                    self.reasoning_loop, self.preloop_recovery, self.paragraph_copies
                ),
                stdin=asyncio.subprocess.PIPE,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
            )
            try:
                await child.communicate(instruction.encode())
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
        if child.returncode:
            raise RuntimeError(
                f"Worker exited {child.returncode}; see agent/worker.log"
            )
        outcome = json.loads((output / "outcome.json").read_text())
        context.metadata = outcome
        context.n_input_tokens = outcome["input_tokens"]
        context.n_output_tokens = outcome["output_tokens"]
        # End just the model stage normally so Harbor exports and grades the
        # partial workspace. The outcome remains censored even on reward 1.
        if outcome["exit_status"] == "MaintainerStopped" and not self.control:
            if outcome["maintainer_stop"]["trial"] != self.logs_dir.parent.name:
                raise RuntimeError("Mismatched Maintainer stop")
            return
        if outcome["exit_status"] not in ("Submitted", "Blocked"):
            raise RuntimeError(
                f"Worker stopped: {outcome.get('reason') or outcome['exit_status']}"
            )


class LabDocker(DockerEnvironment):
    """Inspect the pinned single-step projects before any artifact upload."""

    async def start(self, force_build):
        await super().start(force_build)
        role = {"environment": "agent", "tests": "verifier"}[self.environment_dir.name]
        self.resources = Resources(self.trial_paths.trial_dir, self.session_id, role)
        compose = self.environment_dir / "docker-compose.yaml"
        self.bounded_agent_pids = False
        policy = compose.read_bytes() if compose.is_file() else None
        expected = (
            (SERVICE_INIT, BOUNDED_AGENT) if role == "agent" else (BOUNDED_VERIFIER,)
        )
        if policy not in (text.encode() for text in expected):
            return
        if self.resources.main["docker"]["Init"] is not True:
            raise RuntimeError(f"Missing Docker init for {role} keepalive")
        if role == "agent" and policy == BOUNDED_AGENT.encode():
            check_agent_pids(self.resources.main, AGENT_PIDS)
            self.bounded_agent_pids = True
        if role == "verifier":
            check_limits(
                self.resources.main, VERIFIER_CPUS, VERIFIER_GIB, VERIFIER_PIDS
            )

    async def stop(self, delete):
        try:
            if hasattr(self, "resources") and "failures" not in self.resources.data:
                self.resources.finish()
        finally:
            await super().stop(delete)


class LabVerifier(Verifier):
    """Keep raw verifier logs but withhold a score after a hard resource denial."""

    async def verify(self):
        try:
            return await super().verify()
        finally:
            failures = self.environment.resources.finish()
            if any("cgroup disappeared" in v for v in failures.values()):
                raise RuntimeError(f"Lost verifier resource evidence: {failures}")
            if failures:
                raise VerifierResourceExhausted(str(failures))


class ControlVerifier(LabVerifier):
    """Observe the scripted control after the standard artifact transfer, before grading."""

    async def verify(self):
        # The preparation directory is keyed by Lab alias, which may differ
        # from the upstream package name or collide across suites.
        task = self.task.paths.task_dir.name
        probe = control_probe.transfer_command(task, WORKDIR[task], CONTROL_FILE[task])
        result = await self.environment.exec(command=probe)
        (self.trial_paths.trial_dir / "control-transfer.json").write_text(
            json.dumps(
                {"returncode": result.return_code, "output": result.stdout}, indent=2
            )
            + "\n"
        )
        return await super().verify()


class FreshOfflineDocker(LabDocker):
    """Use Harbor's content-addressed builder and original service_healthy gate."""

    def _egress_control_sidecar_dockerfile_path(self):
        return self._EGRESS_CONTROL_SIDECAR_CONTEXT_PATH / "Dockerfile"

    async def start(self, force_build):
        from offline_sidecar import generated

        if (not self._enable_egress_control or not self.runtime().supports_compose_wait
                or self.network_policy.network_mode.value != "no-network"):
            raise RuntimeError("Expected a health-gated offline Docker sidecar")
        context, overlay, _ = generated(
            DockerEnvironment._EGRESS_CONTROL_SIDECAR_CONTEXT_PATH,
            DockerEnvironment._DOCKER_COMPOSE_EGRESS_CONTROL_PATH,
        )
        self._EGRESS_CONTROL_SIDECAR_CONTEXT_PATH = context
        self._DOCKER_COMPOSE_EGRESS_CONTROL_PATH = overlay
        await super().start(force_build)
