"""Read-only audit of read_file receipts, snapshot identity and duplicate claims."""

import hashlib
import json
import re

from harness_lab.evidence.citations import read_archived_message
from harness_lab.tools.read_file import action, range_key, reference, verify_receipt
from harness_lab.tools.read_file import read as read_file


def load(path):
    if path.is_symlink() or path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Invalid read evidence artifact")
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


class ReadUsage:
    """Record outer facts only. A later request can reflect many other causes."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.direct_reads = self.eligible = self.suppressed = self.rereads = 0
        self.avoided = 0
        self.repeats = []
        self.pending = {}

    def record(self, tool, index, metadata, decision):
        self.direct_reads += 1
        self.rereads += decision["reread"]
        self.eligible += decision["eligible"]
        self.suppressed += decision["suppressed"]
        self.avoided += decision["output_bytes_avoided"]
        if not metadata or type(index) is not int:
            return
        key = range_key(metadata)
        pending = self.pending.get(key, [])
        # A sibling call in one batch could not have seen the earlier result.
        if pending and pending[0]["model_request"] < index:
            for row in pending:
                row["next_read"] = {
                    "tool": tool,
                    "model_request": index,
                    "reread": decision["reread"],
                    "suppressed": decision["suppressed"],
                }
            del self.pending[key]
        if decision["eligible"]:
            row = {"tool": tool, "model_request": index, **decision, "next_read": None}
            self.repeats.append(row)
            self.pending.setdefault(key, []).append(row)

    def summary(self):
        return {
            "enabled": self.enabled,
            "direct_reads": self.direct_reads,
            "eligible_repeats": self.eligible,
            "suppressions": self.suppressed,
            "explicit_rereads": self.rereads,
            "output_bytes_avoided": self.avoided,
            "repeats": self.repeats,
        }

    def publish(self, root):
        # Observatory can read the live projection without walking model prompts.
        temp = root / "read-usage.tmp"
        with temp.open("x") as stream:
            json.dump(self.summary(), stream)
        temp.replace(root / "read-usage.json")


def read_decision(output, identifier, source_tool, reread, enabled):
    text = output["output"]
    eligible = bool(
        identifier and not reread and len(text) > len(reference(identifier))
    )
    suppressed = eligible and enabled
    return {
        "eligible": eligible,
        "suppressed": suppressed,
        "reread": reread,
        "source_observation": identifier,
        "source_tool": source_tool,
        "output_bytes_avoided": len(text.encode()) - len(reference(identifier).encode())
        if suppressed
        else 0,
    }


def prior_read(root, records, prior, messages, expected, index):
    """Replay eligibility from the actual outgoing prompt, even for controls."""
    metadata = expected.get("file_read")
    if not metadata or metadata["range_clipped"]:
        return None, None
    # Call IDs may repeat across rounds. Require matching snapshot output and
    # an earlier call as well as the intact, attempt-local observation.
    candidates = {
        (m.get("tool_call_id"), hashlib.sha256(m["content"].encode()).hexdigest())
        for m in messages
        if m.get("role") == "tool" and isinstance(m.get("content"), str)
    }
    for record in reversed(records):
        if record.get("file_read") != metadata:
            continue
        for req, call_id, tool in reversed(prior.get(range_key(metadata), [])):
            if req >= index or (call_id, record["message_sha256"]) not in candidates:
                continue
            text = read_archived_message(root / "observations", record)
            if text.startswith("Tool result metadata: "):
                header, _, contents = text.partition("\nTool output (literal text):\n")
                value = json.loads(header.removeprefix("Tool result metadata: "))
                value["output"] = contents
            else:
                value = json.loads(text)
            if (
                value.get("observation_id") == record["id"]
                and value.get("file_read") == metadata
                and value.get("output") == expected["output"]
            ):
                return record["id"], tool
    return None, None


def verify_reads(root, limits):
    manifest = root / "observations/manifest.json"
    records = load(manifest)["observations"] if manifest.exists() else []
    usage = ReadUsage(limits.get("deduplicate_file_reads", False))
    prior = {}
    rows = []
    for path in sorted(root.glob("tool-*.request.json")):
        request = load(path)
        if request.get("name") != "read_file":
            continue
        require(limits.get("read_file") is True, "Undeclared read_file")
        prefix = path.with_suffix("").with_suffix("")
        verify_receipt(prefix)
        result = load(prefix.with_suffix(".result.json"))
        generation = request["workspace_generation"]
        require(
            isinstance(generation, str) and re.fullmatch(r"[0-9]{4}", generation),
            "Invalid read workspace generation",
        )
        index = request["model_request"]
        require(
            type(index) is int and 1 <= index <= limits["step_limit"],
            "Invalid read model request",
        )
        payload = load(root / f"request-{index:03d}.request.json")
        response = load(root / f"request-{index:03d}.response.bin")
        choice = response["choices"][0]
        require(choice["finish_reason"] == "tool_calls", "Incomplete read response")
        matches = [
            c
            for c in choice["message"]["tool_calls"]
            if c["id"] == request["tool_call_id"]
        ]
        require(
            len(matches) == 1
            and matches[0].get("type") == "function"
            and matches[0]["function"]["name"] == "read_file",
            "Read call association mismatch",
        )
        arguments = action(matches[0])["arguments"]
        require(arguments == request["arguments"], "Read arguments changed")
        expected = read_file(root / "workspaces" / generation, arguments)
        visible = dict(result["visible"])
        visible.pop("remaining_agent_seconds", None)
        suppressed = visible.get("file_read", {}).get("contents_returned") is False
        metadata = expected.get("file_read")
        identifier, source = prior_read(
            root, records, prior, payload["messages"], expected, index
        )
        decision = read_decision(
            expected, identifier, source, arguments["reread"], usage.enabled
        )
        if suppressed:
            require(
                identifier is not None,
                "Duplicate contents absent from actual model context",
            )
        require(
            decision["suppressed"] == suppressed,
            "Read suppression inconsistent with policy",
        )
        if "read_decision" in result:
            require(
                decision == result["read_decision"], "Read decision differs from replay"
            )
        usage.record(prefix.name, index, metadata, decision)
        if metadata and not suppressed and not metadata["range_clipped"]:
            prior.setdefault(range_key(metadata), []).append(
                (index, request["tool_call_id"], prefix.name)
            )
        avoided = 0
        if suppressed:
            output = reference(identifier)
            avoided = len(expected["output"]) - len(output)
            expected["output"] = output
            expected["file_read"].update(
                contents_returned=False, context_observation_id=identifier
            )
        require(
            visible == expected, "Read result differs from immutable workspace snapshot"
        )
        require(
            result["ok"] == (expected["returncode"] == 0), "Read success marker differs"
        )
        rows.append(
            {
                "tool": prefix.name,
                "model_request": index,
                "suppressed": suppressed,
                "characters_avoided": avoided,
                "wall_seconds": result["wall_seconds"],
            }
        )
    projection = root / "read-usage.json"
    if projection.exists():
        require(load(projection) == usage.summary(), "Read usage differs from replay")
    return {"conforming": True, "reads": rows, "read_usage": usage.summary()}
