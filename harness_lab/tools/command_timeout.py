"""Optional synchronous command budgets for a controller that can enforce them."""

import copy
import json

from harness_lab import strict_json

LONG_COMMAND_SECONDS = 5


def long_command_cpu(result):
    """Only spend observation tokens on substantial waits with measured CPU."""
    if (
        result.get("wall_seconds", 0) >= LONG_COMMAND_SECONDS
        and "reaped_cpu_seconds" in result
    ):
        return {"reaped_cpu_seconds": round(result["reaped_cpu_seconds"], 3)}
    return {}


def with_timeout(tool, maximum):
    if maximum is None:
        return tool
    tool = copy.deepcopy(tool)
    tool["function"]["parameters"]["properties"]["timeout_seconds"] = {
        "type": "integer",
        "minimum": 1,
        "maximum": maximum,
        "description": (
            "Set this for longer commands. A shell timeout cannot extend the tool limit. "
            "The whole call may end earlier if agent time runs low."
        ),
    }
    return tool


def command_timeouts(calls, maximum):
    """Remove the controller argument before handing commands to their parsers."""
    commands = []
    overrides = {}
    for call in calls:
        function = call["function"]
        if function["name"] in ("bash", "run_checks"):
            args = strict_json.loads(function["arguments"])
            if isinstance(args, dict) and "timeout_seconds" in args:
                seconds = args.pop("timeout_seconds")
                if type(seconds) is not int or not 1 <= seconds <= maximum:
                    raise ValueError(
                        f"timeout_seconds must be an integer from 1 to {maximum}"
                    )
                overrides[call["id"]] = seconds
                call = {**call, "function": {**function, "arguments": json.dumps(args)}}
        commands.append(call)
    return commands, overrides


def command_recovery(result, *, next_limit):
    """Use supervisor facts only. A wall stop can itself account for cleanup."""
    if result.get("executed") is False:
        return None
    if result.get("stopped_by") == "tool_wall_limit":
        guidance = (
            "Inspect partial effects before retrying. Try a smaller foreground probe."
        )
        effective = result.get("command_budget", {}).get("effective_seconds")
        if next_limit is not None and effective is not None and next_limit > effective:
            guidance += (
                f' If more time is needed, set e.g. "timeout_seconds": {next_limit}'
                " in the tool arguments. Shell timeout cannot extend the tool limit."
            )
        return guidance

    cleanup = result.get("quiescence") or {}
    if (
        not result.get("stopped_by")
        and cleanup.get("verified") is True
        and cleanup.get("reaped_descendants", 0) > 0
    ):
        return (
            "This command has no surviving background job. Do not sleep or poll for it. "
            "Check partial results now. If needed, run a smaller command in the foreground."
        )
    return None


def effective_timeout(requested, default, maximum, remaining, *, reserve, handoff=0):
    """Admit a synchronous command using the time available at dispatch."""
    if type(handoff) is not int or handoff < 0:
        raise ValueError("Invalid handoff allowance")
    if requested is not None and (
        type(requested) is not int or not 1 <= requested <= maximum
    ):
        raise ValueError("Invalid command timeout")
    seconds = default if requested is None else requested
    if remaining is None:
        return seconds
    # The cleanup reserve is mandatory. The handoff allowance shortens long
    # waits but leaves a one-second save possible until the cleanup boundary.
    available = int(remaining - reserve)
    if available < 1:
        return 0
    return min(seconds, max(1, available - handoff))
