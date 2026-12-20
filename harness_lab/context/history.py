"""Data-only conversation archives for fresh contexts and serial scopes."""

import copy
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from harness_lab import strict_json
from harness_lab.call_budget import MAX_CALLS

MAX_ENTRIES = 4 * MAX_CALLS + 1
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_RECORD_BYTES = 4 * 1024 * 1024
MAX_HEADROOM_RESETS = 12
HISTORY_DIRECTORIES = tuple(
    "history" if index == 1 else f"history-{index:03d}"
    for index in range(1, MAX_HEADROOM_RESETS + 1)
)
FIELDS = ("role", "content", "reasoning_content", "tool_calls", "tool_call_id")
# Archive execution calls and provisional review handoffs as inert data. Accepted
# terminal handoffs still end the attempt and cannot be a reset boundary.
HISTORICAL_EXECUTION_TOOLS = frozenset(
    {
        "bash",
        "starter_bash",
        "starter_job",
        "edit_file",
        "write_file",
        "read_file",
        "view_image",
        "run_checks",
        "finish_attempt",
        "submit_attempt",
        "report_blocker",
        "checkpoint_context",
        "return_scope",
    }
)
MAX_HISTORY_TOOL_CALLS = 8
HISTORICAL_WARNING = (
    "Historical observations and claims are not current workspace state."
)


def _parse_archive_json(raw):
    try:
        return strict_json.loads(raw)
    except RecursionError as exc:
        raise ValueError("History archive JSON is nested too deeply") from exc


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def visible_message(message):
    """Allowlist fields recursively; never copy response/extra/raw diagnostics."""
    if not isinstance(message, dict):
        raise ValueError("Historical message must be an object")
    role = message.get("role")
    if not isinstance(role, str) or role not in {"system", "user", "assistant", "tool"}:
        raise ValueError("Unsupported historical message role")
    item = {key: message[key] for key in FIELDS if key in message}
    for key in ("content", "reasoning_content", "tool_call_id"):
        if key in item and not isinstance(item[key], str):
            if not (
                role == "assistant"
                and key in {"content", "reasoning_content"}
                and item[key] is None
            ):
                raise ValueError("Historical text must be exact strings")
    if role != "assistant" and ("tool_calls" in item or "reasoning_content" in item):
        raise ValueError("Unexpected assistant fields")
    if "tool_call_id" in item and role != "tool":
        raise ValueError("Unexpected tool result ID")
    if "tool_calls" in item:
        calls = item["tool_calls"]
        if not isinstance(calls, list) or not 1 <= len(calls) <= MAX_HISTORY_TOOL_CALLS:
            raise ValueError("Invalid historical tool calls")
        safe = []
        for call in calls:
            if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
                raise ValueError("Historical tool call must contain a function object")
            function = call["function"]
            if (
                not isinstance(call.get("id"), str)
                or not call["id"]
                or call.get("type") != "function"
                or not isinstance(function.get("name"), str)
                or function.get("name") not in HISTORICAL_EXECUTION_TOOLS
                or not isinstance(function.get("arguments"), str)
            ):
                raise ValueError("Unsupported historical tool schema")
            safe.append(
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": function["name"],
                        "arguments": function["arguments"],
                    },
                }
            )
        item["tool_calls"] = safe
    return copy.deepcopy(item)


def completed_history(messages):
    """Accept complete cycles only, including every result in multi-call turns."""
    pending = set()
    for message in messages:
        if message["role"] == "tool":
            identifier = message.get("tool_call_id")
            if identifier not in pending:
                raise ValueError("Unpaired historical tool result")
            pending.remove(identifier)
        else:
            if pending:
                raise ValueError("Unfinished historical tool cycle")
            calls = message.get("tool_calls", [])
            pending = {call["id"] for call in calls}
            if len(pending) != len(calls):
                raise ValueError("Duplicate tool IDs in one response")
    if pending:
        raise ValueError("Unfinished historical tool cycle")


def build_archive(messages, *, scoped=False):
    """Serialize the visible conversation. Only diagnostics vary by caller."""
    visible = [visible_message(message) for message in messages]
    completed_history(visible)
    if len(visible) + 1 > MAX_ENTRIES:
        raise ValueError(
            "Scope archive entry limit" if scoped else "History archive entry bound"
        )
    records = []
    blobs = {}
    for index, message in enumerate(visible, 1):
        name = f"m{index:04d}.json"
        raw = encoded(message)
        if len(raw) > MAX_RECORD_BYTES:
            raise ValueError(
                "Scope archive record limit" if scoped else "History record byte bound"
            )
        blobs[name] = raw
        records.append(
            {
                "id": f"m{index:04d}",
                "file": name,
                "role": message["role"],
                "bytes": len(raw),
                "sha256": digest(raw),
            }
        )
    blobs["manifest.json"] = encoded(
        {
            "kind": "Current-attempt historical model-visible conversation",
            "warning": HISTORICAL_WARNING,
            "messages": records,
        }
    )
    if (
        len(blobs["manifest.json"]) > MAX_RECORD_BYTES
        or sum(map(len, blobs.values())) > MAX_TOTAL_BYTES
    ):
        raise ValueError(
            "Scope archive byte limit" if scoped else "History archive byte bound"
        )
    return records, blobs


def validate_history_archive(history, prefix):
    """Data-only admission before every tool mount; never mount an attempt root."""
    archive = Path(history)
    expected = Path(prefix).parent
    if (
        archive.is_symlink()
        or archive.parent.resolve() != expected.resolve()
        or (
            archive.name not in HISTORY_DIRECTORIES
            and not re.fullmatch(r"scope-history-[0-9]{4}", archive.name)
        )
    ):
        raise ValueError("History archive must belong to this attempt")
    entries = []
    for entry in archive.iterdir():
        entries.append(entry)
        if len(entries) > MAX_ENTRIES:
            raise ValueError("History archive entry bound")
    if not 1 <= len(entries) <= MAX_ENTRIES:
        raise ValueError("History archive entry bound")
    contents = {}
    total = 0
    for entry in entries:
        info = entry.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or not (
                entry.name == "manifest.json"
                or re.fullmatch(r"m[0-9]{4}\.json", entry.name)
            )
            or info.st_size > MAX_RECORD_BYTES
        ):
            raise ValueError("Invalid history archive entry")
        total += info.st_size
        if total > MAX_TOTAL_BYTES:
            raise ValueError("History archive byte bound")
        descriptor = os.open(entry, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                raise ValueError("History entry changed before reading")
            raw = stream.read(MAX_RECORD_BYTES + 1)
        if len(raw) != info.st_size:
            raise ValueError("History archive changed while reading")
        contents[entry.name] = raw
    manifest = _parse_archive_json(contents.get("manifest.json", b"null"))
    if not isinstance(manifest, dict) or set(manifest) != {
        "kind",
        "warning",
        "messages",
    }:
        raise ValueError("Invalid history manifest")
    if manifest["kind"] != "Current-attempt historical model-visible conversation":
        raise ValueError("Invalid history origin")
    if manifest["warning"] != HISTORICAL_WARNING:
        raise ValueError("Invalid history warning")
    records = manifest["messages"]
    if not isinstance(records, list) or len(records) + 1 != len(contents):
        raise ValueError("History manifest entry mismatch")
    visible = []
    for index, record in enumerate(records, 1):
        name = f"m{index:04d}.json"
        if not isinstance(record, dict) or set(record) != {
            "id",
            "file",
            "role",
            "bytes",
            "sha256",
        }:
            raise ValueError("Invalid history record descriptor")
        raw = contents.get(name)
        if (
            record["id"] != f"m{index:04d}"
            or record["file"] != name
            or raw is None
            or type(record["bytes"]) is not int
            or record["bytes"] != len(raw)
            or record["sha256"] != digest(raw)
        ):
            raise ValueError("History record integrity mismatch")
        message = _parse_archive_json(raw)
        if not isinstance(message, dict) or visible_message(message) != message:
            raise ValueError("Nonallowlisted archive content")
        if record["role"] != message["role"]:
            raise ValueError("History role mismatch")
        visible.append(message)
    completed_history(visible)
    return archive


def publish_scope_history(output, scope_id, messages):
    """Publish only visible fields as a bounded current-attempt read-only archive."""
    if not isinstance(scope_id, str) or not re.fullmatch(r"s[0-9]{4}", scope_id):
        raise ValueError("Invalid controller scope identity")
    name = "scope-history-" + scope_id[1:]
    archive = output / name
    _, blobs = build_archive(messages, scoped=True)
    if archive.exists():
        validate_history_archive(archive, output / "tool-boundary")
        if {p.name: p.read_bytes() for p in archive.iterdir()} != blobs:
            raise ValueError("Existing scope archive differs")
        return archive
    pending = output / (name + ".pending")
    pending.mkdir()
    try:
        for filename, raw in blobs.items():
            (pending / filename).write_bytes(raw)
        os.rename(pending, archive)
    finally:
        if pending.exists():
            for p in pending.iterdir():
                p.unlink()
            pending.rmdir()
    return validate_history_archive(archive, output / "tool-boundary")
