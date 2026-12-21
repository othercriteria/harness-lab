"""External pi uses the Worker task boundary and Harbor's native pi ATIF reader."""

import asyncio
import os

from harbor.agents.installed.pi import Pi
from harbor_worker import EXAMPLE, LAB, Worker
from pi_runner import VERSION


class ExternalPi(Worker):
    def __init__(
        self,
        *args,
        pi_continue_on_length=False,
        pi_image_hint=False,
        pi_skip_final_compaction=False,
        pi_bash_preview=False,
        pi_keep_recent_tokens=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.pi_continue_on_length = pi_continue_on_length
        self.pi_image_hint = pi_image_hint
        self.pi_bash_preview = pi_bash_preview
        self.pi_keep_recent_tokens = pi_keep_recent_tokens
        self.pi_skip_final_compaction = pi_skip_final_compaction

    @staticmethod
    def name():
        return "harness-lab-pi"

    def version(self):
        return VERSION

    async def run(self, instruction, environment, context):
        cid = self.task_container(environment)
        reader = Pi(logs_dir=self.logs_dir, model_name=self.model_name, version=VERSION)
        with (self.logs_dir / "pi-runner.log").open("wb") as log:
            child = await asyncio.create_subprocess_exec(
                str(LAB / ".venv/bin/python"),
                str(EXAMPLE / "pi_runner.py"),
                os.environ["HARBOR_SMOKE_ROOT"],
                str(self.logs_dir / "pi"),
                self.task_key,
                self.endpoint,
                self.worker_profile,
                str(self.seed),
                str(self.budget_seconds),
                cid,
                *(
                    [str(self.pi_reasoning_tokens)]
                    if self.pi_reasoning_tokens is not None
                    else []
                ),
                *(["--continue-on-length"] if self.pi_continue_on_length else []),
                *(["--skip-final-compaction"] if self.pi_skip_final_compaction else []),
                *(
                    ["--keep-recent-tokens", str(self.pi_keep_recent_tokens)]
                    if self.pi_keep_recent_tokens is not None
                    else []
                ),
                *(["--bash-preview"] if self.pi_bash_preview else []),
                *(["--image-hint"] if self.pi_image_hint else []),
                stdin=asyncio.subprocess.PIPE,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
            )
            work = asyncio.create_task(child.communicate(instruction.encode()))
            stamp = None
            try:
                while not work.done():
                    await asyncio.wait([work], timeout=2)
                    sessions = list((self.logs_dir / "pi/sessions").glob("*.jsonl"))
                    if sessions:
                        current = sessions[0].stat().st_mtime_ns
                        if current != stamp:
                            reader.populate_context_post_run(context)
                            stamp = current
                await work
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
                reader.populate_context_post_run(context)
        if child.returncode:
            raise RuntimeError(f"pi exited {child.returncode}; see agent/pi-runner.log")
