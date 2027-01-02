"""Upstream mini-SWE-agent loop with local HTTP and disposable Harbor Bash."""

import hashlib
import http.client
import json
import os
import re
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
# ruff: noqa: E402
from pi_runner import docker_tool
from worker_profile import (
    MINI_VERSION,
    default_call_limit,
    model_name,
    registered_profile,
    validate_runner,
)

from harness_lab.runtime.mini_bootstrap import BASH_TOOL, DefaultAgent, exceptions

# Import after the Lab has isolated mini's global configuration.
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT"] = "1"
from litellm import ModelResponse  # noqa: E402
from minisweagent import package_dir  # noqa: E402
from minisweagent.environments.local import LocalEnvironment  # noqa: E402
from minisweagent.models.litellm_model import LitellmModel  # noqa: E402

CONFIG = package_dir / "config/mini.yaml"


def save(path, payload):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=True))
    tmp.replace(path)


class PublishingAgent(DefaultAgent):
    def query(self):
        self.model.turn_start = len(self.messages)
        attempts = self.model.summary_attempts
        before = len(attempts)
        installed = self.context.n_compactions
        try:
            return super().query()
        finally:
            # One CompactContext call per query. A replacement can be installed
            # even if dispatching the next action hits the request ceiling.
            if len(attempts) > before:
                attempts[-1]["replaced"] = self.context.n_compactions > installed

    def save(self, path, *extras):
        data = self.serialize(*extras)
        # Upstream counts the action before asking the context manager to
        # summarize. A summary can exhaust the budget before action dispatch.
        stats = data["info"]["model_stats"]
        if stats["api_calls"] != self.model.calls:
            stats["upstream_api_calls"] = stats["api_calls"]
            stats["api_calls"] = self.model.calls
        if self.model.skipped_summaries:
            data["info"]["skipped_summaries"] = self.model.skipped_summaries
        if path:
            save(path, data)
        return data


class PromptEnvironment:
    """Render the same prompt during warmup, before any container exists."""

    timeout = None

    def get_template_vars(self):
        return dict(system="Linux", release="", version="", machine="x86_64")


class TaskBash(PromptEnvironment):
    """Implements the upstream environment protocol. No local execute method."""

    def __init__(self, cid, output, deadline, timeout=30):
        if not re.fullmatch("[0-9a-f]{12,64}", cid):
            raise ValueError("Expected a verified Docker container ID")
        self.cid, self.output, self.deadline = cid, output, deadline
        self.timeout = timeout
        self.calls = 0

    def serialize(self):
        return {"info": {"environment": {"kind": "harbor-bash", "calls": self.calls}}}

    def execute(self, action):
        command = action["command"]
        if (
            not isinstance(command, str)
            or len(command.encode()) > 32768
            or "\0" in command
        ):
            raise ValueError("Expected a Bash command of at most 32768 bytes")
        seconds = min(self.timeout, int(self.deadline - time.monotonic() - 5))
        if seconds < 1:
            raise TimeoutError("Insufficient time for command and cleanup")
        self.calls += 1
        stem = self.output / f"tool-{self.calls:03d}"
        save(stem.with_suffix(".request.json"), {"action": action, "timeout": seconds})
        packet = docker_tool(self.cid, "exec 2>&1\n" + command, seconds)
        save(stem.with_suffix(".result.json"), packet)
        reason = packet.get("stopped_by")
        result = {
            "returncode": -1 if reason else packet["returncode"],
            "output": packet["stdout"] + packet["stderr"],
            "exception_info": reason or "",
        }
        # Keep upstream's zero-exit, first-output-line submission convention.
        LocalEnvironment._check_finished(self, result)
        return result


class LocalChat(LitellmModel):
    """Keep upstream parsing, observations and format repair. Replace only transport and billing."""

    def __init__(
        self,
        origin,
        output,
        profile,
        seed,
        deadline,
        *,
        request_limit=256,
        script=None,
        warm=False,
        **kwargs,
    ):
        validate_runner(profile, "mini")
        if not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+", origin):
            raise ValueError("Expected owned loopback origin")
        super().__init__(model_name=model_name(profile), context_window=32768, **kwargs)
        self.request_limit = request_limit
        self.summary_attempts = []
        self.skipped_summaries = []
        self.turn_start = 0
        self.port = int(origin.rsplit(":", 1)[1])
        self.output, self.deadline = output, deadline
        self.sampling = registered_profile(profile)["sampling"] | {"seed": seed}
        self.warm, self.script = warm, script
        self.calls = self.inputs = self.outputs = 0

    def query_text(self, messages):
        response = super().query_text(messages)
        # CompactContext records successful summaries but drops empty ones.
        # Preserve the paid call outside the model-visible message history.
        if not response["content"].strip():
            self.skipped_summaries.append(
                {
                    "before": self.turn_start,
                    "request": messages[-1],
                    "response": response,
                }
            )
        return response

    def _calculate_cost(self, response):
        return {"cost": 0.0}

    def _query(self, messages, **kwargs):
        # CompactContext may request a summary and another action in one
        # upstream step. Enforce the ceiling at the shared dispatch boundary.
        if self.calls >= self.request_limit:
            raise exceptions.LimitsExceeded(
                {
                    "role": "exit",
                    "content": "LimitsExceeded",
                    "extra": {"exit_status": "LimitsExceeded", "submission": ""},
                }
            )
        if kwargs and kwargs != {"tool_choice": "none"}:
            raise ValueError("Unexpected mini query options")
        self.calls += 1
        if kwargs:
            self.summary_attempts.append(
                {"request": self.calls, "state": "unmetered", "finish_reason": None}
            )
        body = dict(
            model=self.config.model_name,
            messages=messages,
            tools=[BASH_TOOL],
            max_tokens=1 if self.warm else 32768,
            **self.sampling,
            **kwargs,
        )
        seq = f"{self.calls:03d}"
        save(self.output / f"request-{seq}.json", body)
        started = time.monotonic()
        if self.script is not None:
            raw = scripted_reply(self.calls, self.script[self.calls - 1])
        else:
            seconds = self.deadline - started
            if seconds <= 0:
                raise TimeoutError("Agent deadline")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=seconds)
            try:
                conn.request(
                    "POST",
                    "/v1/chat/completions",
                    json.dumps(body).encode(),
                    {"Content-Type": "application/json"},
                )
                response = conn.getresponse()
                data = response.read(8 * 1024 * 1024 + 1)
                (self.output / f"response-{seq}.bin").write_bytes(data)
                if response.status == 400 and len(data) <= 8192:
                    try:
                        error = json.loads(data)["error"]
                        overflow = error["type"] == "exceed_context_size_error"
                    except (ValueError, KeyError, TypeError):
                        overflow = False
                    if overflow:
                        if kwargs:
                            self.summary_attempts[-1].update(
                                state="context_rejected",
                                prompt_tokens=error.get("n_prompt_tokens"),
                            )
                        raise exceptions.LimitsExceeded(
                            {
                                "role": "exit",
                                "content": "ContextLengthExceeded",
                                "extra": {
                                    "exit_status": "ContextLengthExceeded",
                                    "submission": "",
                                },
                            }
                        )
                if response.status != 200 or len(data) > 8 * 1024 * 1024:
                    raise RuntimeError(
                        f"Local response rejected (HTTP {response.status})"
                    )
                raw = json.loads(data)
            finally:
                conn.close()
        usage = raw["usage"]
        if kwargs:
            choice = raw["choices"][0]
            text = (choice["message"].get("content") or "").strip()
            finish = choice.get("finish_reason")
            state = {"length": "clipped", "stop": "complete"}.get(finish, "unknown")
            self.summary_attempts[-1].update(
                state=state if text else "empty",
                finish_reason=finish,
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
                headroom_tokens=self.context_window - usage["prompt_tokens"],
            )
        elif (
            self.summary_attempts
            and self.summary_attempts[-1]["request"] == self.calls - 1
        ):
            self.summary_attempts[-1]["next_prompt_tokens"] = usage["prompt_tokens"]
        self.inputs += usage["prompt_tokens"]
        self.outputs += usage["completion_tokens"]
        save(
            self.output / f"timing-{seq}.json",
            {"seconds": time.monotonic() - started, "usage": usage},
        )
        return ModelResponse(**raw)


def scripted_reply(seq, command):
    calls = (
        []
        if command is None
        else [
            {
                "type": "function",
                "id": f"call_{seq}",
                "function": {
                    "name": "bash",
                    "arguments": json.dumps({"command": command}),
                },
            }
        ]
    )
    return {
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "scripted",
                    "tool_calls": calls,
                },
                "finish_reason": "tool_calls" if calls else "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def run(mode, output, instruction, origin, cid, profile, seed, budget):
    output.mkdir(parents=True)
    settings = yaml.safe_load(CONFIG.read_bytes())
    control = mode in {"control", "incomplete"}
    script = None
    if mode == "control":
        script = [
            "test $(id -u) = 10001 && test ! -e /tests && test ! -e /solution && echo ready",
            "sleep 12 & wait",
            "printf 'X%.0s' {1..12000}",
            "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
        ]
    elif mode == "incomplete":
        script = [None] * 3
    deadline = time.monotonic() + budget
    model = LocalChat(
        origin,
        output,
        profile,
        seed,
        deadline,
        request_limit=default_call_limit(budget),
        script=script,
        warm=mode == "warm",
        **settings["model"],
    )
    env = (
        PromptEnvironment()
        if mode == "warm"
        else TaskBash(cid, output, deadline, timeout=1 if control else 30)
    )
    cfg = settings["agent"] | {
        "cost_limit": 0,
        "step_limit": model.request_limit,
        # Reserve room for the triggering action, its observation and the
        # reasoning model's summary. At 90% the summary itself ran out of room.
        "context": {"context_class": "compact", "threshold": 0.70},
        "wall_time_limit_seconds": int(budget),
    }
    cfg.pop("mode")
    save(
        output / "settings.json",
        {
            "version": MINI_VERSION,
            "context": cfg["context"],
            "context_window": model.context_window,
            "mini_yaml_sha256": hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
            "step_limit": cfg["step_limit"],
            "tool_timeout": env.timeout,
            "mode": mode,
        },
    )
    agent = PublishingAgent(model, env, **cfg, output_path=output / "native.json")
    if mode == "warm":
        # Same prefix, one generated token, no parsing or execution.
        agent.extra_template_vars["task"] = instruction
        model._query(
            [
                {"role": role, "content": agent._render_template(cfg[key])}
                for role, key in [
                    ("system", "system_template"),
                    ("user", "instance_template"),
                ]
            ]
        )
        return
    outcome = agent.run(task=instruction)
    result = {
        "exit_status": outcome["exit_status"],
        "submission": outcome.get("submission", ""),
        "input_tokens": model.inputs,
        "output_tokens": model.outputs,
        "requests": model.calls,
        "summary_requests": len(model.summary_attempts),
        "summary_attempts": model.summary_attempts,
        "compactions": agent.context.n_compactions,
        "commands": env.calls,
    }
    save(output / "outcome.json", result)
    if mode == "control":
        outputs = [
            json.loads((output / f"tool-{i:03d}.result.json").read_bytes())
            for i in range(1, 5)
        ]
        if not (
            outputs[0]["stdout"] == "ready\n"
            and outputs[1]["stopped_by"] == "tool_wall_limit"
            and "elided_chars" in agent.messages[-3]["content"]
            and result["exit_status"] == "Submitted"
        ):
            raise RuntimeError("Unexpected mini control result")
        run(
            "incomplete",
            output / "incomplete",
            instruction,
            origin,
            cid,
            profile,
            seed,
            budget,
        )
    if mode == "incomplete" and (
        result["exit_status"] != "RepeatedFormatError" or env.calls
    ):
        raise RuntimeError("Incomplete control did not fail closed")


if __name__ == "__main__":
    mode, dest, origin, cid, profile, seed, seconds = sys.argv[1:]
    if mode not in {"control", "model", "warm"}:
        raise ValueError(mode)
    run(
        mode,
        Path(dest),
        sys.stdin.read(),
        origin,
        cid,
        profile,
        int(seed),
        float(seconds),
    )
