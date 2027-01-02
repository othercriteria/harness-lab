"""One bounded coding trial, followed by independent isolated verification."""

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from harness_lab.bounded_diff import DiffView
from harness_lab.context.observations import ObservationHistory
from harness_lab.inference.sampling import validate_sampling
from harness_lab.runtime import sandbox
from harness_lab.runtime.cli import add_selection
from harness_lab.runtime.control import (
    RunCancelled,
    UnsafeCleanup,
    cancellation,
    deadline,
)
from harness_lab.runtime.paths import RUNS_ROOT
from harness_lab.runtime.protocol import (
    WORKER_HARNESS,
    admit_tasks,
    load_protocol,
    protocols,
    reject_retired_options,
    require_task_protocol,
    tasks,
)
from harness_lab.runtime.sandbox import Runtime, write_json
from harness_lab.runtime.sources import copy_package, manifest

ENTRY_STARTED = float(os.environ.get("HARNESS_DISPATCH_MONOTONIC", time.monotonic()))
PROJECT = Path(__file__).resolve().parents[2]
GRADE = """
import io,json,sys,unittest
sys.path.insert(0, '/workspace')
suite=unittest.defaultTestLoader.discover('/evaluation', pattern='test_*.py')
log=io.StringIO()
result=unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
print(json.dumps({'passed':result.wasSuccessful(), 'tests_run':result.testsRun,
                  'skipped':len(result.skipped), 'failures':len(result.failures),
                  'errors':len(result.errors), 'log':log.getvalue()}))
"""


def freeze(output, task, *, task_name):
    inputs = output / "inputs"
    inputs.mkdir()
    shutil.copytree(task, inputs / "task", ignore=shutil.ignore_patterns("__pycache__"))
    (inputs / "scripts").mkdir()
    for path in (PROJECT / "scripts").glob("*.py"):
        shutil.copyfile(path, inputs / "scripts" / path.name)
    copy_package(PROJECT, inputs, task_names=[task_name])
    shutil.copytree(PROJECT / "configs", inputs / "configs")
    for name in ("uv.lock", "pyproject.toml", "flake.lock"):
        shutil.copyfile(PROJECT / name, inputs / name)
    write_json(output / "inputs.json", manifest(inputs))
    return inputs


def verify(runtime, workspace, task, output, remaining):
    metadata = json.loads((task / "task.json").read_text())
    if metadata.get("kind") == "delegated-repository":
        from harness_lab.verification.delegated import verify as verify_delegated

        return verify_delegated(runtime, workspace, task, output, remaining)
    if metadata.get("kind") == "git-backport":
        from harness_lab.verification.git import verify as verify_git

        return verify_git(runtime, workspace, task, output, remaining)
    if metadata.get("kind") == "antt-proof":
        from harness_lab.task_graders.reservation import verify as verify_reservation

        return verify_reservation(runtime, workspace, task, output, remaining)
    if metadata.get("kind") == "javascript-release-selection":
        from harness_lab.task_graders.release_channel import verify as verify_js

        return verify_js(runtime, workspace, task, output, remaining)
    evaluator = metadata.get("evaluator")
    if (
        evaluator is not None
        or metadata.get("origin") == "imported"
        or "upstream" in metadata
    ):
        raise ValueError("Unsupported imported evaluator; refusing fallback")
    evaluation = output / "evaluation"
    evaluation.mkdir()
    public_tests = sorted((task / "public/tests").glob("test_*.py"))
    if not public_tests or any(
        path.name == "test_acceptance.py" for path in public_tests
    ):
        raise ValueError("Canonical public tests missing or collide with private suite")
    for path in public_tests:
        shutil.copyfile(path, evaluation / path.name)
    shutil.copyfile(
        task / "private/test_acceptance.py", evaluation / "test_acceptance.py"
    )
    expected = sum(json.loads((task / "task.json").read_text())["test_counts"].values())
    with deadline(remaining):
        result, _ = runtime.sandbox(
            workspace,
            {
                "mode": "grade",
                "argv": ["/bin/python3", "-I", "-S", "-c", GRADE],
                "timeout": min(10, remaining),
            },
            output / "verification",
            evaluation=(evaluation, "/evaluation"),
        )
    decoded = json.loads(result.get("stdout", ""))
    passed = (
        result["ok"]
        and decoded["passed"]
        and decoded["tests_run"] == expected
        and decoded["skipped"] == 0
    )
    return {
        "passed": passed,
        "expected_tests": expected,
        "tests": decoded,
        "transport": result,
    }


def save_diff(before, after, path):
    names = sorted(
        {
            str(p.relative_to(root))
            for root in (before, after)
            for p in root.rglob("*")
            if p.is_file()
        }
    )
    view = DiffView()
    for name in names:
        left, right = before / name, after / name
        view.add(
            name,
            left.read_bytes() if left.is_file() else None,
            right.read_bytes() if right.is_file() else None,
        )
    path.write_text(view.render())


def configure_agent(config, limits, protocol, *, task_kind=None, harbor_workspace=None):
    """Render the frozen protocol's model-visible environment contract."""
    reject_retired_options(limits)
    config = dict(config)
    # Worker owns recovery and needs the original mutable history on every turn.
    config["context"] = {"context_class": "full"}
    config["step_limit"] = limits["step_limit"]
    config["wall_time_limit_seconds"] = limits["agent_wall_seconds"]
    if "tool_profile" in limits:
        from harness_lab.tools import static_review

        static_review.validate_protocol(limits)
        config["system_template"] = static_review.SYSTEM
        return config
    if harbor_workspace is not None:
        from harness_lab.runtime.sandbox_worker import HARBOR_COMMAND_FILE_MIB

        workspace = "/workspace"
        if harbor_workspace != workspace:
            workspace += f", an alias for {harbor_workspace}"
        config["system_template"] += (
            f"\n\nThe disposable offline task container starts each bash call in {workspace}."
            " Workspace tools take paths relative to this directory."
            " Files and /tmp persist during the attempt. Each command uses a fresh shell;"
            " its background processes are stopped before the next call. Every response must include a tool call."
            " The shell is unprivileged."
            f" Shell commands can write up to {HARBOR_COMMAND_FILE_MIB} MiB per file, including temporary files."
            " External package downloads and system installs are unavailable."
            " Use preinstalled dependencies. Look for staged wheels via"
            " PIP_FIND_LINKS when configured. Only declared artifacts transfer to a"
            " fresh verifier. Do not rely on local installs there."
        )
    else:
        config["system_template"] += (
            "\n\nWork in /workspace with the provided tools and minimal Python/Unix runtime."
            " There is no network or package installation. Every response must include"
            " a tool call. Bash commands start fresh shells in /workspace."
        )
        if limits.get("persistent_scratch", False):
            config["system_template"] += (
                " Files under /workspace and /tmp (including HOME) persist between calls"
                " within this attempt. /tmp is scratch storage, limited to 16 MiB and"
                " 2048 regular-file/directory entries; it is not submitted to the evaluator."
                " Shell variables, working-directory changes and background processes do not persist."
            )
        elif limits.get("workspace_persistence_feedback", False):
            config["system_template"] += (
                " Only file changes under /workspace persist between calls. /tmp (including HOME),"
                " shell variables, working-directory changes and background processes do not."
                " Keep reusable scratch files in /workspace."
            )
        else:
            config["system_template"] += " Workspace file changes persist."
    if limits.get("python_test_library") is not None:
        from harness_lab.runtime.python_test_library import INSTRUCTION, validate

        validate(limits["python_test_library"])
        config["system_template"] += INSTRUCTION
    node = task_kind == "javascript-release-selection"
    antt = task_kind == "antt-proof"
    if node:
        config["system_template"] += " Node.js is available as node for the JavaScript checks in the brief."
    blocker_available = limits.get("structured_finalization") or limits.get(
        "spec_blocker_exit"
    )
    if blocker_available:
        config["system_template"] += (
            "\n\nCheck that the public requirements can hold together before implementing."
            " An established blocker takes priority over implementation and test writing,"
            " except where an explicit open-problem policy permits a bounded attempt."
            " Passing examples cannot override a contradictory requirement. Investigate"
            " uncertainty; uncertainty alone is not a blocker."
        )
    if harbor_workspace is not None:
        config["instance_template"] += (
            f"\n\nAgent allowance: {limits['agent_wall_seconds']} seconds. The upstream verifier runs separately after handoff."
        )
    else:
        config["instance_template"] += (
            f"\n\nTotal task ceiling: {limits['task_wall_seconds']} seconds, including verification."
            f" Agent allowance: {limits['agent_wall_seconds']} seconds."
        )
    delegated = protocol == "delegated-v1"
    if node:
        config["instance_template"] += " Run the JavaScript checks specified in the public brief."
    elif antt:
        config["instance_template"] += " Use the standalone antt check command specified in the brief."
    elif delegated:
        config["instance_template"] += (
            " Follow the public brief's verification method and any supplied checks."
            " For documentation or static-review tasks, compare against the relevant"
            " sources and report what you inspected."
        )
    else:
        config["instance_template"] += (
            " Run the task's checks; the default Python command is"
            " python -m unittest discover -s tests."
        )
    if limits.get("work_policy_feedback", False):
        if limits.get("contract_first_checks", False):
            config["system_template"] += (
                "\n\nBefore modifying implementation, save a small rerunnable set of checks"
                " derived from the public contract and relevant interfaces. Include"
                " explicit examples, exclusions, and interacting requirements where"
                " applicable. Derive expected results independently of your proposed"
                " solution. Run these checks, then implement in small, coherent steps."
                " Prefer focused edits; rerun the checks and supplied tests."
                " Model-written checks can be wrong: inspect a failing assertion's setup"
                " and contract basis before changing code or expectations."
            )
        elif delegated:
            config["system_template"] += (
                "\n\nForm a brief checklist of the public requirements and make a scoped"
                " change. For implementation work, run supplied tests and add a small"
                " regression check when required or justified by a concrete risk. For"
                " documentation, verify claims against the relevant sources. Match"
                " verification effort to the task; report the method and remaining gaps."
                " Derive expected results from the public contract. When a check fails,"
                " inspect its setup and assumptions alongside the implementation."
            )
        else:
            config["system_template"] += (
                "\n\nForm a brief checklist of the public requirements; implement and run the"
                " supplied tests. Add regressions when required or when a specific"
                " uncovered risk warrants a small check, using"
                " expected results derived from the contract, not your implementation."
                " Do not impose expectations on explicitly excluded inputs. When a check"
                " fails, inspect both the code and the test's assumptions before changing either."
                " Save rerunnable regression tests when requested by the task."
            )
        if not delegated and not node and not antt:
            config["system_template"] += (
                " For unittest discovery, use unittest.TestCase subclasses or provide load_tests;"
                " plain pytest-style functions are not discovered. Check the reported test count."
            )
        if limits.get("evidence_audit_feedback", False):
            config["system_template"] += (
                " Before submitting, review public requirements that lack direct evidence."
                " For each selected check, identify the exact clause, implementation"
                " location, and observed result; mark unchecked claims unverified."
                " Resolve concrete discrepancies, then submit; avoid repeatedly"
                " restating already checked behavior."
            )
        else:
            config["system_template"] += (
                " Before submission, compare the final change against the requirements"
                " and observed checks. Resolve discrepancies and report remaining gaps;"
                " do not repeat checks without a concrete reason."
            )
    if limits.get("patch_edit_feedback", False):
        config["system_template"] += (
            " Initial implementations and substantial module rewrites are allowed when"
            " required. For a small follow-up fix, use patch or a Python exact-text"
            " replacement that asserts the old text occurs once, preserving unaffected"
            " lines rather than emitting the whole file again."
        )
    if limits.get("context_budget_feedback", False):
        config["system_template"] += (
            " The harness may issue one near-limit context/token notice; its counts"
            " precede the notice. Leave room for checks and the final handoff."
        )
    if limits.get("time_budget_feedback", False):
        finishing_seconds = min(60, max(5, (limits["task_wall_seconds"] + 9) // 10))
        config["system_template"] += (
            " Tool results report remaining_agent_seconds, excluding the verifier reserve."
            f" This attempt allows {limits['step_limit']} model requests and"
            f" {limits['tool_call_limit']} tool calls, including checks, checkpoints,"
            " repairs and finalization. Tool results report the calls remaining after"
            " the response's batch. Reserve calls for verification and the final handoff."
            f" With under {finishing_seconds} seconds left, prioritize an accurate final"
            " handoff over more optional work. Include unresolved work and observed failures."
            f" Bash commands are limited to {limits.get('max_command_bytes', 8192)} bytes."
        )
    if limits.get("progress_reminder") is not None:
        from harness_lab.progress.reminder import INSTRUCTION as PROGRESS_INSTRUCTION

        config["system_template"] += PROGRESS_INSTRUCTION
    if limits.get("max_tool_calls_per_response") == 1:
        config["system_template"] += (
            " Use exactly one tool call per response; each bash call requires a string command."
        )
    elif "max_tool_calls_per_response" in limits:
        config["system_template"] += (
            f" Use at most {limits['max_tool_calls_per_response']} tool calls per response;"
            " each bash call requires a string command. Split additional calls across"
            " responses. Calls in a batch execute in order; you see their results afterward."
        )
    elif limits.get("recover_tool_limit_errors", False):
        config["system_template"] += (
            " Use at most four tool calls per response; each bash call requires a string command."
            " Calls in a batch execute in order; you see their results afterward."
        )
    if limits.get("max_tool_calls_per_response", 4) > 1:
        config["system_template"] += (
            " Ordinary command/edit failures do not cancel later queued calls. Put a"
            " dependent step in a later response when you need to inspect the earlier result."
        )
    policy = limits.get("context_policy")
    if policy is not None and policy["mode"] != "none":
        config["system_template"] += (
            " Older bulky tool outputs may be replaced by historical observation metadata."
            f" The most recent {policy['keep_recent']} tool observations remain available verbatim."
            " Historical output is not the current workspace state; reread current files when needed."
        )
        if policy["mode"] == "recoverable":
            config["system_template"] += (
                " You may retrieve omitted observations with bash from read-only /observations/."
                " manifest.json lists short IDs, commands, exit status, sizes and filenames."
                " Each entry's output_file contains the displayed output; message_file"
                " contains the complete displayed tool message. Use cat, sed, grep"
                " or Python to read all or part. Nothing beyond the original output truncation"
                " is available. Retrieval uses normal tool and time budgets."
            )
    if limits.get("spec_blocker_exit", False):
        from harness_lab.tools.spec_blocker import (
            INSTRUCTION,
            OPEN_PROBLEM_INSTRUCTIONS,
        )

        if not limits.get("structured_finalization", False):
            config["system_template"] += INSTRUCTION
    if "open_problem_policy" in limits:
        from harness_lab.tools.spec_blocker import OPEN_PROBLEM_INSTRUCTIONS

        config["system_template"] += OPEN_PROBLEM_INSTRUCTIONS[
            limits["open_problem_policy"]
        ]
    if limits.get("structured_finalization", False):
        from harness_lab.tools.finish_attempt import INSTRUCTION

        config["system_template"] += INSTRUCTION
        review_policy = limits.get("fresh_context") or {}
        if review_policy.get("trigger") == "first_submission" and review_policy.get(
            "announce_review", True
        ):
            from harness_lab.context.recovery import SUBMISSION_REVIEW_INSTRUCTION

            config["system_template"] += SUBMISSION_REVIEW_INSTRUCTION
        if limits.get("terminal_semantics_feedback", False):
            from harness_lab.tools.finish_attempt import TERMINAL_SEMANTICS_INSTRUCTION

            config["system_template"] += TERMINAL_SEMANTICS_INSTRUCTION
        if limits.get("concise_finalization", False):
            from harness_lab.tools.finish_attempt import CONCISE_INSTRUCTION

            config["system_template"] += CONCISE_INSTRUCTION
    else:
        from harness_lab.tools.finish_attempt import ECHO

        config["system_template"] += (
            " When finished, submit with one bash tool call alone using exactly: "
            + ECHO
        )
    if limits.get("exact_text_edit", False):
        from harness_lab.tools.edit_file import instruction as edit_instruction

        config["system_template"] += edit_instruction(
            limits.get("whole_file_write", False)
        )
    if limits.get("whole_file_write", False):
        from harness_lab.tools.write_file import INSTRUCTION as WRITE_INSTRUCTION

        config["system_template"] += WRITE_INSTRUCTION
    if limits.get("view_image") and harbor_workspace is None:
        from harness_lab.tools.vision import INSTRUCTION as IMAGE_INSTRUCTION

        config["system_template"] += IMAGE_INSTRUCTION
    if limits.get("read_file", False):
        from harness_lab.tools.read_file import INSTRUCTION as READ_INSTRUCTION

        config["system_template"] += READ_INSTRUCTION
    if limits.get("run_checks", False):
        from harness_lab.tools.run_checks import INSTRUCTION as CHECK_INSTRUCTION

        config["system_template"] += CHECK_INSTRUCTION
    if limits.get("self_test_feedback", False):
        config["system_template"] += (
            " Keep added checks rerunnable in the workspace. Use small checks with"
            " independently initialized inputs. Give each assertion a unique label and"
            " report expected and actual values on failure. Derive expected values from"
            " the public contract, not implementation helpers or agreement between your"
            " own outputs. Run each new check before adding more. When a check fails,"
            " identify the exact assertion and inspect its setup before changing"
            " implementation or expectations. Preserve useful checks for the handoff."
        )
    if (limits.get("fresh_context") or {}).get("summary_checkpoint", False):
        from harness_lab.context.checkpoint import INSTRUCTION as CHECKPOINT_INSTRUCTION

        config["system_template"] += CHECKPOINT_INSTRUCTION
        if limits.get("checkpoint_progress", False):
            config["system_template"] += (
                " Requested checkpoints also include a concise progress report."
                " Separate implemented changes from check outcomes, unfinished work"
                " and uncertainty; reuse historical evidence citations. Reports do not"
                " certify progress, end the attempt or change any budget."
            )
    return config


def coding_success(report):
    """Combine independent coding gates before adjudication or export."""
    return (
        report["verified_correctness"]
        and report.get("delivery_correctness") is not False
        and ("write_scope" not in report or report["write_scope"]["passed"] is True)
        and ("test_delivery" not in report or report["test_delivery"]["passed"] is True)
        and report["clean_agent_completion"]
        and report["within_budget"]
        and "cancelled" not in report
        and "unsafe_cleanup" not in report
    )


def run(args):
    from harness_lab.runtime.coding_agent import IsolatedEnvironment, LocalModel
    from harness_lab.runtime.mini_bootstrap import DefaultAgent

    output = args.output.resolve()
    if not output.is_relative_to(RUNS_ROOT):
        raise ValueError("Trial output must be a fresh project bulk run directory")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    continuation = None
    if getattr(args, "continuation_case", None):
        from harness_lab.context.continuation import load_case

        if args.mode != "model":
            raise ValueError("Fixed continuation is a model experiment")
        continuation = load_case(args.continuation_case)
        if args.task is not None and args.task != continuation["task_name"]:
            raise ValueError("Continuation task differs from sealed source")
        args.task = continuation["task_name"]
        task = continuation["source_task"]
    else:
        admit_tasks([args.task], args.split)
        task = PROJECT / "tasks" / args.task
    inputs = freeze(output, task, task_name=args.task)
    task = inputs / "task"
    limits = (
        dict(continuation["limits"])
        if continuation
        else load_protocol(args.protocol, inputs)
    )
    limits["coding_harness"] = WORKER_HARNESS
    limits["seed"] = args.seed
    metadata = json.loads((task / "task.json").read_text())
    require_task_protocol(metadata, limits)
    if (
        metadata.get("origin") == "imported"
        or "upstream" in metadata
        or "evaluator" in metadata
    ):
        raise ValueError("Imported fixtures are outside this distribution")
    config = json.loads((inputs / "configs/agent.json").read_text())
    node = metadata.get("kind") == "javascript-release-selection"
    config = configure_agent(config, limits, args.protocol, task_kind=metadata.get("kind"))
    if continuation:
        config["system_template"] = "{{original_system}}"
        config["instance_template"] = "{{task}}"
    policy = limits.get("context_policy")
    sampling = json.loads(args.sampling.read_text()) if args.sampling else {}
    validate_sampling(sampling)
    write_json(output / "agent-config.json", config)
    write_json(output / "sampling.json", sampling)
    sandbox.WORKER = inputs / "harness_lab/runtime/sandbox_worker.py"
    report = {
        "task": args.task,
        "split": args.split,
        "seed": args.seed,
        "mode": args.mode,
        "human_interventions": 0,
        "model": args.model,
        "origin": args.origin,
        "limits": limits,
        "fixture": manifest(task),
        "task_provenance": {
            "origin": metadata.get("origin", "authored"),
            "upstream": metadata.get("upstream"),
        },
        "canonical_correctness": False,
        "behavioral_correctness": None,
        "verified_correctness": False,
        "clean_agent_completion": False,
        "within_budget": False,
        "success": False,
        "limitations": [
            metadata.get("origin", "authored").capitalize()
            + " "
            + args.split
            + " fixture; small sample, not a general benchmark",
            "Warm ready server; model load excluded and reported by lifecycle owner",
            "Verifier is host-isolated but not an adversarial anti-cheating evaluator",
        ],
    }
    if "allowed_write_paths" in metadata:
        report["write_scope"] = {
            "allowed_write_paths": metadata["allowed_write_paths"],
            "passed": None,
            "error": "File scope check did not complete",
        }
    if args.task == "tabreport-diff" and metadata.get("kind") == "repository-feature":
        report["test_delivery"] = {
            "status": "unavailable", "passed": None, "error": "Discovery did not run"
        }
    started = ENTRY_STARTED
    end = started + limits["task_wall_seconds"]
    workspace = output / "workspaces/0000"
    if continuation:
        from harness_lab.context.continuation import copy_initial_tree

        copy_initial_tree(continuation["directory"] / "workspace", workspace)
    else:
        shutil.copytree(task / "public", workspace)
    checkers = []
    if metadata.get("kind") == "delegated-repository":
        # Never expose a whole directory or any private evaluator files.
        for name in ("memo_length.py", "json_fields.py", "json_fields.json"):
            checker = task / "public-conditions" / name
            if checker.is_file():
                checkers.append(checker)
    runtime = Runtime(
        python_test_library=limits.get("python_test_library"),
        library_catalog=inputs / "configs/python-test-libraries.json",
        node=node,
        public_checkers=checkers,
    )
    if metadata.get("kind") == "antt-proof":
        from harness_lab.task_graders.reservation import Guest

        runtime.antt = Guest(task / "public/Lib.antt", output)
    if metadata.get("kind") == "git-backport" and not continuation:
        from harness_lab.verification.git_task import prepare

        bootstrap = output / "git-bootstrap"
        bootstrap.mkdir()
        bootstrap_input = bootstrap / "workspaces/0000"
        shutil.copytree(task / "public", bootstrap_input)
        with cancellation(), deadline(end - time.monotonic()):
            prepared = prepare(runtime, bootstrap_input, task, bootstrap)
        # Preserve bootstrap receipts; model scratch starts at generation0000.
        shutil.copytree(prepared, workspace, dirs_exist_ok=True)
    env = IsolatedEnvironment(
        runtime,
        workspace,
        output,
        limits["tool_timeout_seconds"],
        limits["tool_call_limit"],
        max_command_bytes=limits["max_command_bytes"],
        spec_blocker_exit=limits.get("spec_blocker_exit", False),
        structured_finalization=limits.get("structured_finalization", False),
        exact_text_edit=limits.get("exact_text_edit", False),
        whole_file_write=limits.get("whole_file_write", False),
        persistent_scratch=limits.get("persistent_scratch", False),
        read_file=limits.get("read_file", False),
        deduplicate_file_reads=limits.get("deduplicate_file_reads", False),
        run_checks=limits.get("run_checks", False),
        review_fields=limits.get("review_fields"),
    )
    history = ObservationHistory
    model_type = LocalModel
    if limits.get("view_image") and args.mode == "model":
        from harness_lab.runtime.ladder_images import Decoder
        from harness_lab.runtime.protocol import ladder_profile
        from harness_lab.tools import vision

        if not args.vision_profile or continuation:
            raise ValueError("Image trials require a configured ladder vision profile")
        profile = ladder_profile(args.vision_profile, limits, inputs)
        if profile["artifact"]["id"] != args.model:
            raise ValueError("Vision model differs from configured profile")

        class VisionModel(vision.ImageRequests, LocalModel):
            pass

        model_type = VisionModel
        history = vision.ImageHistory
        env.image_decoder = Decoder(runtime, output)
        env.extra_actions = {vision.NAME: vision.action}
    if args.mode == "reference":
        from harness_lab.runtime.reference_model import ReferenceModel

        model = ReferenceModel(task, args.origin, args.model, sampling, limits, output)
    else:
        model = model_type(args.origin, args.model, sampling, limits, output)
    model.tool_environment = env
    if getattr(args, "prefix_warmup_receipt", None):
        if args.mode != "model":
            raise ValueError("Prefix warm-up is only meaningful for model trials")
        model.prefix_warmup = json.loads(args.prefix_warmup_receipt.read_text())
        write_json(output / "prefix-warmup-receipt.json", model.prefix_warmup)
        report["prefix_warmup"] = {
            "receipt": "prefix-warmup-receipt.json",
            "scope": "full initial public prompt; repeated-task ready-server timing",
            "cost_in_task_seconds": False,
            "cache_evidence": "prefix-warmup-usage.json when first response completed",
        }
    if policy is not None:
        model.history = history(
            output,
            policy,
            expose_ids=limits.get("structured_finalization", False),
            call_limit=limits["tool_call_limit"],
        )
        env.history = model.history
        if policy["mode"] == "recoverable":
            env.observations = model.history.root
    if limits.get("fresh_context") is not None:
        from harness_lab.context.recovery import FreshContext

        model.fresh_context = FreshContext(
            output, limits["fresh_context"], env, model=model
        )
        env.fresh_context = model.fresh_context
    if limits.get("progress_reminder") is not None:
        from harness_lab.progress.reminder import ProgressReminder

        model.progress_reminder = ProgressReminder(output, limits, env)
    if continuation:
        from harness_lab.context.continuation import ContinuationAgent, seed_attempt

        seed_attempt(continuation, model, env, args.continuation_arm)
        agent = ContinuationAgent(
            model,
            env,
            continuation=continuation,
            **config,
            output_path=output / "trajectory.json",
        )
        report["continuation"] = json.loads((output / "continuation.json").read_text())
        report["limitations"].append(
            "Controlled fixed-world continuation with historical spent counters; not a whole-task time or reliability estimate"
        )
    else:
        agent = DefaultAgent(
            model, env, **config, output_path=output / "trajectory.json"
        )
    try:
        with cancellation():
            agent_started = time.monotonic()
            try:
                budget = min(
                    limits["agent_wall_seconds"],
                    end - time.monotonic() - limits["verification_reserve_seconds"],
                )
                if limits.get("time_budget_feedback", False):
                    env.agent_deadline = time.monotonic() + budget
                    model.agent_deadline = env.agent_deadline
                    if model.fresh_context is not None:
                        model.fresh_context.start(env.agent_deadline, budget)
                    if model.progress_reminder is not None:
                        model.progress_reminder.start(env.agent_deadline, budget)
                with deadline(budget):
                    from harness_lab.context.initial_repository import build_task

                    if continuation:
                        prefix = json.loads(
                            (
                                continuation["directory"] / "outer-prefix.json"
                            ).read_text()
                        )
                        task_text, initial = prefix[1]["content"], None
                    else:
                        task_text, initial = build_task(
                            task, limits.get("initial_repository")
                        )
                    if initial is not None:
                        write_json(output / "initial-repository.json", initial)
                        (output / "initial-task.txt").write_text(task_text)
                    outcome = agent.run(
                        task_text,
                        **(
                            {"original_system": prefix[0]["content"]}
                            if continuation
                            else {}
                        ),
                    )
                report["agent_outcome"] = outcome
                if (
                    limits.get("spec_blocker_exit", False)
                    and env.spec_blocker_claim is not None
                ):
                    report["spec_blocker_claim"] = env.spec_blocker_claim
                report["clean_agent_completion"] = (
                    outcome.get("exit_status") == "Submitted"
                )
            except Exception as error:
                report["agent_error"] = {
                    "type": type(error).__name__,
                    "message": str(error),
                }
            report["agent_wall_seconds"] = time.monotonic() - agent_started
            verify_started = time.monotonic()
            try:
                if "allowed_write_paths" in metadata:
                    from harness_lab.verification.write_scope import check

                    report["write_scope"] = check(
                        task / "public", env.workspace, metadata["allowed_write_paths"]
                    )
                    if report["write_scope"]["passed"] is None:
                        raise ValueError(report["write_scope"]["error"])
                report["verification"] = verify(
                    runtime, env.workspace, task, output, end - time.monotonic()
                )
                report["canonical_correctness"] = report["verification"]["passed"]
                if metadata.get("kind") == "git-backport":
                    report["delivery_correctness"] = report["verification"]["delivery"][
                        "passed"
                    ]
                if limits.get("behavioral_gate"):
                    from harness_lab.verification.behavioral import verify_behavior

                    if metadata.get("kind") == "git-backport":
                        report["behavioral_verification"] = report["verification"][
                            "behavioral"
                        ]
                    else:
                        with deadline(end - time.monotonic()):
                            report["behavioral_verification"] = verify_behavior(
                                runtime, env.workspace, args.task, output / "behavioral",
                                revision=limits["behavioral_gate"],
                            )
                    report["behavioral_correctness"] = report[
                        "behavioral_verification"
                    ]["passed"]
                    write_json(
                        output / "behavioral-verification.json",
                        report["behavioral_verification"],
                    )
            except Exception as error:
                report["verification_error"] = {
                    "type": type(error).__name__,
                    "message": str(error),
                }
            if "test_delivery" in report:
                from harness_lab.verification.test_delivery import check as check_tests

                try:
                    report["test_delivery"] = check_tests(
                        runtime, env.workspace, task / "public",
                        metadata["test_counts"]["public"], output, end - time.monotonic(),
                    )
                except Exception as error:
                    report["test_delivery"]["error"] = f"{type(error).__name__}: {error}"
            report["verification_wall_seconds"] = time.monotonic() - verify_started
    except UnsafeCleanup as error:
        report["unsafe_cleanup"] = str(error)
    except RunCancelled as error:
        report["cancelled"] = str(error)
    finally:
        report["task_wall_seconds"] = time.monotonic() - started
        report["within_budget"] = (
            report["task_wall_seconds"] <= limits["task_wall_seconds"]
        )
        report["verified_correctness"] = report["canonical_correctness"] and (
            not limits.get("behavioral_gate")
            or report["behavioral_correctness"] is True
        )
        report["success"] = coding_success(report)
        if limits.get("spec_blocker_exit", False):
            from harness_lab.tools.spec_blocker import finalize_report

            finalize_report(report)
        if limits.get("structured_finalization", False):
            from harness_lab.tools.finish_attempt import compact_handoff

            report["final_handoff"] = (
                compact_handoff(env.final_handoff) if env.final_handoff else None
            )
            report["clean_agent_halt"] = report.get("agent_outcome", {}).get(
                "exit_status"
            ) in ("Submitted", "Blocked") and not any(
                key in report for key in ("agent_error", "cancelled", "unsafe_cleanup")
            )
            if report.get("agent_outcome", {}).get("exit_status") == "Blocked":
                report["task_adjudication"] = {
                    "status": "pending_outer_rubric",
                    "correct": None,
                    "authority": "separate trusted evaluator/reviewer; model claim is not a verdict",
                }
                report["verified_correctness"] = False
                report["success"] = False
        if metadata.get("kind") == "delegated-repository":
            from harness_lab.verification.delegated import pending_review

            pending_review(report)
        report["final_workspace"] = str(env.workspace)
        report["usage"] = model.serialize()["info"]["local_model"]
        report["tool_calls"] = env.calls
        if env.read_file:
            report["read_usage"] = env.read_usage.summary()
        if continuation:
            spent = report["continuation"]["spent_counters"]
            report["continuation_usage"] = {
                "model_calls": model.calls - spent["model_calls_already_spent"],
                "tool_calls": env.calls - spent["tool_calls_already_spent"],
                "completion_tokens": model.completion_tokens
                - spent["completion_tokens_already_spent"],
                "prompt_tokens": model.prompt_tokens
                - spent["prompt_tokens_already_spent"],
                "scope": "New continuation usage only; ordinary usage/tool_calls fields include historical spent counters.",
            }
        report["runtime"] = runtime.manifest
        report["agent_source_sha256"] = hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest()
        agent.save(output / "trajectory.json")
        unsafe_inventory = (
            "write_scope" in report and report["write_scope"]["passed"] is None
        )
        try:
            if unsafe_inventory:
                raise ValueError("No safe submission inventory for patch review")
            save_diff(task / "public", env.workspace, output / "changes.diff")
        except Exception as error:
            # Display packaging must not withhold the terminal/cleanup evidence.
            # Complete source bytes remain in the isolated workspace generation.
            report["diff_error"] = {"type": type(error).__name__, "message": str(error)}
            report["success"] = False
        if limits.get("structured_finalization", False):
            write_json(
                output / "finalization-review.json",
                {
                    "source": "outer-harness",
                    "model_handoff": "final-handoff.json"
                    if env.final_handoff
                    else None,
                    "changes_diff_sha256": None
                    if report.get("diff_error")
                    else hashlib.sha256(
                        (output / "changes.diff").read_bytes()
                    ).hexdigest(),
                    "final_workspace_manifest": None
                    if unsafe_inventory
                    else manifest(env.workspace),
                    **{
                        key: report[key] for key in ("write_scope", "test_delivery")
                        if key in report
                    },
                    "canonical_correctness": report["canonical_correctness"],
                    "behavioral_correctness": report["behavioral_correctness"],
                    "verified_correctness": report["verified_correctness"],
                    "note": "Diff and evaluator outcomes are independent of model claims; full raw results retained separately.",
                },
            )
        write_json(output / "summary.json", report)
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "task",
                    "mode",
                    "success",
                    "canonical_correctness",
                    "clean_agent_completion",
                    "task_wall_seconds",
                )
            }
        )
    )
    return 2 if "unsafe_cleanup" in report else (0 if report["success"] else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_selection(parser, "--task", "task", tasks)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=["model", "reference"], default="model")
    parser.add_argument("--origin", default="http://127.0.0.1:18080")
    parser.add_argument("--vision-profile")
    parser.add_argument("--model", default="local-pilot")
    parser.add_argument("--sampling", type=Path)
    parser.add_argument("--prefix-warmup-receipt", type=Path)
    add_selection(parser, "--protocol", "protocol", protocols, default="mvp")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--continuation-case", type=Path)
    parser.add_argument(
        "--continuation-arm", choices=["full", "restored", "fresh"], default="restored"
    )
    parser.add_argument(
        "--split", choices=["development", "reserved"], default="development"
    )
    args = parser.parse_args()
    if not args.task and not args.continuation_case:
        parser.error("--task or --continuation-case is required")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
