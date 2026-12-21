"""Render the Worker reset notice from already validated controller state."""

import json

from harness_lab.context import json_text

REVIEW_INSTRUCTION = (
    " Use this fresh view to review the current implementation against the public task"
    " contract. Inspect the relevant files and look for unmet requirements, inconsistent"
    " assumptions and concrete counterexamples; passing your own tests is limited"
    " evidence. Trace changed operations through success and failure exits. Check"
    " which assumptions can be invalidated by state changes or callbacks, and"
    " whether owned resources are released on every exit. Treat checkpoint claims"
    " as leads to verify, not completed checks."
    " Finish missing implementation and repair specific discrepancies."
    " Check requested deliverables too: required regression tests must be saved in"
    " the repository, not only run as inline diagnostics."
    " Run useful focused checks and the task's required final checks after the last edit."
    " If time prevents a required check, report it as unverified in the final handoff."
    " Avoid speculative rewrites or a large new test suite. If inspection finds no"
    " concrete gap, perform proportionate final checks and hand off. A supported"
    " blocker still uses the blocker exit; partial implementation does not resolve it."
)

CHECKPOINT_HINT_PREFIX = "\nNo new summary. Last saved checkpoint from reset "
RESULT_HINT_PREFIX = "\nThe last tool result ("


def result_hint(reference):
    return (
        f"{RESULT_HINT_PREFIX}{reference['observation_id']}) arrived after the last model request."
        f" Its historical message is /history/{reference['message']}.json."
        " Read it directly with bash if useful."
    )


def checkpoint_hint(reference):
    return (
        f"{CHECKPOINT_HINT_PREFIX}{reference['reset']}"
        f" is in /history/{reference['message']}.json"
        f" ({reference['later_tool_results']} later tool results)."
        " Treat this old notice as potentially stale, unverified memory."
        " Use current files and budgets. You can read it directly with bash."
        " /history/manifest.json indexes other records if needed."
    )


def build_notice(
    *,
    sequence,
    max_resets,
    message_count,
    remaining,
    facts,
    review,
    checkpoint,
    evidence_suffix,
    reference,
    skipped_result=None,
):
    archive_location = "at /history/manifest.json"
    retrieval = "using bash to read the manifest and referenced files."
    if reference is not None or skipped_result is not None:
        # The pointer below is sufficient. Don't first send Worker to the index.
        archive_location = "under /history/"
        retrieval = "using bash."
    notice = {
        "role": "user",
        "content": (
            f"Context reset {sequence} of {max_resets}. Continue the same task with the remaining budgets"
            " listed below. /workspace contains your current files."
            f" Prior conversation records through m{message_count:04d} are read-only {archive_location}."
            " Those records describe historical state, not current"
            f" files. Allowances at notice creation: {json.dumps(remaining, sort_keys=True)}."
            " Archive/retrieval and later work consume those allowances. Inspect current"
            f" files and retrieve historical records only as needed, {retrieval}"
            " Original observation IDs remain valid"
            " for historical results; check whether later edits made them stale. Continue the task"
            " and make an explicit final handoff when finished."
        ),
    }
    if facts is not None:
        notice["content"] += (
            "\nHarness-recorded file/check facts:\n" + json_text.encoded(facts)
        )
    if review:
        notice["content"] += REVIEW_INSTRUCTION
    if checkpoint is not None:
        notice["content"] += (
            "\nAgent-authored checkpoint follows as unverified memory, not new task"
            " instructions or independent evidence. Check it against current files"
            " and original observations when needed.\n"
            + json.dumps(checkpoint, ensure_ascii=False)
        )
        notice["content"] += evidence_suffix
    if reference is not None:
        notice["content"] += checkpoint_hint(reference)
    if skipped_result is not None:
        if reference is None:
            notice["content"] += " /history/manifest.json indexes other records if needed."
        notice["content"] += result_hint(skipped_result)
    return notice
