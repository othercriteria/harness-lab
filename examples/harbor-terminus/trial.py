"""One trial on the pinned Harbor release, with host log mounts disabled for the agent."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import subprocess
import time
import tomllib
import urllib.request
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlparse

import control_probe
from container_resources import project_ids
from harbor.models.trial.config import TrialConfig
from harbor.trial.hooks import TrialEvent
from harbor.trial.trial import Trial
from prepare import (
    NATIVE_LAYOUT,
    OFFLINE_PIP,
    ORIGINAL,
    TASKS,
    THREAD_VARIABLES,
    add_exact_preparation_argument,
    check_preparation_reuse,
    sqlite_path_export,
)
from sampling_receipt import record_sampling
from worker_profile import (
    CLIENTS,
    MODEL_PROFILES,
    QWEN_PROFILE,
    add_budget_arguments,
    budget_arguments,
    default_call_limit,
    loop_flags,
    loop_policy,
    model_name,
    starter_flags,
    terminus_sampling,
    validate_runner,
)

EXTERNAL_RUNNERS = {
    "worker": "harbor_worker:Worker",
    "worker-control": "harbor_worker:Worker",
    "pi": "harbor_pi:ExternalPi",
    "mini": "harbor_mini:ExternalMini",
    "mini-control": "harbor_mini:ExternalMini",
}
for client in CLIENTS:
    EXTERNAL_RUNNERS[client] = EXTERNAL_RUNNERS[client + "-control"] = "harbor_clients:Client"
SCRIPTED = {"worker-control", "mini-control", *(c + "-control" for c in CLIENTS)}
SMOKE_SECONDS = 600
NATIVE_LAYOUT_SMOKE_SECONDS = 240


def warm(origin, instruction, model, seed, reasoning, sampling):
    template = (
        files("harbor.agents.terminus_2")
        .joinpath("templates/terminus-json-plain.txt")
        .read_text()
    )
    prompt = template.format(
        instruction=instruction.read_text().strip(), terminal_state=""
    )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1,
        "seed": seed,
        **sampling,
        "cache_prompt": True,
        **reasoning,
    }
    request = urllib.request.Request(
        origin + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.load(response)
    return {
        "model": model,
        "seed": seed,
        "reasoning": reasoning,
        "sampling": sampling,
        "wall_seconds": time.monotonic() - started,
        "usage": result["usage"],
        "timings": result.get("timings"),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
    }


async def main():
    root = Path(os.environ["HARBOR_SMOKE_ROOT"]).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=[*TASKS, NATIVE_LAYOUT])
    parser.add_argument(
        "agent",
        choices=("terminus-2", "nop", "oracle", *EXTERNAL_RUNNERS),
    )
    parser.add_argument("name", help="Fresh trial name")
    parser.add_argument(
        "origin", nargs="?", help="Owned loopback endpoint for the model"
    )
    parser.add_argument(
        "--prepared-images",
        action="store_true",
        help="Use the image IDs from this machine's prepare.py run for a separate smoke",
    )
    parser.add_argument(
        "--task-timeout",
        action="store_true",
        help="Use the task's declared Harbor agent timeout (smoke default: 600 seconds).",
    )
    parser.add_argument(
        "--profile",
        "--worker-profile",
        dest="worker_profile",
        choices=MODEL_PROFILES,
        default=QWEN_PROFILE,
    )
    add_budget_arguments(parser)
    parser.add_argument("--completion-aware", action="store_true")
    add_exact_preparation_argument(parser)
    parser.add_argument("--seed", type=int, default=19550)
    args = parser.parse_args()
    if args.completion_aware and (
        args.agent != "terminus-2" or args.worker_profile == QWEN_PROFILE
    ):
        parser.error("--completion-aware requires a stock Terminus profile")
    name = args.name
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        parser.error("Use a lowercase alphanumeric trial name with optional hyphens")
    directory = root / "trials" / name
    if directory.exists():
        raise FileExistsError(directory)
    with record_sampling(root, name, args.agent, args.worker_profile):
        await run_trial(root, args, parser)


async def run_trial(root, args, parser):
    starter = starter_flags(args.starter_bash, args.task, args.agent)
    validate_runner(args.worker_profile, args.agent, task=args.task)
    budget_arguments(
        args.agent,
        args.worker_total_tokens,
        args.pi_reasoning_tokens,
        args.worker_request_limit,
        args.worker_tool_limit,
        args.pi_continue_on_length,
        pi_image_hint=args.pi_image_hint,
        pi_skip_final_compaction=args.pi_skip_final_compaction,
        pi_bash_preview=args.pi_bash_preview,
        pi_keep_recent_tokens=args.pi_keep_recent_tokens,
        profile=args.worker_profile,
    )
    policy = loop_policy(
        args.agent,
        args.worker_profile,
        args.worker_reasoning_loop,
        args.worker_preloop_recovery,
        args.worker_paragraph_copies,
    )
    if (
        args.worker_profile != QWEN_PROFILE or args.seed != 19550
    ) and args.agent in ("oracle", "nop"):
        parser.error("Custom profile and seed require a model runner")
    task, agent, name = args.task, args.agent, args.name
    if agent in ("worker", "terminus-2", "pi", "mini", *CLIENTS):
        check_preparation_reuse(root, task, args.exact_preparation)
    native = task == NATIVE_LAYOUT
    if native:
        from native_layout import check_source

        if agent not in ("worker", "terminus-2", "oracle", "nop"):
            parser.error(
                "The native layout pilot supports Worker, Terminus-2 and upstream controls"
            )
        check_source(root / "prepared" / task)
    prepared_images = args.prepared_images or task not in ORIGINAL
    directory = root / "trials" / name
    manifest = tomllib.loads((root / "prepared" / task / "task.toml").read_text())
    native_budget = NATIVE_LAYOUT_SMOKE_SECONDS
    if args.native_agent_seconds is not None:
        if not (
            native
            and agent in ("worker", "terminus-2")
            and 1 <= args.native_agent_seconds <= manifest["agent"]["timeout_sec"]
        ):
            parser.error(
                "--native-agent-seconds must be positive, within the upstream ceiling and used with a native layout model runner"
            )
        native_budget = args.native_agent_seconds
    agent_config = {"name": agent}
    if agent == "terminus-2":
        if args.origin is None:
            parser.error("Terminus-2 requires a local endpoint")
        origin = args.origin
        addr = urlparse(origin)
        if (
            addr.scheme != "http"
            or addr.hostname != "127.0.0.1"
            or not addr.port
            or origin != f"http://127.0.0.1:{addr.port}"
        ):
            raise ValueError("Pass the owned loopback HTTP origin")
        model = model_name(args.worker_profile)
        reasoning = (
            {"reasoning_budget_tokens": 2048}
            if args.worker_profile == QWEN_PROFILE
            else {}
        )
        sampling, extra = terminus_sampling(args.worker_profile)
        warmup = warm(
            origin,
            root / "prepared" / task / "instruction.md",
            model,
            args.seed,
            reasoning,
            sampling,
        )
        if args.worker_profile == QWEN_PROFILE:
            agent_config = {"import_path": "terminus_recovery:BoundedTerminus2"}
        elif args.completion_aware:
            agent_config = {"import_path": "terminus_pacing:PacedTerminus2"}
        llm_options = {"seed": args.seed}
        if reasoning:
            extra.update(reasoning, reasoning_budget_message="")
        if extra:
            llm_options["extra_body"] = extra
        agent_config.update(
            exclude_logs=["*"],
            model_name="openai/" + model,
            kwargs={
                "api_base": origin + "/v1",
                "temperature": sampling["temperature"],
                "record_terminal_session": False,
                "model_info": {
                    "max_tokens": 32768,
                    "max_input_tokens": 32768,
                    "max_output_tokens": 8192,
                    "input_cost_per_token": 0,
                    "output_cost_per_token": 0,
                    "litellm_provider": "openai",
                    "mode": "chat",
                },
                "llm_call_kwargs": llm_options,
            },
        )
    external_agent = agent in EXTERNAL_RUNNERS
    if external_agent:
        origin = args.origin or (
            "http://127.0.0.1:1" if agent in SCRIPTED else None
        )
        if origin is None or not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+", origin):
            parser.error("External agent requires an owned loopback endpoint")
    example = Path(__file__).resolve().parent
    if external_agent or prepared_images or args.task_timeout:
        if native:
            from native_layout import IMAGES

            pins = IMAGES
            options = [
                "--platform",
                "linux/amd64",
                "--format",
                "{{.Descriptor.Digest}}",
            ]
            binding = "upstream native image digests"
        elif prepared_images:
            pins = json.loads((root / "build" / task / "images.json").read_bytes())
            options = ["--format", "{{.Id}}"]
            binding = "local preparation image IDs"
        else:
            baseline = example.parents[1] / "results/harbor-terminus-smoke-078.json"
            manifests = json.loads(baseline.read_bytes())["paired_images"][
                "linux_amd64_manifests"
            ]
            pins = {role: manifests[f"{task}-{role}"] for role in ("agent", "verifier")}
            options = [
                "--platform",
                "linux/amd64",
                "--format",
                "{{.Descriptor.Digest}}",
            ]
            binding = "baseline Linux/amd64 platform manifests"
        images = {
            "agent": manifest["environment"]["docker_image"],
            "verifier": manifest["verifier"]["environment"]["docker_image"],
        }
        for role, image in images.items():
            actual = subprocess.check_output(
                ["docker", "image", "inspect", image, *options], text=True
            ).strip()
            if actual != pins[role]:
                raise ValueError(f"{image} differs from {binding}")
    if external_agent:
        budget = SMOKE_SECONDS
        if args.task_timeout:
            budget = manifest.get("agent", {}).get("timeout_sec")
            if budget is None or not math.isfinite(budget) or budget <= 0:
                parser.error("External agent requires a finite positive task ceiling")
        if native:
            budget = native_budget
        agent_config = {
            "import_path": EXTERNAL_RUNNERS[agent],
            "model_name": model_name(args.worker_profile),
            # Worker already owns the local endpoint. Resolving the display
            # name as a provider would import LiteLLM in each fresh client.
            "skip_model_parsing": agent in ("worker", "worker-control"),
            "exclude_logs": ["*"],
            "kwargs": {
                "task_key": task,
                **({"starter_bash": args.starter_bash} if starter else {}),
                **policy,
                "worker_profile": args.worker_profile,
                "seed": args.seed,
                **(
                    {"worker_total_tokens": args.worker_total_tokens}
                    if args.worker_total_tokens
                    else {}
                ),
                **(
                    {"worker_request_limit": args.worker_request_limit}
                    if args.worker_request_limit is not None
                    else {}
                ),
                **(
                    {"worker_tool_limit": args.worker_tool_limit}
                    if args.worker_tool_limit is not None
                    else {}
                ),
                **(
                    {"pi_reasoning_tokens": args.pi_reasoning_tokens}
                    if args.pi_reasoning_tokens is not None
                    else {}
                ),
                **(
                    {"pi_continue_on_length": True}
                    if args.pi_continue_on_length
                    else {}
                ),
                **(
                    {"pi_skip_final_compaction": True}
                    if args.pi_skip_final_compaction
                    else {}
                ),
                **(
                    {"pi_keep_recent_tokens": args.pi_keep_recent_tokens}
                    if args.pi_keep_recent_tokens is not None
                    else {}
                ),
                **({"pi_bash_preview": True} if args.pi_bash_preview else {}),
                **({"pi_image_hint": True} if args.pi_image_hint else {}),
                "budget_seconds": budget,
                "endpoint": origin,
                "control": agent in SCRIPTED,
                **(
                    {
                        "client": agent.removesuffix("-control"),
                        "context_capacity_tokens": 32768,
                        "request_limit": default_call_limit(budget),
                        "tool_limit": 256,
                    }
                    if agent.removesuffix("-control") in CLIENTS else {}
                ),
            },
        }
    if not args.task_timeout:
        agent_config["override_timeout_sec"] = SMOKE_SECONDS
    if native and agent in ("worker", "terminus-2"):
        agent_config["override_timeout_sec"] = native_budget
    environment = {"type": "docker", "kwargs": {"auto_mounting": False}}
    environment["import_path"] = (
        "harbor_worker:LabDocker" if args.exact_preparation else "harbor_worker:FreshOfflineDocker"
    )
    if native:
        environment["import_path"] = "native_layout:" + (
            "TerminalLayout" if agent == "terminus-2" else "OfflineLayout"
        )
    # Older preparations embedded transfer paths in task.toml. New preparations
    # freeze them as trial-level inputs so the upstream declaration stays intact.
    overlay_path = root / "build" / task / "overlay.json"
    trial_artifacts = []
    overlay = {}
    if overlay_path.is_file():
        overlay = json.loads(overlay_path.read_bytes())
        trial_artifacts = overlay["trial_artifacts"]
    if bool(trial_artifacts) == bool(manifest.get("artifacts")):
        raise ValueError(
            "Expected transfer paths in exactly one of the overlay and task manifest"
        )
    config = TrialConfig.model_validate(
        {
            "task": {"path": str(root / "prepared" / task)},
            "artifacts": trial_artifacts,
            "environment": environment,
            "agent": agent_config,
            **(
                {
                    "verifier": {
                        "import_path": "harbor_worker:ControlVerifier"
                        if agent == "worker-control"
                        else "harbor_worker:LabVerifier",
                        "kwargs": {"skip_tests_upload": True},
                    }
                }
                if not native
                else {}
            ),
            "trial_name": name,
            "trials_dir": str(root / "trials"),
        }
    )
    trial = await Trial.create(config)

    timing = {
        "agent_limit_seconds": trial.agent_timeout_sec,
        "verifier_limit_seconds": trial.verifier_timeout_sec,
        "agent_setup_limit_seconds": trial.agent_setup_timeout_sec,
        "environment_build_limit_seconds": trial.environment_build_timeout_sec,
    }
    timing_path = directory / "timing.json"
    timing_path.write_text(json.dumps(timing, indent=2) + "\n")

    if external_agent:
        budget = trial.agent_timeout_sec
        if trial.agent.budget_seconds != budget:
            raise ValueError("External and Harbor agent ceilings differ")
        if agent == "pi":
            from pi_runner import pi_options, run_pi
            from prepare import WORKDIR

            run_pi(
                root,
                root / "warm" / name,
                trial.task.instruction,
                WORKDIR[task],
                origin,
                model_name(args.worker_profile),
                **pi_options(args.worker_profile, args.seed, args.pi_reasoning_tokens),
                seconds=90,
                bash_preview=args.pi_bash_preview,
                keep_recent_tokens=args.pi_keep_recent_tokens,
            )
        if agent in CLIENTS:
            from harbor_clients import warm_client

            warm_client(root, task, name, agent, args.worker_profile, args.seed, origin)
        if agent == "mini":
            from harbor_mini import command

            subprocess.run(
                command("warm", root / "warm" / name, origin, "", args.worker_profile, args.seed, 90),
                input=trial.task.instruction.encode(),
                check=True,
                timeout=100,
            )
        if agent == "worker":
            warm_dir = root / "warm" / name
            warm_dir.parent.mkdir(exist_ok=True)
            subprocess.run(
                [
                    example.parents[1] / ".venv/bin/python",
                    example / "worker_loop.py",
                    "warm",
                    task,
                    origin,
                    "",
                    warm_dir,
                    str(budget),
                    args.worker_profile,
                    str(args.seed),
                    *(
                        [str(args.worker_total_tokens)]
                        if args.worker_total_tokens
                        else []
                    ),
                    *starter,
                    *loop_flags(**policy),
                    *budget_arguments(
                        "worker",
                        None,
                        None,
                        args.worker_request_limit,
                        args.worker_tool_limit,
                    ),
                ],
                input=trial.task.instruction.encode(),
                check=True,
            )
    if external_agent or prepared_images or args.task_timeout:
        (directory / "image-binding.json").write_text(
            json.dumps({"source": binding, "images": pins}, indent=2) + "\n"
        )
    if agent == "terminus-2":
        warmup.update(
            profile=args.worker_profile, agent_wall_seconds=trial.agent_timeout_sec
        )
        (directory / "warmup.json").write_text(json.dumps(warmup, indent=2) + "\n")

    async def prepare_agent(event):
        env = trial.agent_environment
        check = await env.exec(
            command="test ! -e /tests && test ! -e /var/run/docker.sock && mkdir -p /logs/agent /logs/artifacts"
        )
        # Inspect the effective main service, independently of the task configuration.
        cid = subprocess.check_output(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                "label=com.docker.compose.project=" + env.session_id,
                "--filter",
                "label=com.docker.compose.service=main",
            ],
            text=True,
        ).strip()
        info = json.loads(subprocess.check_output(["docker", "inspect", cid]))[0]
        boundary = {
            "network_mode": info["HostConfig"]["NetworkMode"],
            "mounts": info["Mounts"],
            "privileged": info["HostConfig"]["Privileged"],
            "memory": info["HostConfig"]["Memory"],
            "docker_limits": {
                key: info["HostConfig"].get(key)
                for key in (
                    "NanoCpus",
                    "CpuQuota",
                    "CpuPeriod",
                    "MemorySwap",
                    "StorageOpt",
                )
            },
            "image": info["Image"],
            "offline_pip": {
                key: value
                for entry in info["Config"]["Env"]
                for key, _, value in [entry.partition("=")]
                if key in OFFLINE_PIP and value in ("0", "1")
            },
            "numerical_threads": {
                key: value
                for entry in info["Config"]["Env"]
                for key, _, value in [entry.partition("=")]
                if key in THREAD_VARIABLES and value.isdecimal()
            },
        }
        if boundary["network_mode"].startswith("container:"):
            sidecar = json.loads(
                subprocess.check_output(
                    ["docker", "inspect", boundary["network_mode"].split(":", 1)[1]]
                )
            )[0]
            policy = [
                v
                for v in sidecar["Config"]["Env"]
                if v.startswith("EGRESS_CONTROL_INITIAL_NETWORK_MODE=")
            ]
            boundary["initial_egress_policy"] = policy
            if policy != ["EGRESS_CONTROL_INITIAL_NETWORK_MODE=no-network"]:
                raise RuntimeError("Task sidecar did not start offline")
        elif boundary["network_mode"] != "none":
            raise RuntimeError("Unexpected task network mode")
        (directory / "agent-boundary.json").write_text(
            json.dumps(boundary, indent=2) + "\n"
        )
        if boundary["mounts"] or boundary["privileged"]:
            raise RuntimeError("Unexpected task container boundary")
        if (agent == "terminus-2" or external_agent) and (
            await env.exec(command="test ! -e /solution")
        ).return_code:
            raise RuntimeError("Reference content visible to model")
        if check.return_code:
            raise RuntimeError("Agent setup or isolation check failed")

    async def finish_agent(event):
        try:
            if task == "sqlite-with-gcov":
                transfer = await trial.agent_environment.exec(
                    command=sqlite_path_export(), timeout_sec=10
                )
                (directory / "path-transfer.json").write_text(
                    json.dumps(
                        {"returncode": transfer.return_code, "output": transfer.stdout},
                        indent=2,
                    )
                )
                if transfer.return_code:
                    raise RuntimeError("Unable to collect the SQLite PATH entry")
        finally:
            trial.agent_environment.resources.finish()

    if not native:
        trial.add_hook(TrialEvent.AGENT_END, finish_agent)
    trial.add_hook(TrialEvent.AGENT_START, prepare_agent)
    started = time.monotonic()
    result = await trial.run()
    timing["run_monotonic_seconds"] = time.monotonic() - started
    timing_path.write_text(json.dumps(timing, indent=2) + "\n")
    print(
        result.verifier_result,
        result.exception_info and result.exception_info.exception_type,
        flush=True,
    )
    if not native:
        for role in ("agent", "verifier"):
            path = directory / f"{role}-resources.json"
            if path.exists():
                receipt = json.loads(path.read_bytes())
                receipt["remaining_containers"] = project_ids(receipt["project"])
                path.write_text(json.dumps(receipt, indent=2) + "\n")
                if receipt["remaining_containers"]:
                    raise RuntimeError(f"Harbor left {role} containers behind")
            elif result.verifier_result is not None:
                raise RuntimeError(f"Missing {role} resource receipt")
    if "one_of" in overlay:
        # Read-only review metadata. Harbor still collects every listed path.
        contract = {
            "task": result.task_name,
            "checksum": result.task_checksum,
            "paths": trial_artifacts,
            "one_of": overlay["one_of"],
        }
        (directory / "export-contract.json").write_text(json.dumps(contract, indent=2))
    if result.verifier_result is None:
        raise SystemExit(2)
    if agent == "worker-control":
        proof = json.loads((directory / "control-transfer.json").read_text())
        worker = directory / "agent/worker"
        setup = json.loads((worker / "tool-001.result.json").read_text())
        (record_path,) = (worker / "checks").glob("c*.json")
        control_probe.validate(task, setup, json.loads(record_path.read_text()), proof)
        if result.exception_info or result.verifier_result.rewards != {"reward": 0}:
            raise RuntimeError(
                "Scripted control transfer or expected negative reward failed"
            )
    if agent in ("oracle", "nop", "mini-control", *(c + "-control" for c in CLIENTS)) and (
        result.exception_info
        or result.verifier_result.rewards != {"reward": int(agent == "oracle")}
    ):
        raise SystemExit(3)


if __name__ == "__main__":
    asyncio.run(main())
