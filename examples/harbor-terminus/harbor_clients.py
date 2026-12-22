"""Networkless DSPy and OpenCode comparisons for prepared Harbor tasks."""

import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

from clients.relay import VERSIONS, Relay, complete, payload, save
from harbor_worker import EXAMPLE, Worker
from worker_profile import default_call_limit, model_name


def warm_client(root, task, name, runner, profile, seed, origin):
    # Only the first scripted request, before the canned response or probe.
    first = root / "client-prompts" / task / (runner + ".json")
    body = payload(json.loads(first.read_bytes()), runner, profile, seed)
    dest = root / "warm" / name
    dest.mkdir(parents=True)
    complete(origin, body | {"max_tokens": 1}, dest, "001", 90)


def create(image, seconds):
    if not re.fullmatch("sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected pinned client image ID")
    return subprocess.check_output(
        [
            "docker",
            "create",
            "-i",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--tmpfs=/tmp:exec,nosuid,nodev,size=512m",
            "--memory=3g",
            "--memory-swap=3g",
            "--cpus=2",
            "--pids-limit=128",
            "--user=65534:65534",
            "--log-driver=none",
            image,
            "timeout",
            "-k",
            "5",
            str(int(seconds) + 15),
            "python",
            "-IBuc",
            (EXAMPLE / "clients/guest.py").read_text(),
        ],
        text=True,
        timeout=30,
    ).strip()


async def log_client(stream, path):
    remaining = 16 * 1024 * 1024
    with path.open("xb") as log:
        while part := await stream.read(65536):
            if remaining > 0:
                log.write(part[:remaining])
                remaining -= len(part)


async def serve(proc, relay, instruction):
    async def send(data):
        proc.stdin.write(json.dumps(data).encode() + b"\n")
        await proc.stdin.drain()

    await send(
        [relay.agent.client, model_name(relay.agent.worker_profile), instruction]
    )
    while line := await proc.stdout.readline():
        kind, data = json.loads(line)
        if kind == "end":
            await send(None)
            proc.stdin.close()
            if await proc.stdout.read(1) or await proc.wait():
                raise RuntimeError("Unclean client exit")
            relay.finish(data)
            return
        if kind not in ("chat", "shell"):
            raise ValueError("Unknown client operation")
        reply = await asyncio.to_thread(
            relay.chat if kind == "chat" else relay.shell, data
        )
        await send(reply)
    raise RuntimeError("Missing client ending. Inspect client.log")


class Client(Worker):
    def __init__(
        self,
        *args,
        client,
        context_capacity_tokens,
        request_limit,
        tool_limit,
        **kwargs,
    ):
        self.request_limit = request_limit
        self.tool_limit = tool_limit
        if context_capacity_tokens != 32768:
            raise ValueError("Unexpected context capacity")
        self.client = client
        super().__init__(*args, **kwargs)
        if (
            request_limit != default_call_limit(self.budget_seconds)
            or tool_limit != 256
        ):
            raise ValueError("Unexpected client limits")

    @staticmethod
    def name():
        return "harness-lab-client"

    def version(self):
        return VERSIONS[self.client]

    async def run(self, instruction, environment, context):
        relay = Relay(self, self.task_container(environment), instruction)
        image = json.loads(
            (Path(os.environ["HARBOR_SMOKE_ROOT"]) / "client-image.json").read_bytes()
        )["image"]
        cid = create(image, self.budget_seconds)
        proc = logger = None
        boundary = dict(image=image, client=self.client, container=cid, removed=False)
        try:
            save(relay.dest / "boundary.json", boundary)
            info = json.loads(subprocess.check_output(["docker", "inspect", cid]))[0]
            if (
                info["Image"] != image
                or info["Mounts"]
                or info["HostConfig"]["NetworkMode"] != "none"
            ):
                raise RuntimeError("Unexpected client boundary")
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "start",
                "-ai",
                cid,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=2 * 1024 * 1024,
            )
            logger = asyncio.create_task(
                log_client(proc.stderr, relay.dest / "client.log")
            )
            await serve(proc, relay, instruction)
        finally:
            context.n_input_tokens = relay.inputs
            context.n_output_tokens = relay.outputs
            subprocess.run(
                ["docker", "rm", "-f", cid], check=True, capture_output=True, timeout=30
            )
            if subprocess.check_output(
                ["docker", "ps", "-aq", "--filter", "id=" + cid], timeout=10
            ).strip():
                raise RuntimeError("Client container survived cleanup")
            save(relay.dest / "boundary.json", boundary | {"removed": True})
            if proc and proc.returncode is None:
                while await proc.stdout.read(65536):
                    pass
                await proc.wait()
            if logger:
                await logger
