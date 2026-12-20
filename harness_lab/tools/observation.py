"""Worker-visible output from completed workspace operations."""

from harness_lab.tools.command_timeout import long_command_cpu
from harness_lab.tools.menu import TOOL_OUTPUT_CHARS
from harness_lab.tools.run_checks import bounded_output


def captured_text(result):
    """Combine both streams before any display clipping."""
    return result.get("stdout", "") + result.get("stderr", "")


def workspace_observation(result, *, record_check=False, review=False):
    """Format the result before the controller attaches records or next-step advice."""
    if record_check and review:
        raise ValueError("record_check and review are mutually exclusive")

    text = captured_text(result)
    output = {
        "returncode": result.get("returncode", -1),
        "output": text[:TOOL_OUTPUT_CHARS],
        "truncated": len(text) > TOOL_OUTPUT_CHARS,
        "exception_info": result.get("stopped_by") or result.get("error") or "",
    }
    if review and output["returncode"] == 0:
        output["output"] += (
            "\nPASS json-fields: review.json matches the declared structure only"
        )
    cleanup = result.get("quiescence") or {}
    if cleanup.get("verified") is True and cleanup.get("reaped_descendants", 0) > 0:
        output["process_cleanup"] = {
            "reaped_descendants": cleanup["reaped_descendants"],
            "detail": "Background processes from this command have ended.",
        }
    cpu = long_command_cpu(result)
    if cpu or "command_budget" in result:
        if "wall_seconds" in result:
            output["wall_seconds"] = round(result["wall_seconds"], 3)
        output.update(cpu)
    if "command_budget" in result:
        output["command_budget"] = result["command_budget"]
    if record_check:
        output["output"], output["output_window"] = bounded_output(
            text, TOOL_OUTPUT_CHARS
        )
    return output
