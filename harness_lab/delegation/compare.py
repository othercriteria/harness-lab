"""Compare a ladder rung or live server profile with pinned Delegate recipes offline."""

import argparse
import json
from collections import Counter
from difflib import SequenceMatcher

from harness_lab.delegation.artifacts import encoded
from harness_lab.delegation.contract import validate_budget
from harness_lab.delegation.package import (
    PROJECT,
    catalog,
    delegated_limits,
    pinned_inputs,
    profile_dependencies,
)
from harness_lab.delegation.receipt import read
from harness_lab.inference.recovery_policy import accounting_args
from harness_lab.runtime.protocol import (
    ladder_profile,
    load_protocol,
    require_server_context,
    server_resources,
    validate_protocol,
)

# Registration replaces the task description and grading contract. Show the
# removed options (behavioral_gate, python_test_library) in the actual diff.
DESCRIPTIVE = {"protocol", "status", "success", "budget_note", "timing"}
INPUT_ERRORS = (OSError, ValueError, LookupError, TypeError, AttributeError)


def fields(before, after, prefix):
    """Show exact changed values, preserving argument order and repeated flags."""
    for key in sorted(before.keys() | after.keys()):
        left = json.dumps(before[key], sort_keys=True) if key in before else "<unset>"
        right = json.dumps(after[key], sort_keys=True) if key in after else "<unset>"
        if left == right:
            continue
        if key in {"changes", "notes", "note"}:
            yield f"{prefix}.{key} differs (descriptive text)"
        elif key == "server_args" and key in before and key in after:
            a, b = before[key], after[key]
            for tag, i, j, k, m in SequenceMatcher(
                None, a, b, autojunk=False
            ).get_opcodes():
                if tag != "equal":
                    # Keep the common flag when only its value changed.
                    if i and k and a[i - 1] == b[k - 1] and a[i - 1].startswith("--"):
                        i -= 1
                        k -= 1
                    yield f"{prefix}.{key}[{i}:{j}] {a[i:j]} -> {b[k:m]}"
        elif isinstance(before.get(key), dict) and isinstance(after.get(key), dict):
            yield from fields(before[key], after[key], f"{prefix}.{key}")
        else:
            yield f"{prefix}.{key} {left} -> {right}"


def check_recipe(project, row, limits):
    server, template, freeze = pinned_inputs(project, row)
    profile_dependencies(freeze, server)
    # Only compare policy at the requested budget. Never inherit wall times
    # from a recipe as a suggested job budget.
    budget = limits or template
    delegated = delegated_limits(
        template, budget["task_wall_seconds"], budget["verification_reserve_seconds"]
    )
    validate_protocol(delegated)
    server_resources(server)
    require_server_context(server, delegated)
    if not delegated.get("structured_finalization"):
        raise ValueError("Delegate requires structured finalization")
    return server, delegated


def launch_profile(name, server, limits):
    """Include the protocol-dependent launch flags in server equivalence."""
    extra = accounting_args(name, server, (limits or {}).get("interrupt_repeated_reasoning"))
    if not extra:
        return server
    return {**server, "server_args": [*server["server_args"], *extra]}


def report(project, *, task=None, profile=None, protocol=None):
    if task is not None:
        tasks = read(project / "configs/ladder-recipes-v2.json")["tasks"]
        if task not in tasks:
            raise ValueError(f"Unknown rung {task!r}. See ladder --list-tasks")
        profile, protocol = tasks[task]["profile"], tasks[task]["protocol"]
    servers = read(project / "configs/servers.json")
    if profile not in servers:
        raise ValueError(
            f"Unknown server profile {profile!r}. See pilot --list-profiles"
        )
    target = servers[profile]
    artifact = target["artifact"]["id"]
    limits = load_protocol(protocol, project) if protocol is not None else None
    if limits and limits.get("view_image"):
        target = ladder_profile(profile, limits, project)
    server_resources(target)
    if limits:
        require_server_context(target, limits)
    print(f"Source server {profile}" + (f" (ladder {task})" if task else ""))
    if limits:
        seconds, reserve = (
            limits["task_wall_seconds"],
            limits["verification_reserve_seconds"],
        )
        print(
            f"Source protocol {protocol} ({seconds} s, including {reserve} s for verification)"
        )
        print(
            f"Source limits {limits['context_capacity_tokens']} context tokens, "
            f"{limits['step_limit']} requests, {limits['tool_call_limit']} tool calls, "
            f"{limits['total_completion_token_limit']} generated tokens"
        )
        try:
            validate_budget(seconds, reserve)
        except ValueError as error:
            print(f"Budget cannot transfer ({error}). Policy comparison only.")
    else:
        print("No source protocol supplied. Server comparison only.")
    print(
        "Registration requires explicit task and verification times. No ladder warmup."
    )
    print("Each change shows source -> Delegate before optional job overrides.")

    target = launch_profile(profile, target, limits)
    exact, related, errors = [], [], []
    try:
        recipes = catalog(project)
        counts = Counter(row["id"] for row in recipes)
    except INPUT_ERRORS as error:
        print(f"Unresolved Delegate catalog: {error}")
        return 1
    for row in recipes:
        label = f"recipe_id={row['id']}"
        try:
            if not isinstance(row["id"], str) or not 1 <= len(row["id"]) <= 120:
                raise ValueError("invalid selector")
            if counts[row["id"]] != 1:
                raise ValueError("ambiguous selector")
            pinned, policy = check_recipe(project, row, limits)
            if row["profile"] != profile and pinned["artifact"]["id"] != artifact:
                continue
            pinned = launch_profile(row["profile"], pinned, policy)
            changes = list(fields(target, pinned, "server"))
            group = exact if encoded(target) == encoded(pinned) else related
            if limits:
                source = {k: v for k, v in limits.items() if k not in DESCRIPTIVE}
                job = {k: v for k, v in policy.items() if k not in DESCRIPTIVE}
                changes.extend(fields(source, job, "protocol"))
            else:
                changes.append(
                    f"Delegate allows {policy['step_limit']} requests and "
                    f"{policy['tool_call_limit']} tool calls. "
                    f"Duplicate-read suppression is {'on' if policy.get('deduplicate_file_reads') else 'off'}. "
                    f"Streaming loop detection is {'on' if policy.get('interrupt_repeated_reasoning') else 'off'}."
                )
            group.append((label, row["profile"], changes))
        except INPUT_ERRORS as error:
            errors.append(f"{label}: {error}")

    for heading, rows in (
        ("Exact server matches", exact),
        ("Different servers sharing the profile name or target artifact ID", related),
    ):
        print(f"\n{heading} ({len(rows)})")
        for label, name, changes in rows:
            print(f"  {label} ({name})")
            for change in changes:
                print(f"    {change}")
            if limits and not changes:
                print("    All compared policy fields agree.")
    if errors:
        print("\nUnresolved mappings (comparison incomplete)")
        for error in errors:
            print(f"  {error}")
    print(
        "\nCatalog comparison only. Host, weights and runtime availability are untested."
    )
    return int(bool(errors))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--task", help="Selected ladder task (see ladder --list-tasks)")
    source.add_argument("--profile", help="Server profile (see pilot --list-profiles)")
    parser.add_argument(
        "--protocol", help="Compare a pilot protocol alongside --profile"
    )
    args = parser.parse_args(argv)
    if args.task is not None and args.protocol is not None:
        parser.error("--task uses its selected protocol. Use --protocol with --profile")
    try:
        return report(PROJECT, **vars(args))
    except INPUT_ERRORS as error:
        parser.error(f"Unresolved source: {error}")
