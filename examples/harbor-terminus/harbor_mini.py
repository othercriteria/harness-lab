"""Controller-side mini-SWE-agent with Harbor's trajectory converter."""

import asyncio
import json

from harbor.agents.installed.mini_swe_agent import convert_mini_swe_agent_to_atif
from harbor_worker import EXAMPLE, LAB, Worker
from worker_profile import MINI_VERSION


def command(mode, dest, origin, cid, profile, seed, seconds):
    return [
        str(LAB / ".venv/bin/python"),
        str(EXAMPLE / "mini_loop.py"),
        mode,
        str(dest),
        origin,
        cid,
        profile,
        str(seed),
        str(seconds),
    ]


class ExternalMini(Worker):
    @staticmethod
    def name():
        return "harness-lab-mini"

    def version(self):
        return MINI_VERSION

    def publish(self, native):
        data = json.loads(native.read_bytes())
        # CompactContext nests a model call in the replacement user message.
        # Project it for Harbor's converter without changing the native trace.
        messages = []
        skipped = {
            item["before"]: item for item in data["info"].get("skipped_summaries", [])
        }
        for index, message in enumerate(data["messages"]):
            if index in skipped:
                attempt = skipped[index]
                messages.extend([attempt["request"], attempt["response"]])
            summary = (message.get("extra") or {}).get("compaction")
            if summary:
                messages.extend([summary["request"], summary["response"]])
            messages.append(message)
        data["messages"] = messages
        trajectory = convert_mini_swe_agent_to_atif(data, self.logs_dir.parent.name)
        # Harbor assumes all visible assistant prose is reasoning. Our local
        # endpoint returns separate fields. Keep both without duplicating prose.
        replies = (m for m in data["messages"] if m.get("role") == "assistant")
        for step in trajectory.steps:
            if step.source == "agent":
                reply = next(replies)
                # query_text keeps the raw summary reasoning under extra.
                raw = (reply.get("extra") or {}).get("response") or {}
                choices = raw.get("choices") if isinstance(raw, dict) else None
                raw_message = choices[0]["message"] if choices else {}
                step.reasoning_content = (
                    reply.get("reasoning_content")
                    or raw_message.get("reasoning_content")
                    or None
                )
        tmp = self.logs_dir / "trajectory.tmp"
        tmp.write_text(json.dumps(trajectory.to_json_dict()))
        tmp.replace(self.logs_dir / "trajectory.json")

    async def run(self, instruction, environment, context):
        cid = self.task_container(environment)
        dest = self.logs_dir / "mini"
        native = dest / "native.json"
        args = command(
            "control" if self.control else "model",
            dest,
            self.endpoint,
            cid,
            self.worker_profile,
            self.seed,
            self.budget_seconds,
        )
        with (self.logs_dir / "mini-runner.log").open("wb") as log:
            child = await asyncio.create_subprocess_exec(
                *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
            )
            work = asyncio.create_task(child.communicate(instruction.encode()))
            stamp = None
            try:
                while not work.done():
                    await asyncio.wait([work], timeout=2)
                    if native.exists() and native.stat().st_mtime_ns != stamp:
                        stamp = native.stat().st_mtime_ns
                        self.publish(native)
                await work
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
                if native.exists():
                    self.publish(native)
        if child.returncode:
            raise RuntimeError(
                f"mini exited {child.returncode}; see agent/mini-runner.log"
            )
        result = json.loads((dest / "outcome.json").read_bytes())
        context.n_input_tokens = result["input_tokens"]
        context.n_output_tokens = result["output_tokens"]
        if result["exit_status"] != "Submitted":
            raise RuntimeError(
                "mini stopped without submitting: " + result["exit_status"]
            )
