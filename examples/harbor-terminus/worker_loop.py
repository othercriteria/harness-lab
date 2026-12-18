"""Run the Lab Worker on one live, isolated Harbor workspace."""

# The Lab scripts run in their own environment, separate from Harbor.
# ruff: noqa: E402
import argparse
import hashlib
import http.client
import json
import os
import subprocess
import sys
import time
import urllib.request
from contextlib import ExitStack, nullcontext
from functools import partial
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent
LAB = EXAMPLE.parents[1]
sys.path.insert(0, str(LAB))

import vision
from maintainer import active_attempt
from prepare import CONTROL_FILE, WORKDIR
from starter_bash import Starter, tools
from worker_profile import (
    DEFAULT_WORKER_TOTAL_TOKENS,
    FLASH_NEXT_PROFILE,
    QWEN_PROFILE,
    RECOVERY_PROFILES,
    VISION_PROFILES,
    VISION_TASKS,
    add_call_limits,
    add_loop_arguments,
    default_call_limit,
    loop_policy,
    model_name,
    starter_flags,
    worker_inference,
    worker_sampling_policy,
)

from harness_lab.call_budget import MAX_CALLS
from harness_lab.context.observations import ObservationHistory
from harness_lab.context.recovery import FreshContext
from harness_lab.context.resumption_digest import from_snapshots
from harness_lab.inference.http import NoRedirect
from harness_lab.inference.preloop import REPLY_FLOOR
from harness_lab.runtime.coding_agent import IsolatedEnvironment, LocalModel
from harness_lab.runtime.control import DeadlineExceeded, MaintainerStop, deadline
from harness_lab.runtime.mini_bootstrap import DefaultAgent
from harness_lab.runtime.sandbox import write_json
from harness_lab.runtime.trial import configure_agent
from harness_lab.tools.command_timeout import effective_timeout

MAX_COMMAND_SECONDS = 120
# Container cleanup allows three seconds. Leave time to return the observation.
COMMAND_RETURN_RESERVE_SECONDS = 5
# Roughly the upper quartile of measured Harbor handoff generation times.
HANDOFF_SECONDS = 8


class ContainerEnvironment(IsolatedEnvironment):
    control = None

    def __init__(self, cid, output, limits, *, workdir="/workspace"):
        super().__init__(
            None,
            None,
            output,
            limits["tool_timeout_seconds"],
            limits["tool_call_limit"],
            max_command_bytes=limits["max_command_bytes"],
            structured_finalization=True,
            read_file=True,
            deduplicate_file_reads=limits.get("deduplicate_file_reads", False),
            exact_text_edit=True,
            whole_file_write=True,
            run_checks=True,
        )
        self.cid = cid
        self.starter_mode = limits.get("starter_bash", "off")
        self.starter = Starter(self)
        self.extra_tools = tools(self.starter_mode)
        self.extra_actions = {
            t["function"]["name"]: self.starter.action for t in self.extra_tools
        }
        if limits.get("view_image"):
            self.extra_tools.append(vision.TOOL)
            self.extra_actions[vision.NAME] = partial(vision.action, workdir=workdir)
        self.published_history = None
        self.published_checks = set()
        self.initial_snapshot = self.remote("snapshot", {"cwd": "."}) if cid else {}

    def execute(self, action):
        if self.control:
            self.control.check()
        if action.get("tool") in self.extra_actions:
            self.calls += 1
            if self.calls > self.tool_call_limit:
                raise DeadlineExceeded("Tool-call budget exhausted")
            available = max(
                0,
                int(
                    self.agent_deadline
                    - time.monotonic()
                    - COMMAND_RETURN_RESERVE_SECONDS
                ),
            )
            if action["tool"] == vision.NAME:
                result = vision.inspect(
                    self, action, self.output / f"tool-{self.calls:03d}", available
                )
                self.read_tools[self.calls] = vision.NAME
                return result
            result = self.starter.operate(
                action,
                self.starter_mode == "async",
                self.output / f"tool-{self.calls:03d}",
                available,
            )
            return {
                **result,
                "remaining_agent_seconds": max(
                    0, round(self.agent_deadline - time.monotonic(), 1)
                ),
            }
        result = super().execute(action)
        return {**result, **self.starter.notice(self.output / f"tool-{self.calls:03d}")}

    def docker_command(self):
        return [
            "docker",
            "exec",
            "-i",
            "-e",
            "HOME=/tmp/worker-home",
            "-e",
            "GIT_TERMINAL_PROMPT=0",
            self.cid,
            "python3",
            "-I",
            "-S",
            "/opt/harness-worker/container_tool.py",
        ]

    def remote(self, mode, args, *, timeout=None):
        timeout = self.timeout if timeout is None else timeout
        completed = subprocess.run(
            self.docker_command(),
            input=json.dumps({"mode": mode, "args": args, "timeout": timeout}).encode(),
            capture_output=True,
            timeout=timeout + 10,
            check=True,
        )
        return json.loads(completed.stdout)

    def check_identity(self, cwd):
        return self.remote("identity", {"cwd": cwd})

    def public_state(self, history):
        facts = from_snapshots(
            self.initial_snapshot,
            self.remote("snapshot", {"cwd": "."}),
            history,
            self.check_identity,
        )

        if self.starter.proc:
            facts["starter_job"] = self.starter.status()
        return facts

    def read_workspace(self, arguments):
        return self.remote("read_file", arguments)

    def workspace_tool(self, mode, arguments, prefix, **options):
        if (
            self.history_archive is not None
            and self.history_archive != self.published_history
        ):
            subprocess.run(
                ["docker", "exec", self.cid, "rm", "-rf", "/history"], check=True
            )
            subprocess.run(
                ["docker", "cp", str(self.history_archive), self.cid + ":/history"],
                check=True,
            )
            self.published_history = self.history_archive
        for path in sorted(self.checks.glob("c*.json")):
            if path.name not in self.published_checks:
                subprocess.run(
                    ["docker", "cp", str(path), self.cid + ":/checks/" + path.name],
                    check=True,
                )
                self.published_checks.add(path.name)
        budget = {}
        effective = None
        if mode == "execute":
            requested = options.get("command_timeout")
            remaining = (
                self.agent_deadline - time.monotonic()
                if self.agent_deadline is not None
                else None
            )
            effective = effective_timeout(
                requested,
                self.timeout,
                MAX_COMMAND_SECONDS,
                remaining,
                reserve=COMMAND_RETURN_RESERVE_SECONDS,
                handoff=HANDOFF_SECONDS,
            )
            budget = {
                "command_budget": {
                    "requested_seconds": requested,
                    "effective_seconds": effective,
                }
            }
        write_json(
            prefix.with_suffix(".request.json"),
            {
                "mode": mode,
                "arguments": arguments,
                **budget,
                "interface": options.get("public_interface"),
            },
        )
        if mode == "execute" and effective == 0:
            result = {
                **budget,
                "executed": False,
                "cleanup_required": False,
                "returncode": -1,
                "stdout": "",
                "stderr": "Command not started. Remaining agent time is reserved for handoff.",
                "stopped_by": "agent_time_reserve",
            }
            write_json(prefix.with_suffix(".result.json"), result)
            write_json(
                prefix.with_suffix(".cleanup.json"),
                {
                    "verified": True,
                    "executed": False,
                    "boundary": "command was not dispatched",
                },
            )
            return result
        result = {
            **self.remote(mode, arguments, timeout=effective),
            **budget,
        }
        write_json(prefix.with_suffix(".result.json"), result)
        # Docker exec has returned. Shells can spawn children, so require the
        # trusted supervisor's separate evidence that it also reaped descendants.
        if mode == "execute":
            cleanup = result["quiescence"]
            if cleanup.get("verified") is not True:
                raise RuntimeError("Unverified Harbor shell cleanup")
        elif mode in ("write_file", "edit_file"):
            cleanup = {"verified": True, "boundary": "synchronous file helper exited"}
        else:
            raise ValueError("Unsupported workspace operation")
        write_json(prefix.with_suffix(".cleanup.json"), cleanup)
        return result

    def serialize(self):
        return {
            "info": {
                "environment": {
                    "kind": "harbor-docker",
                    "calls": self.calls,
                    "workspace": "/workspace",
                }
            }
        }


class CompletionHandler(urllib.request.HTTPHandler):
    """Keep the blocking transport and watch only its scored completion socket."""

    def __init__(self, stack, control):
        super().__init__()
        self.stack = stack
        self.control = control

    def http_open(self, req):
        if req.selector != "/v1/chat/completions":
            return super().http_open(req)
        handler = self

        class Watched(http.client.HTTPConnection):
            def connect(self):
                super().connect()
                handler.stack.enter_context(handler.control.watch(self.sock))

        return self.do_open(Watched, req)


class HarborModel(LocalModel):
    def context_notice(self, report, remaining):
        fresh = self.fresh_context
        room = report["available_completion_tokens"]
        if (
            fresh is not None
            and fresh.trigger == "context_headroom"
            and fresh.reset_count == fresh.max_resets
            and REPLY_FLOOR <= room <= fresh.headroom_tokens
            and remaining >= REPLY_FLOOR
        ):
            return (
                f"Last context window. No resets remain. Before this notice, {room} "
                f"context tokens remained for ALL replies and tool results, with "
                f"{remaining} generation tokens left. Save your best deliverable now "
                "in the requested location. Keep any final check and its output short. "
                "Reserve room for finish_attempt and report any gaps honestly."
            )
        return super().context_notice(report, remaining)

    def query(self, messages):
        self.control.check()
        with ExitStack() as stack:
            if not self.interrupt_repeated_reasoning:
                self.opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}),
                    NoRedirect(),
                    CompletionHandler(stack, self.control),
                )
            return super().query(messages)


class VisionModel(vision.ImageRequests, HarborModel):
    pass


def stopped_outcome(model, stop):
    receipt = stop.receipt
    prefix = model.output / f"request-{model.calls:03d}"
    request = prefix.with_suffix(".request.json")
    # A bounded urllib read can return short bytes on socket shutdown. The
    # transport archives them before parsing. Never count that as a reply.
    response = prefix.with_suffix(".response.bin")
    if not model.interrupt_repeated_reasoning and response.is_file():
        try:
            json.loads(response.read_bytes())
        except (json.JSONDecodeError, UnicodeDecodeError):
            response.rename(prefix.with_suffix(".partial.bin"))
    if request.is_file() and not any(
        prefix.with_suffix(s).exists() for s in (".response.bin", ".repetition.json")
    ):
        cap = json.loads(request.read_bytes())["max_tokens"]
        receipt.update(unfinished_request=prefix.name, request_completion_cap=cap)
        if "accounting" not in receipt:
            model.interrupted_token_reserve += cap
            receipt["accounting"] = {
                "basis": "full_reservation",
                "charge": cap,
                "usage_exact": False,
                "reason": "No final response or qualified stream measurement",
            }
    return {
        "exit_status": "MaintainerStopped",
        "reason": receipt["reason"],
        "maintainer_stop": receipt,
    }


class Warmed(Exception):
    pass


class WarmModel(LocalModel):
    def count_tokens(self, payload, phase):
        request = {**payload, "max_tokens": 1}
        write_json(self.output / "warmup.request.json", request)
        timeout = self.limits.get("prefix_warmup_timeout_seconds", 90)
        if "prefix_warmup_timeout_seconds" in self.limits:
            rendered = self.context_post("apply-template", request, "warmup")["prompt"]
            if (
                "Reasoning effort is set to xhigh." not in rendered
                or not rendered.endswith("<|im_start|>assistant\n<think>\n")
            ):
                raise ValueError("Unexpected Flash-Next native thinking template")
        started = time.monotonic()
        body = json.dumps(request).encode()
        if request["stream"]:
            # This model exits after warmup. Bound streaming by the same cold
            # start allowance as blocking, even on a long scored task.
            self.agent_deadline = min(self.agent_deadline, started + timeout)
            result = json.loads(
                self.read_guarded_completion(
                    body, 1, self.output / "warmup", started, {}
                )
            )
        else:
            req = urllib.request.Request(
                self.origin + "/v1/chat/completions",
                data=body,
                headers={"Content-Type": "application/json"},
            )
            with self.opener.open(req, timeout=timeout) as response:
                result = json.load(response)
        write_json(
            self.output / "warmup.json",
            {
                "usage": result["usage"],
                **(
                    {"timings": result.get("timings"), "http_timeout_seconds": timeout}
                    if "prefix_warmup_timeout_seconds" in self.limits
                    else {}
                ),
                "seconds": time.monotonic() - started,
                "messages_sha256": hashlib.sha256(
                    json.dumps(request["messages"]).encode()
                ).hexdigest(),
                "tools": [x["function"]["name"] for x in request["tools"]],
            },
        )
        raise Warmed


def control_actions(task):
    target = CONTROL_FILE[task]
    setup = {
        "polyglot-c-py": "mkdir -p polyglot",
        "polyglot-rust-c": "mkdir -p polyglot",
        "merge-diff-arc-agi-task": "mkdir -p repo",
        "llm-inference-batching-scheduler": "mkdir -p task_file/output_data",
        "fix-git": "git switch -c harbor-control",
    }.get(task, "true")
    actions = [
        (
            "bash",
            {
                "command": setup
                + " && { sleep 60 </dev/null >/dev/null 2>&1 & echo $! > /tmp/control-pid; }"
            },
        ),
        ("write_file", {"path": target, "content": "before\n"}),
        ("read_file", {"path": target}),
        ("edit_file", {"path": target, "old_text": "before", "new_text": "after"}),
        (
            "run_checks",
            {
                "cwd": ".",
                "command": f'test -r /history/manifest.json && test ! -w /history/manifest.json && test ! -e "/proc/$(cat /tmp/control-pid)" && test "$(cat {target})" = after'
                + (
                    " && git add harbor-control.txt && git commit -qm harbor-control && git rev-parse HEAD"
                    if task == "fix-git"
                    else ""
                ),
            },
        ),
        (
            "finish_attempt",
            {
                "disposition": "submitted",
                "summary": "Edited and checked the control marker.",
                "blocker": None,
                "unverified": [],
                "evidence": [
                    {
                        "kind": "observation",
                        "observation_id": "o0005",
                        "supports": "Marker check completed.",
                    }
                ],
            },
        ),
    ]
    return actions


class ControlModel(LocalModel):
    def query(self, messages):
        from harness_lab.tools.finish_attempt import actions as parse_actions

        # Inject context pressure only in the scripted rehearsal. Verify that
        # real cleanup receipts permit recovery and the next shell can read history.
        if self.calls == 4:
            recovered = self.fresh_context.consider_pressure(
                messages,
                self,
                {"input_tokens_after": 32767, "available_completion_tokens": 1},
            )
            if not recovered:
                raise RuntimeError("Control could not recover its context")
        name, args = self.actions[self.calls]
        self.calls += 1
        tool = {
            "id": f"cpu-{self.calls}",
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }
        message = {"role": "assistant", "content": "", "tool_calls": [tool]}
        message["extra"] = {
            "actions": parse_actions(
                message,
                {},
                self.history,
                finish_reason="tool_calls",
                edit_file_enabled=True,
                write_file_enabled=True,
                read_file_enabled=True,
                run_checks_enabled=True,
            )
        }
        return message


def main():
    mode, task, origin, cid, out, allowance, *recipe = sys.argv[1:]
    profile, seed, *override = recipe or (QWEN_PROFILE, 19550)
    budget = float(allowance)
    if budget.is_integer():
        budget = int(budget)
    output = Path(out)
    output.mkdir(exist_ok=False)
    limits = json.loads(
        (LAB / "configs/recipe-inputs/166f69c7c3ef2da7-protocol.json").read_text()
    )
    # This protocol also describes a historical ladder task. Harbor supplies
    # its own clocks and verifier, so keep only applicable policy metadata.
    for field in ("status", "success", "budget_note", "timing"):
        limits.pop(field, None)
    limits.update(
        seed=int(seed),
        agent_wall_seconds=budget,
        task_wall_seconds=budget,
        verification_reserve_seconds=0,
        max_command_timeout_seconds=MAX_COMMAND_SECONDS,
        request_timeout_seconds=budget,
    )
    # Upstream task instructions are the public input. Workspace files live in
    # the task image; there is no Lab starter-file preload.
    limits["initial_repository"] = None
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "token_limit", type=int, nargs="?", default=DEFAULT_WORKER_TOTAL_TOKENS
    )
    add_loop_arguments(parser)
    add_call_limits(parser)
    parser.set_defaults(
        worker_request_limit=default_call_limit(budget),
        worker_tool_limit=default_call_limit(budget),
    )
    options = parser.parse_args(override)
    if starter_flags(
        options.starter_bash, task, "worker" if mode in ("warm", "model") else mode
    ):
        limits["starter_bash"] = options.starter_bash
    if options.worker_request_limit < 1:
        parser.error("--worker-request-limit must be positive")
    limits["step_limit"] = options.worker_request_limit
    if not 1 <= options.worker_tool_limit <= MAX_CALLS:
        parser.error(f"--worker-tool-limit must be between 1 and {MAX_CALLS}")
    limits["tool_call_limit"] = options.worker_tool_limit
    policy = loop_policy(
        "worker" if mode in ("warm", "model") else mode,
        profile,
        options.worker_reasoning_loop,
        options.worker_preloop_recovery,
        options.worker_paragraph_copies,
    )
    limits["interrupt_repeated_reasoning"] = policy.get("reasoning_loop", False)
    limits["preloop_recovery"] = policy.get("preloop_recovery", False)
    if options.token_limit < 1:
        parser.error("The cumulative Worker generation allowance must be positive")
    limits["total_completion_token_limit"] = options.token_limit
    if limits["interrupt_repeated_reasoning"]:
        limits["paragraph_repetition_min_copies"] = policy["paragraph_copies"]
        if profile in RECOVERY_PROFILES:
            limits["inline_reasoning_repetition"] = True
    if profile in VISION_PROFILES:
        if task not in VISION_TASKS:
            parser.error("Vision requires a qualified task image")
        limits["view_image"] = True
    sampling = worker_inference(profile, limits)
    if mode == "warm" and profile == FLASH_NEXT_PROFILE:
        # The largest prior mapped cold start took 240 s for only 1,245 tokens.
        limits["prefix_warmup_timeout_seconds"] = 900
    config = configure_agent(
        json.loads((LAB / "configs/agent.json").read_text()),
        limits,
        "delegated-v1",
        harbor_workspace=WORKDIR[task],
    )
    if options.starter_bash != "off":
        config["system_template"] += (
            " Ordinary bash and run_checks always stop their descendants. For one long command on "
            "the original inputs use starter_bash alone. It shares your time and CPU budget."
        )
    if limits.get("view_image"):
        config["system_template"] += (
            " Use view_image alone to see a workspace PNG, including one you create. "
            "Only the latest successful view remains attached until masking or context reset."
        )
    task_text = sys.stdin.read()
    write_json(
        output / "effective-config.json",
        {
            "profile": profile,
            "sampling_policy": worker_sampling_policy(profile),
            "sampling": sampling,
            "limits": limits,
            "agent": config,
            "task": task_text,
        },
    )
    env = ContainerEnvironment(cid, output, limits, workdir=WORKDIR[task])
    cls = {"warm": WarmModel, "control": ControlModel, "model": HarborModel}[mode]
    if mode == "model" and limits.get("view_image"):
        cls = VisionModel
    model = cls(origin, model_name(profile), sampling, limits, output)
    if model.interrupt_repeated_reasoning:
        owner = os.environ.get("HARNESS_LAB_CANCELLATION_OWNER")
        if owner:
            model.cancellation_owner = json.loads(owner)
    model.tool_environment = env
    history = vision.ImageHistory if limits.get("view_image") else ObservationHistory
    model.history = env.history = history(
        output,
        limits["context_policy"],
        expose_ids=True,
        call_limit=limits["tool_call_limit"],
    )
    model.fresh_context = env.fresh_context = FreshContext(
        output, limits["fresh_context"], env, model=model
    )
    if mode == "control":
        model.actions = control_actions(task)
    agent = DefaultAgent(model, env, **config, output_path=output / "trajectory.json")
    env.agent_deadline = model.agent_deadline = time.monotonic() + budget
    model.fresh_context.start(env.agent_deadline, budget)
    try:
        with (
            deadline(limits.get("prefix_warmup_timeout_seconds", budget)),
            active_attempt(output) if mode == "model" else nullcontext() as control,
        ):
            if control:
                model.control = env.control = control
                model.watch_socket = control.watch
            outcome = agent.run(task_text)
    except MaintainerStop as stop:
        outcome = stopped_outcome(model, stop)
    except Warmed:
        if mode == "warm":
            return
        raise
    except DeadlineExceeded as error:
        if mode != "model":
            raise
        outcome = {"exit_status": "BudgetExceeded", "reason": str(error)}
    finally:
        env.starter.close()
    if (
        outcome.get("exit_status") == "LimitsExceeded"
        and agent.n_calls >= limits["step_limit"]
    ):
        outcome["reason"] = (
            f"Model request limit reached ({agent.n_calls}/{limits['step_limit']})"
        )
    write_json(
        output / "outcome.json",
        {
            "exit_status": outcome.get("exit_status"),
            **({"reason": outcome["reason"]} if "reason" in outcome else {}),
            **(
                {"maintainer_stop": outcome["maintainer_stop"]}
                if "maintainer_stop" in outcome
                else {}
            ),
            "calls": model.calls,
            "tool_calls": env.calls,
            "read_usage": env.read_usage.summary(),
            **model.token_usage(),
            "fresh_context_resets": model.fresh_context.reset_count,
        },
    )
    if mode == "control" and outcome.get("exit_status") != "Submitted":
        raise RuntimeError("Control failed")


if __name__ == "__main__":
    main()
