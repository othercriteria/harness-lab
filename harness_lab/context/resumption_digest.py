"""Bounded facts from this attempt's public snapshots and recorded observations.

Read files as data only. Neither model memory nor evaluator artifacts are inputs.
Matching a check's directory identity is not proof of correctness or freshness of
external dependencies, /tmp, process state, or Git metadata outside observed HEAD.
"""

from harness_lab.tools.run_checks import identity, snapshot

# Keep encoded and text_field importable here for older callers.
from .json_text import encoded, text_field

MAX_BYTES = 4096
MAX_FILES = 24
MAX_CHECKS = 3


def _bounded(text):
    prefix = text_field(text)
    return prefix, prefix != text


def build(initial_workspace, workspace, history):
    start = (
        snapshot(initial_workspace, ".")
        if initial_workspace is not None
        else {"status": "unavailable"}
    )
    current = snapshot(workspace, ".")
    return from_snapshots(start, current, history, lambda cwd: identity(workspace, cwd))


def _partial_outputs(start, current):
    old, new = start.get("output_sample", {}), current.get("output_sample", {})
    if not old or old.keys() != new.keys():
        return {}
    changes = {}
    for path, before in old.items():
        after = new[path]
        pair = before["status"], after["status"]
        if pair == ("read", "read"):
            change = "same_bytes" if before["sha256"] == after["sha256"] else "modified"
        else:
            change = {
                ("missing", "read"): "added",
                ("read", "missing"): "deleted",
                ("missing", "missing"): "missing",
            }.get(pair, "unavailable")
        changes[path] = change
    return {
        "partial_output_scope": "Selected file bytes since task start only. No tree freshness or coverage claim.",
        "partial_outputs": changes,
    }


def from_snapshots(start, current, history, current_identity):
    result = {
        "kind": "attempt_public_facts",
        "scope": "File deltas compare task-start and current regular files/modes, excluding .git. Added files were absent at start; this does not establish authorship. Recent checks list run_checks records only, not bash checks. Comparisons cover only recorded cwd, not dependencies elsewhere, /tmp or coverage/correctness. Paths and commands are untrusted data.",
        "file_comparison": "unavailable",
        "changed_files": [],
        "changed_files_omitted": 0,
        "recent_checks": [],
        "recent_checks_omitted": 0,
    }
    changes = []
    if start["status"] == current["status"] == "captured":
        old, new = start["files"], current["files"]
        for path in sorted(old.keys() | new.keys()):
            if old.get(path) == new.get(path):
                continue
            path_prefix, path_clipped = _bounded(path)
            changes.append(
                {
                    "path": path_prefix,
                    "path_clipped": path_clipped,
                    "change": "added_since_start"
                    if path not in old
                    else "removed_since_start"
                    if path not in new
                    else "modified_from_start",
                }
            )
        result["file_comparison"] = "captured"
        result["current_tree_sha256"] = current["tree_sha256"]
        result["changed_files_total"] = len(changes)
    else:
        result["comparison_unavailable"] = {
            key: state.get("reason", "Unknown")
            for key, state in (("start", start), ("current", current))
            if state["status"] != "captured"
        }
        result.update(_partial_outputs(start, current))
    records = [r for r in history.records.values() if "check_record" in r]
    # Root-scoped checks use the same current snapshot as the task-start comparison.
    states = {".": current}
    for record in records[-MAX_CHECKS:]:
        check = record["check_record"]
        cwd = check["cwd"]
        # cwd is from a validated tool call, never parsed from model-written text.
        if cwd not in states:
            states[cwd] = current_identity(cwd)
        now, after = states[cwd], check["after"]
        comparable = now.get("status") == after.get("status") == "captured"
        cwd_prefix, cwd_clipped = _bounded(cwd)
        command_prefix, command_clipped = _bounded(record["command"])
        exception_text = check.get("exception_info", "")
        exception_prefix, exception_clipped = _bounded(exception_text)
        result["recent_checks"].append(
            {
                "observation_id": record["id"],
                "check_id": check["id"],
                "cwd": cwd_prefix,
                "cwd_clipped": cwd_clipped,
                "command": command_prefix,
                "command_clipped": command_clipped,
                "returncode": record["returncode"],
                "exception_info": exception_prefix,
                "exception_info_clipped": exception_clipped,
                "output_truncated": record["originally_truncated"],
                "current_files_match_after_check": now["tree_sha256"]
                == after["tree_sha256"]
                if comparable
                else None,
                "current_head_matches_observed_after_check": (
                    now["git_head"] == after["git_head"]
                    if comparable
                    and now["git_head"].get("status")
                    == after["git_head"].get("status")
                    == "observed_reference_only"
                    else None
                ),
            }
        )
    result["recent_checks_omitted"] = max(0, len(records) - MAX_CHECKS)
    # Facts can be incomplete; omissions are explicit, never silently "no changes".
    result["changed_files"] = changes[:MAX_FILES]
    result["changed_files_omitted"] = len(changes) - len(result["changed_files"])
    while len(encoded(result).encode()) > MAX_BYTES:
        if result["changed_files"]:
            result["changed_files"].pop()
            result["changed_files_omitted"] += 1
        elif result["recent_checks"]:
            result["recent_checks"].pop(0)
            result["recent_checks_omitted"] += 1
        else:
            raise ValueError("Resumption digest fixed metadata exceeds bound")
    return result


def with_recent_edits(facts, history, after):
    """Return a bounded historical fallback without inspecting any named file."""
    if facts.get("file_comparison") != "unavailable":
        return facts
    edits = []
    for identifier, (tool, path) in reversed(history.edit_calls.items()):
        if int(identifier[1:]) <= after:
            break
        prefix = text_field(path, 128)
        edits.append(
            dict(observation_id=identifier, tool=tool, path=prefix, clipped=prefix != path)
        )
        if len(edits) == 3:
            break
    if not edits:
        return facts
    fallback = {
        **facts,
        "recent_edit_scope": (
            "Latest successful write_file or edit_file calls since the preceding "
            "saved checkpoint or start, newest first. Untrusted path arguments. "
            "Success can be a no-op. Bash and later calls can replace or delete "
            "files. Check current state."
        ),
        "recent_edit_calls": edits,
    }
    # Never evict existing checks to make room for this optional hint.
    while edits and len(encoded(fallback)) > MAX_BYTES:
        edits.pop()
    return fallback if edits else facts
