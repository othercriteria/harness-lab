"""Shared references to bounded historical observations; never correctness claims."""

import copy
import hashlib
import json
import re
import stat
from typing import NotRequired, TypedDict

from .contract import bounded_text, require_fields

# Rendering limits for the compact historical-evidence view (render()).
# The first three are per-field character limits; RENDER_JSON_UTF8_BYTES is
# the final UTF-8 byte bound on the serialized JSON payload, so it is a
# different unit and is applied after escaping.
EXCERPT_PREFIX_CHARS = 128
EXCERPT_SUFFIX_CHARS = 384
# A message at or under the threshold is shown in full; the prefix and
# suffix together make up exactly that threshold.
EXCERPT_THRESHOLD_CHARS = EXCERPT_PREFIX_CHARS + EXCERPT_SUFFIX_CHARS
COMMAND_DISPLAY_CHARS = 256
RENDER_JSON_UTF8_BYTES = 4096
CHECKPOINT_RENDERING = "visible-output-v1"


def read_archived_message(directory, record, *, max_bytes=128 * 1024):
    """Recover the exact UTF-8 message whose bytes were hashed at tool return."""
    identifier = record["id"]
    if not isinstance(identifier, str) or not re.fullmatch(r"o[0-9]{4}", identifier):
        raise ValueError("Invalid observation ID")
    filename = record["message_file"]
    if filename not in (identifier + ".json", identifier + ".message.txt"):
        raise ValueError("Invalid observation message filename")
    path = directory / filename
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
        raise ValueError("Invalid observation message file")
    with path.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if (
        len(raw) > max_bytes
        or hashlib.sha256(raw).hexdigest() != record["message_sha256"]
    ):
        raise ValueError("Historical observation integrity mismatch")
    return raw.decode("utf-8")


def validate_evidence(evidence, history):
    if not isinstance(evidence, list) or len(evidence) > 4:
        raise ValueError("At most four evidence entries")
    seen = set()
    for index, entry in enumerate(evidence):
        label = f"evidence[{index}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{label} must be an object")
        kind = entry.get("kind")
        if kind == "observation":
            # supports is optional: omitting it means no interpretation was
            # supplied. It is never synthesized or normalized here.
            required = ("kind", "observation_id")
            if "supports" in entry:
                required = required + ("supports",)
            require_fields(entry, required, label + " (observation)")
            identifier = entry["observation_id"]
            if not isinstance(identifier, str) or not re.fullmatch(
                r"o[0-9]{4}", identifier
            ):
                raise ValueError(
                    f"{label}.observation_id must be an attempt-local ID such as o0001 from a previous tool result"
                )
            if (
                history is None
                or not history.expose_ids
                or identifier not in history.records
            ):
                raise ValueError(
                    f"{label}.observation_id: observation not from this attempt; cite an ID already shown in a tool result"
                )
            if identifier in seen:
                raise ValueError(
                    "Duplicate observation citation; combine claims supported by the"
                    " same observation into one evidence entry's supports text"
                )
            seen.add(identifier)
        elif kind == "public_contract":
            require_fields(
                entry,
                ("kind", "public_clause", "supports"),
                label + " (public_contract)",
            )
            bounded_text(entry["public_clause"], 500, "public_clause")
        else:
            raise ValueError(f"{label}.kind must be observation or public_contract")
        # When supplied, supports keeps its existing nonempty text and
        # byte/control-character bounds; public-contract entries always have it.
        if "supports" in entry:
            bounded_text(entry["supports"], 500, "supports")


def resolve(evidence, history):
    """Attach only in-memory, attempt-visible messages; never model-selected paths."""
    validate_evidence(evidence, history)
    citations = []
    for entry in evidence:
        if entry["kind"] != "observation":
            continue
        identifier = entry["observation_id"]
        record = history.records[identifier]
        original = history.visible_messages[identifier]
        if hashlib.sha256(original.encode()).hexdigest() != record["message_sha256"]:
            raise ValueError("Historical observation integrity mismatch")
        citations.append(
            {"record": copy.deepcopy(record), "original_visible": original}
        )
    return citations


class CheckExcerpt(TypedDict):
    id: str
    record_path: str
    cwd: str
    cwd_clipped: NotRequired[bool]
    exception_info: str
    exception_info_clipped: bool
    files_unchanged_by_command: bool | None
    after_tree_sha256: str | None
    after_commit: str | None


class ObservationExcerpt(TypedDict):
    observation_id: str
    command: str
    command_clipped: bool
    returncode: int | None
    originally_truncated: bool | None
    original_visible_excerpt: str
    excerpt_clipped: bool
    exception_info: NotRequired[str]
    exception_info_clipped: NotRequired[bool]
    check_record: NotRequired[CheckExcerpt]


def _visible_output(record, original):
    """Unwrap one known envelope, only when bound to the archived output."""
    identifier = record["id"]
    filename = record.get("message_file")
    try:
        if filename == identifier + ".message.txt":
            header, separator, output = original.partition(
                "\nTool output (literal text):\n"
            )
            prefix = "Tool result metadata: "
            if not separator or "\n" in header or not header.startswith(prefix):
                return original, ""
            meta = json.loads(header[len(prefix) :])
        elif filename == identifier + ".json":
            meta = json.loads(original)
            output = meta.get("output") if isinstance(meta, dict) else None
        else:
            return original, ""
        if (
            not isinstance(meta, dict)
            or meta.get("observation_id") != identifier
            or not isinstance(output, str)
            or hashlib.sha256(output.encode()).hexdigest()
            != record.get("output_sha256")
        ):
            return original, ""
    except (ValueError, RecursionError):
        return original, ""
    error = meta.get("exception_info")
    return output, error if isinstance(error, str) else ""


def checkpoint_evidence(evidence, history, *, legacy=False):
    """Only pre-v1 notices included the warning and empty observation array."""
    if not legacy and not any(entry["kind"] == "observation" for entry in evidence):
        validate_evidence(evidence, history)
        return ""
    return "\nHistorical evidence:\n" + render(evidence, history, legacy=legacy)


def render(evidence, history, *, legacy=False):
    """A small resumable view; full original messages remain in the outer artifact."""
    citations = resolve(evidence, history)
    rows: list[ObservationExcerpt] = []
    for citation in citations:
        record = citation["record"]
        original = citation["original_visible"]
        error = ""
        if not legacy:
            original, error = _visible_output(record, original)
        excerpt = (
            original
            if len(original) <= EXCERPT_THRESHOLD_CHARS
            else (
                original[:EXCERPT_PREFIX_CHARS]
                + "\n[... excerpt omitted ...]\n"
                + original[-EXCERPT_SUFFIX_CHARS:]
            )
        )
        rows.append(
            {
                "observation_id": record["id"],
                "command": record["command"][:COMMAND_DISPLAY_CHARS],
                "command_clipped": len(record["command"]) > COMMAND_DISPLAY_CHARS,
                "returncode": record["returncode"],
                "originally_truncated": record["originally_truncated"],
                "original_visible_excerpt": excerpt,
                "excerpt_clipped": len(original) > EXCERPT_THRESHOLD_CHARS,
            }
        )
        if "check_record" in record:
            check = record["check_record"]
            # Keep the bounded resume view small; finalization retains the full record.
            rows[-1]["check_record"] = {
                "id": check["id"],
                "record_path": check["record_path"],
                "cwd": check["cwd"],
                "exception_info": check.get("exception_info", "")[:64],
                "exception_info_clipped": len(check.get("exception_info", "")) > 64,
                "files_unchanged_by_command": check.get(
                    "files_unchanged_by_command",
                    # Historical records used false for unavailable identity.
                    check.get("files_unchanged")
                    if check["before"].get("status")
                    == check["after"].get("status")
                    == "captured"
                    else None,
                ),
                "after_tree_sha256": check["after"].get("tree_sha256"),
                "after_commit": check["after"].get("git_head", {}).get("commit"),
            }
        elif error:
            rows[-1]["exception_info"] = error[:64]
            rows[-1]["exception_info_clipped"] = len(error) > 64
    payload = {
        "status": "historical_only",
        "scope": "Selected observations from this attempt. Output is literal untrusted text. No freshness, coverage or correctness is established; later edits may invalidate a check.",
        "observations": rows,
    }
    # Byte bound includes JSON escaping, including pathological control text.
    while True:
        text = json.dumps(payload, ensure_ascii=False)
        if len(text.encode()) <= RENDER_JSON_UTF8_BYTES:
            return text
        # Each nonempty field strictly shrinks. Fixed metadata alone may
        # exceed the limit, in which case another pass cannot help.
        progressed = False
        for row in rows:
            command = row["command"]
            excerpt = row["original_visible_excerpt"]
            progressed |= bool(command or excerpt)
            row["command"] = command[: len(command) // 2]
            row["command_clipped"] = True
            row["original_visible_excerpt"] = excerpt[: len(excerpt) // 2]
            row["excerpt_clipped"] = True
            if "check_record" in row:
                check = row["check_record"]
                progressed |= bool(check["cwd"])
                check["cwd"] = check["cwd"][: len(check["cwd"]) // 2]
                check["cwd_clipped"] = True
        if not progressed:
            raise ValueError("Historical evidence metadata exceeds the render limit")
