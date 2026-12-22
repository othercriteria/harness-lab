"""Explicit experiment budgets and task split admission, independent of model code."""

import json
from pathlib import Path

from harness_lab.call_budget import MAX_CALLS
from harness_lab.inference.sampling import validate_sampling
from harness_lab.runtime.paths import RUNS_ROOT as RUNS_ROOT

MINI_VERSION = "3.1.0"
WORKER_HARNESS = f"mini-swe-agent=={MINI_VERSION}"

PROJECT = Path(__file__).resolve().parents[2]


RETIRED_OPTIONS_SOURCE_COMMIT = "7ab9ff805a86d9587393a7c20ee436ace793563b"


def remaining_completion_tokens(model):
    """Subtract confirmed usage and reservations for calls lacking final usage."""
    return (
        model.limits["total_completion_token_limit"]
        - model.completion_tokens
        - getattr(model, "interrupted_token_reserve", 0)
    )


def retired_options(data):
    """False split metadata is inert; activating either retired path is refused."""
    return [
        name
        for name in ("handoff_phase", "split_finalization")
        if name in data and (name != "split_finalization" or data[name] is not False)
    ]


def reject_retired_options(data):
    retired = retired_options(data)
    if retired:
        raise ValueError(
            f"Retired harness options: {', '.join(retired)}. "
            f"Inspect the public source with `git show {RETIRED_OPTIONS_SOURCE_COMMIT}:scripts/protocol.py`. "
            "See SNAPSHOT.md for the scope of the public history. "
            "Exact replay requires the run's archived frozen runtime and inputs."
        )


def profiles():
    return sorted(json.loads((PROJECT / "configs/servers.json").read_text()))


def tasks(root=PROJECT):
    """One live catalog for pilot selection, admission and fixture checks."""
    return sorted(p.parent.name for p in (root / "tasks").glob("*/task.json"))


def protocols():
    configs = PROJECT / "configs"
    legacy = ["mvp"] if (configs / "pilot.json").is_file() else []
    return legacy + sorted(
        p.stem
        for p in (configs / "protocols").glob("*.json")
        if not retired_options(json.loads(p.read_text()))
    )


def load_protocol(name, root=PROJECT):
    path = root / (
        "configs/pilot.json" if name == "mvp" else f"configs/protocols/{name}.json"
    )
    if name != "mvp" and (
        not name or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in name)
    ):
        raise ValueError("Invalid protocol name")
    return validate_protocol(json.loads(path.read_text()))


def validate_protocol(data):
    """Apply runtime defaults and checks to a freshly decoded protocol."""
    from harness_lab.tools import static_review

    reject_retired_options(data)
    # The template's version labels its historical study. Active runs use the
    # checkout's locked runtime, also checked at import and package admission.
    data["coding_harness"] = WORKER_HARNESS
    static_review.validate_protocol(data)
    data.setdefault("tool_call_limit", 24)
    data.setdefault("seed", 42)
    data.setdefault("max_command_bytes", 8192)
    if (
        type(data["max_command_bytes"]) is not int
        or not 8192 <= data["max_command_bytes"] <= 32768
    ):
        raise ValueError("Invalid max_command_bytes")
    if type(data.get("workspace_persistence_feedback", False)) is not bool:
        raise ValueError("Invalid workspace_persistence_feedback")
    for flag in (
        "work_policy_feedback",
        "contract_first_checks",
        "patch_edit_feedback",
        "context_budget_feedback",
        "evidence_audit_feedback",
        "self_test_feedback",
        "spec_blocker_exit",
        "structured_finalization",
        "concise_finalization",
        "terminal_semantics_feedback",
        "exact_text_edit",
        "plain_tool_observations",
        "require_tool_call",
        "native_checkpoint_cap",
        "whole_file_write",
        "persistent_scratch",
        "shared_evidence",
        "read_file",
        "view_image",
        "deduplicate_file_reads",
        "run_checks",
        "interrupt_repeated_reasoning",
        "inline_reasoning_repetition",
        "preloop_recovery",
    ):
        if type(data.get(flag, False)) is not bool:
            raise ValueError(f"Invalid {flag}")
    copies = data.get("paragraph_repetition_min_copies", 6)
    if type(copies) is not int or copies not in (3, 6):
        raise ValueError("Expected 3 or 6 repeated paragraphs")
    if not data.get("interrupt_repeated_reasoning") and (
        data.get("inline_reasoning_repetition")
        or data.get("preloop_recovery")
        or "paragraph_repetition_min_copies" in data
    ):
        raise ValueError("Reasoning recovery requires streaming detection")
    if data.get("view_image") and (
        not data.get("read_file")
        or not data.get("context_policy")
        or "tool_profile" in data
    ):
        raise ValueError("view_image requires read_file and measured Worker context")
    if data.get("read_file", False) and not data.get("structured_finalization", False):
        raise ValueError("read_file requires structured_finalization")
    if data.get("run_checks", False) and not (
        data.get("structured_finalization", False)
        and data.get("shared_evidence", False)
        and data.get("context_policy") is not None
    ):
        raise ValueError(
            "run_checks requires structured finalization and shared observation evidence"
        )
    if data.get("deduplicate_file_reads", False) and not (
        data.get("read_file", False) and data.get("context_policy") is not None
    ):
        raise ValueError(
            "deduplicate_file_reads requires read_file and observation history"
        )
    if data.get("shared_evidence", False) and not data.get(
        "structured_finalization", False
    ):
        raise ValueError("shared_evidence requires structured_finalization")
    if data.get("exact_text_edit", False):
        if not data.get("structured_finalization", False):
            raise ValueError("exact_text_edit requires structured_finalization")
    if data.get("whole_file_write", False) and not data.get(
        "structured_finalization", False
    ):
        raise ValueError("whole_file_write requires structured_finalization")
    if data.get("concise_finalization", False) and not data.get(
        "structured_finalization", False
    ):
        raise ValueError("concise_finalization requires structured_finalization")
    if data.get("terminal_semantics_feedback", False) and not data.get(
        "structured_finalization", False
    ):
        raise ValueError("terminal_semantics_feedback requires structured_finalization")
    if "open_problem_policy" in data:
        if data["open_problem_policy"] not in (
            "report_blocker",
            "attempt_within_budget",
        ):
            raise ValueError("Unknown open_problem_policy")
        if not (
            data.get("spec_blocker_exit", False)
            or data.get("structured_finalization", False)
        ):
            raise ValueError(
                "open_problem_policy requires spec_blocker_exit or structured_finalization"
            )
    if data.get("self_test_feedback", False) and not data.get(
        "work_policy_feedback", False
    ):
        raise ValueError("self_test_feedback requires work_policy_feedback")
    if data.get("contract_first_checks", False) and not data.get(
        "work_policy_feedback", False
    ):
        raise ValueError("contract_first_checks requires work_policy_feedback")
    if data.get("evidence_audit_feedback", False) and not data.get(
        "work_policy_feedback", False
    ):
        raise ValueError("evidence_audit_feedback requires work_policy_feedback")
    if (
        data.get("context_budget_feedback", False)
        and data.get("context_policy") is None
    ):
        raise ValueError("context_budget_feedback requires measured context_policy")
    if "reasoning_budget_tokens" in data:
        value = data["reasoning_budget_tokens"]
        if type(value) is not int or not 1 <= value <= 32768:
            raise ValueError("Invalid reasoning_budget_tokens")
    if "reasoning_deadline" in data:
        from harness_lab.inference.reasoning_deadline import validate

        validate(data["reasoning_deadline"])
        if (
            "reasoning_budget_tokens" not in data
            or data.get("time_budget_feedback") is not True
        ):
            raise ValueError(
                "reasoning_deadline requires native thinking and time feedback"
            )
    if "initial_repository" in data:
        from harness_lab.context.initial_repository import validate

        validate(data["initial_repository"])
    if "python_test_library" in data:
        from harness_lab.runtime.python_test_library import validate

        validate(data["python_test_library"])
    if "review_reasoning_only" in data:
        from harness_lab.inference.phase import validate

        validate(data)
    if "max_tool_calls_per_response" in data:
        value = data["max_tool_calls_per_response"]
        if type(value) is not int or not 1 <= value <= 8:
            raise ValueError(
                "max_tool_calls_per_response must be an integer from 1 to 8"
            )
    for key in (
        "task_wall_seconds",
        "agent_wall_seconds",
        "verification_reserve_seconds",
        "step_limit",
        "tool_call_limit",
        "max_completion_tokens_per_request",
        "total_completion_token_limit",
        "tool_timeout_seconds",
        "request_timeout_seconds",
        "context_capacity_tokens",
    ):
        if type(data[key]) is not int or data[key] <= 0:
            raise ValueError(f"Expected positive integer {key}")
    if (
        data["agent_wall_seconds"] + data["verification_reserve_seconds"]
        > data["task_wall_seconds"]
    ):
        raise ValueError("Agent ceiling must preserve verification reserve")
    if data["max_completion_tokens_per_request"] > data["total_completion_token_limit"]:
        raise ValueError("Per-request cap exceeds total token budget")
    if data.get("behavioral_gate") not in (None, "cli-state-v1", "sqlite-ledger-case-v2", "event-ownership-v2"):
        raise ValueError("Unknown external behavioral gate")
    policy = data.get("context_policy")
    if policy is not None:
        if not isinstance(policy, dict) or set(policy) != {
            "mode",
            "keep_recent",
            "trigger_tokens",
            "safety_tokens",
        }:
            raise ValueError("Invalid context policy fields")
        if policy["mode"] not in ("none", "mask", "recoverable"):
            raise ValueError("Invalid context policy mode")
        for field, low, high in (
            ("keep_recent", 1, 64),
            ("trigger_tokens", 1, data["context_capacity_tokens"]),
            ("safety_tokens", 32, 4096),
        ):
            if type(policy[field]) is not int or not low <= policy[field] <= high:
                raise ValueError(f"Invalid context policy {field}")
        if data["tool_call_limit"] > MAX_CALLS:
            raise ValueError(
                f"Context archive supports at most {MAX_CALLS} observations"
            )
    if data.get("structured_finalization", False) and policy is None:
        raise ValueError(
            "structured_finalization requires measured context_policy and observation history"
        )
    from harness_lab.context.recovery import validate_policy

    validate_policy(data)
    from harness_lab.progress.reminder import (
        validate_policy as validate_progress_policy,
    )

    validate_progress_policy(data)
    if type(data.get("checkpoint_progress", False)) is not bool:
        raise ValueError("checkpoint_progress must be a boolean")
    if data.get("checkpoint_progress", False) and not (
        data.get("shared_evidence") is True
        and (data.get("fresh_context") or {}).get("summary_checkpoint") is True
    ):
        raise ValueError(
            "checkpoint_progress requires shared evidence and summary checkpoints"
        )
    return data


def requires_outer_adjudication(metadata):
    """Data-only admission guard; triage fixtures can never inherit ordinary scoring."""
    if not isinstance(metadata, dict):
        raise ValueError("Expected task metadata object")
    required = metadata.get("requires_outer_adjudication", False)
    if type(required) is not bool:
        raise ValueError("requires_outer_adjudication must be a boolean")
    if metadata.get("kind") == "contract-triage" and required is not True:
        raise ValueError("contract-triage requires explicit outer adjudication")
    return required


def require_task_protocol(metadata, limits):
    if "allowed_write_paths" in metadata:
        from harness_lab.delegation.artifacts import validate_writable

        if metadata.get("origin") != "authored" or metadata.get("kind") in {
            "delegated-repository",
            "git-backport",
        }:
            raise ValueError("Ladder write scope requires an authored public file tree")
        validate_writable(metadata["allowed_write_paths"])
    if metadata.get("tool_profile") != limits.get("tool_profile") or (
        "tool_profile" in limits and metadata.get("kind") != "delegated-repository"
    ):
        raise ValueError("Task and protocol tool profiles disagree")
    if limits.get("behavioral_gate") == "event-ownership-v2" and metadata.get("id") != "event-import-guided-v13":
        raise ValueError("Event ownership verification is admitted only for event-import-guided-v13")
    if (
        limits.get("behavioral_gate") == "sqlite-ledger-case-v2"
        and metadata.get("id") != "sqlite-migrations-core-guided-v8"
    ):
        raise ValueError("Ledger casing verification is admitted only for sqlite-migrations-core-guided-v8")
    if metadata.get("kind") == "delegated-repository":
        if limits.get("view_image"):
            raise ValueError("view_image is unavailable in delegated packages")
        if metadata.get("admission_status") != "admitted":
            raise ValueError("Delegated public-contract review is not complete")
        if metadata.get("requires_outer_review") is not True:
            raise ValueError("Delegated work requires separate outer review")
        if not limits.get("structured_finalization") or limits.get("behavioral_gate"):
            raise ValueError(
                "Delegated work requires structured handoff and its own checks"
            )
    if metadata.get("kind") in {"status-board", "switchyard"}:
        if limits.get("behavioral_gate") != "cli-state-v1":
            raise ValueError("Paired vision tasks require independent behavioral verification")
        if metadata["id"].endswith("-visual") != bool(limits.get("view_image")):
            raise ValueError("The view_image tool must match the fixture modality")
    if metadata.get("kind") == "inert-data-integrity":
        if metadata.get("admission_status") != "admitted":
            raise ValueError("Inert-data task blind admission is not complete")
        if limits.get("behavioral_gate"):
            raise ValueError("Inert-data tasks use their independent data verifier")
    if metadata.get("kind") == "antt-proof" and (
        limits.get("behavioral_gate") or limits.get("run_checks")
    ):
        raise ValueError("Use the reservation protocol with its standalone AnTT check")
    if metadata.get("kind") == "javascript-release-selection" and (
        limits.get("behavioral_gate") or limits.get("python_test_library")
    ):
        raise ValueError("Use the JS task protocol with its independent Node verifier")
    if metadata.get("kind") == "git-backport":
        if metadata.get("admission_status") != "admitted":
            raise ValueError("Git task blind admission is not complete")
        if limits.get("behavioral_gate") != "cli-state-v1":
            raise ValueError("Git task requires independent behavioral verification")
    if (
        requires_outer_adjudication(metadata)
        and limits.get("spec_blocker_exit") is not True
    ):
        raise ValueError(
            "This task requires an opt-in spec_blocker_exit protocol and outer rubric"
        )
    if (
        metadata.get("origin") == "imported"
        or "upstream" in metadata
        or "evaluator" in metadata
    ) and limits.get("behavioral_gate") != "cli-state-v1":
        raise ValueError("Imported task requires independent behavioral verification")


def admit_tasks(names, split, root=PROJECT):
    if split not in ("development", "reserved"):
        raise ValueError("Unknown task split")
    available = set(tasks(root))
    for name in names:
        if name not in available:
            raise ValueError(f"Unknown task: {name}")
        meta = json.loads((root / "tasks" / name / "task.json").read_text())
        if meta["split"] != split:
            raise ValueError(f"{name} is {meta['split']}, not requested {split}")


def registered_server(name, *, vision=False, root=PROJECT):
    """Resolve the same pinned vision setup for Harbor and the ladder."""
    profile = json.loads((root / "configs/servers.json").read_bytes())[name]
    if vision:
        projectors = json.loads((root / "configs/projectors.json").read_bytes())
        projector = projectors.get(name)
        if not projector or any(
            projector[key] != profile["artifact"][key] for key in ("repo", "revision", "id")
        ):
            raise ValueError("view_image requires a matching pinned projector")
        if "--no-mmproj" in profile["server_args"]:
            raise ValueError("Profile disables the image projector")
        profile["projector_artifact"] = projector
        if name == "qwen4-35b-iq4xs-32k-low-mtp2":
            # With explicit tensor placement, auto-fit cannot make room for
            # the BF16 projector and image evaluation on a 24 GiB GPU.
            profile["server_args"].extend(["--n-cpu-moe", "6"])
    return profile


def ladder_profile(name, limits, root=PROJECT):
    vision = limits.get("view_image", False)
    profile = registered_server(name, vision=vision, root=root)
    validate_sampling(profile.get("sampling"))
    if vision:
        require_server_context(profile, limits)
    return profile


def require_server_context(profile, limits):
    context = int(
        profile["server_args"][profile["server_args"].index("--ctx-size") + 1]
    )
    if context != limits["context_capacity_tokens"]:
        raise ValueError("Server context differs from protocol capacity")


def server_resources(profile):
    """Trusted server allowances; never propagated into candidate sandboxes."""
    result = {
        "memory_max_gib": 48,
        "minimum_available_gib": 48,
        "startup_timeout_seconds": 300,
        "setup_allowance_seconds": 600,
    }
    configured = profile.get("server_resources", {})
    if set(configured) - result.keys():
        raise ValueError("Unknown server resource setting")
    result.update(configured)
    for name, ceiling in (
        ("memory_max_gib", 140),
        ("minimum_available_gib", 192),
        ("startup_timeout_seconds", 1200),
        ("setup_allowance_seconds", 1800),
    ):
        if type(result[name]) is not int or not 0 < result[name] <= ceiling:
            raise ValueError(f"Invalid server resource allowance: {name}")
    if result["minimum_available_gib"] < result["memory_max_gib"]:
        raise ValueError("Server admission must cover its memory cap")
    if result["setup_allowance_seconds"] < result["startup_timeout_seconds"] + 300:
        raise ValueError("Setup allowance must cover startup and weight verification")
    return result


def campaign_timeout(limits, count, setup_seconds=600):
    # Hashing/loading/readiness plus each trial's cleanup allowance.
    return setup_seconds + count * (limits["task_wall_seconds"] + 30)
