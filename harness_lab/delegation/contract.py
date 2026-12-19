"""Identity, rendering and validation of a receiving assignment before registration."""

import re
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded
from harness_lab.delegation.conditions import parse_conditions
from harness_lab.tools import static_review
from harness_lab.verification.plan import validate_plan


def public_contract_id(snapshot_id, brief, *, public_conditions=None, tool_profile=None):
    if not isinstance(brief, str):
        raise ValueError("Invalid public brief")
    condition = (
        parse_conditions(public_conditions) if public_conditions is not None else None
    )
    return _contract_id(snapshot_id, brief, condition, tool_profile)


def _contract_id(snapshot_id, brief, condition, tool_profile):
    identity = {"snapshot_id": snapshot_id, "brief_sha256": digest(brief.encode())}
    if condition is not None:
        identity["public_conditions"] = condition.contract()
    if tool_profile is not None:
        if tool_profile != static_review.PROFILE:
            raise ValueError("Unknown tool profile")
        identity["tool_profile"] = tool_profile
    return digest(encoded(identity))


def task_text(brief, snapshot, apprentice_notes=False, *, public_conditions=None, tool_profile=None):
    """Render the public assignment for preview with the same rules as registration."""
    condition = (
        parse_conditions(public_conditions) if public_conditions is not None else None
    )
    return render_task(brief, snapshot, apprentice_notes, condition, tool_profile)


def render_task(brief, snapshot, apprentice_notes, condition, tool_profile=None):
    contract = snapshot["contract"]
    if tool_profile is not None:
        if tool_profile != static_review.PROFILE or condition is None:
            raise ValueError("Invalid static review")
        (check,) = condition.checks
        return "\n".join([
            brief.rstrip("\n"), "", f"## {tool_profile}", "",
            "Use read_file to inspect these read-only inputs (SHA-256 of complete files):",
            *(f"- {name}  {sha}" for name, sha in sorted(contract["inputs"].items())),
            "", f"Use write_file for review.json only. It must be {check.description()}.",
            "The Verifier repeats the same structure check after finish_attempt.",
            "No shell, code execution or other checks are available.", "",
        ])
    lines = [
        brief.rstrip("\n"),
        "",
        "## Edit scope",
        "",
        "Only the listed paths may be added, modified, or deleted; no other file changes are accepted.",
        "",
    ]
    lines += [f"- editable: {name}" for name in contract["allowed_write_paths"]]
    read_only = sorted(set(contract["inputs"]) - set(contract["allowed_write_paths"]))
    if read_only:
        lines.append("")
        lines.append("All other supplied files are read-only:")
        lines += [f"- read-only: {name}" for name in read_only]
    else:
        lines.append("")
        lines.append("All other supplied files are read-only.")
    if apprentice_notes:
        lines += [
            "", "## Apprentice notebook", "",
            "Read SUBAGENTS.md for this repository's working notes. The task brief"
            " and enforced edit scope govern this assignment; notes are advisory"
            " and may be incomplete or stale.",
        ]
        if "SUBAGENTS.md" in contract["allowed_write_paths"]:
            lines.append(
                "You may propose a concise notebook revision when this task gives"
                " useful new evidence. Keep it relevant to future work and identify"
                " the proposed revision in your handoff. Revisions require outer"
                " review before use in later jobs. No revision is required."
            )
    if condition is not None:
        lines.extend(condition.brief_lines())
    return "\n".join(lines) + "\n"


def validate_budget(seconds, reserve):
    if type(seconds) is not int or not 30 <= seconds <= 600:
        raise ValueError("Invalid delegated task ceiling")
    if type(reserve) is not int or not 5 <= reserve <= min(120, seconds // 2):
        raise ValueError("Invalid independent verification reserve")


def validate_specification(specification):
    """Check the outer contract independently of the operator runtime."""
    if isinstance(specification, dict) and "recipe_task" in specification:
        raise ValueError(
            "recipe_task was retired. Choose a recipe_id using docs/delegate-preparation.md"
        )
    required = {
        "recipe_id",
        "label",
        "input_files",
        "allowed_write_paths",
        "brief",
        "task_seconds",
        "verification_seconds",
        "checks",
        "check_files",
        "admission",
    }
    if (
        not isinstance(specification, dict)
        or not required <= set(specification)
        or set(specification) - required - {
            "checkpoint_progress", "apprentice_notes",
            "public_conditions", "tool_profile",
        }
    ):
        raise ValueError("Invalid outer job specification")
    s = specification
    if not isinstance(s["recipe_id"], str) or not 1 <= len(s["recipe_id"]) <= 120:
        raise ValueError("Invalid recipe_id")
    if type(s.get("checkpoint_progress", False)) is not bool:
        raise ValueError("checkpoint_progress must be a boolean")
    notes_enabled = s.get("apprentice_notes", False)
    if type(notes_enabled) is not bool:
        raise ValueError("apprentice_notes must be a boolean")
    if not isinstance(s["label"], str) or not 1 <= len(s["label"]) <= 120:
        raise ValueError("Invalid job label")
    if not isinstance(s["brief"], str) or not 1 <= len(s["brief"].encode()) <= 32768:
        raise ValueError("Invalid public brief")
    validate_budget(s["task_seconds"], s["verification_seconds"])
    admission = s["admission"]
    if not isinstance(admission, dict) or admission.get("approved") is not True:
        raise ValueError("Outer public-contract admission required")
    # These are outer-owned attestations, not candidate-provided claims. The
    # experimental mode records absent pre-review honestly; application still
    # requires independent acceptance and the exact source/write-policy match.
    mode = admission.get("mode", "blind_reviewed")
    if mode == "outer_only_experimental":
        if set(admission) != {
            "approved", "mode", "public_contract_sha256", "reason"
        } or not isinstance(admission.get("reason"), str) or not (
            admission["reason"].strip() and len(admission["reason"]) <= 2000
        ):
            raise ValueError("Experimental admission requires an explicit reason and no blind evidence")
    elif mode == "blind_reviewed":
        for key in ("blind_review", "sealed_solution"):
            entry = admission.get(key, {})
            if set(entry) != {"path", "sha256"} or digest(Path(entry["path"]).read_bytes()) != entry["sha256"]:
                raise ValueError("Missing or changed blind admission evidence")
    else:
        raise ValueError("Unsupported delegated admission mode")
    plan = validate_plan({"version": 1, "checks": s["checks"]})
    condition = parse_conditions(s.get("public_conditions", {}))
    if "tool_profile" in s:
        if (
            s["tool_profile"] != static_review.PROFILE
            or s["allowed_write_paths"] != [static_review.ANSWER]
            or condition is None
            or condition.contract().keys() != {"json-fields"}
            or condition.checks[0].rule["path"] != static_review.ANSWER
            or s["checks"] or s["check_files"] or notes_enabled or s.get("checkpoint_progress")
        ):
            raise ValueError("Static review requires only a json-fields check on a new review.json")
    if condition is not None:
        public = [check.verifier_check() for check in condition.checks]
        plan = validate_plan({"version": 1, "checks": public + plan["checks"]})
    if not isinstance(s["check_files"], dict) or len(s["check_files"]) > 32:
        raise ValueError("Invalid private check selection")
    for name in s["check_files"]:
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]+\.(py|json|txt)", name)
            or name == "checks.json"
        ):
            raise ValueError("Invalid private check filename")
    return plan, condition


def validate_public_scope(s, snapshot, condition):
    contract = snapshot["contract"]
    if "tool_profile" in s and contract["base"].get(static_review.ANSWER) is not None:
        raise ValueError("Static review requires a new review.json")
    if s.get("apprentice_notes", False):
        if "SUBAGENTS.md" not in contract["inputs"]:
            raise ValueError("Enabled apprentice notes require SUBAGENTS.md as an explicit input")
    elif "SUBAGENTS.md" in contract["base"]:
        raise ValueError("Disabled apprentice notes require omitting SUBAGENTS.md from inputs and writes")
    if condition is not None:
        for check in condition.checks:
            if check.rule["path"] not in contract["allowed_write_paths"]:
                raise ValueError(f"{check.name} path must be an allowed write path")
    if s["admission"].get("public_contract_sha256") != _contract_id(
        snapshot["snapshot_id"], s["brief"], condition, s.get("tool_profile")
    ):
        raise ValueError("Admission describes a different public contract")
