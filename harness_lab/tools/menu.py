"""Ordered tool menu for local model requests."""

import copy

from harness_lab.tools.command_timeout import with_timeout

TOOL_OUTPUT_CHARS = 12000


def bash_tool(limits):
    """Describe this runtime without mutating the upstream tool schema."""
    from harness_lab.runtime.mini_bootstrap import BASH_TOOL

    tool = copy.deepcopy(BASH_TOOL)
    maximum = limits.get("max_command_timeout_seconds")
    duration = "Default" if maximum is not None else "At most"
    tool["function"]["description"] = (
        "Run bash in a fresh shell in /workspace. "
        f"{duration} {limits.get('tool_timeout_seconds', 10)} seconds per call, "
        "within remaining agent time. "
        f"Output is stdout then stderr, limited to {TOOL_OUTPUT_CHARS} characters "
        "(truncated=true omits the tail). Save long output under /workspace and read "
        "selected lines. Check output as well as returncode; pipelines can hide failures."
        " The command time limit reports exception_info=tool_wall_limit and stops the command and"
        " descendants; it cannot continue in a later call."
    )
    tool["function"]["parameters"]["properties"]["command"]["description"] = (
        "Bash source, including any quoting needed by the shell; at most "
        f"{limits.get('max_command_bytes', 8192)} UTF-8 bytes."
    )
    if limits.get("persistent_scratch", False):
        tool["function"]["description"] += (
            " Files in /tmp persist between calls within this attempt;"
            " scratch files are not part of the submitted workspace."
        )
    if limits.get("run_checks", False):
        tool["function"]["description"] += (
            " Use run_checks for verification commands; it displays bounded beginning/end"
            " output and records command/file evidence."
        )
    return with_timeout(tool, maximum)


def build_tools(limits, *, extra_tools=(), summary_enabled=False, scoped=False):
    """Keep checkpoint schemas stable across ordinary and checkpoint turns."""
    if "tool_profile" in limits:
        from harness_lab.tools import static_review

        static_review.validate_protocol(limits)
        return static_review.tools()

    tools = [bash_tool(limits)]
    if limits.get("structured_finalization", False):
        from harness_lab.tools.finish_attempt import TOOL as FINISH_TOOL

        tools.append(FINISH_TOOL)
        tools.extend(extra_tools)
        if limits.get("view_image"):
            from harness_lab.tools.vision import TOOL as IMAGE_TOOL

            tools.append(IMAGE_TOOL)
        if limits.get("read_file", False):
            from harness_lab.tools.read_file import TOOL as READ_TOOL

            tools.append(READ_TOOL)
        if limits.get("exact_text_edit", False):
            from harness_lab.tools.edit_file import TOOL as EDIT_TOOL

            tools.append(EDIT_TOOL)
        if limits.get("whole_file_write", False):
            from harness_lab.tools.write_file import TOOL as WRITE_TOOL

            tools.append(WRITE_TOOL)
        if limits.get("run_checks", False):
            from harness_lab.tools.run_checks import TOOL as CHECK_TOOL

            tools.append(
                with_timeout(CHECK_TOOL, limits.get("max_command_timeout_seconds"))
            )
    if summary_enabled:
        from harness_lab.context.checkpoint import tool as checkpoint_tool

        # Keep the tool prefix stable on every request in this treatment.
        tools.append(
            checkpoint_tool(
                limits.get("shared_evidence", False),
                progress=limits.get("checkpoint_progress", False),
            )
        )
    if scoped:
        from harness_lab.context.scoped_runtime import tool as scope_return_tool

        tools.append(scope_return_tool())
    return tools
