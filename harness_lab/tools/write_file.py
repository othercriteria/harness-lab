"""Opt-in whole-file write schema; execution stays inside the sandbox worker."""

import hashlib
import json
import stat
from dataclasses import dataclass
from pathlib import Path

from harness_lab import strict_json
from harness_lab.call_budget import MAX_CALLS
from harness_lab.runtime.sandbox_worker import (
    WRITE_TEXT_BYTES,
    validate_write_arguments,
)
from harness_lab.tools.definition import FunctionTool

NAME = "write_file"
INSTRUCTION = (
    "\n\nUse write_file to create or fully rewrite a UTF-8 workspace file without shell"
    " quoting. Supply literal content, not a patch; existing content is replaced."
    " Missing parent directories are created. Symlink paths are rejected."
    " Content <=32768 UTF-8 bytes; existing file <=262144 bytes."
)
TOOL: FunctionTool = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Create or atomically replace one UTF-8 workspace file with literal content; no command execution.",
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["path", "content"],
            "properties": {
                "path": {
                    "type": "string",
                    "description": (
                        "File inside /workspace only. Use Bash for /tmp scratch files."
                        " Missing parent directories are created."
                    ),
                },
                "content": {
                    "type": "string",
                    "description": "Complete literal file contents, including intended newlines; empty is allowed.",
                },
            },
        },
    },
}


def parse(raw):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 262144:
        raise ValueError("Serialized write arguments exceed 262144 UTF-8 bytes")
    return validate_write_arguments(strict_json.loads(raw))


def action(call):
    arguments = parse(call["function"]["arguments"])
    return {
        "tool": NAME,
        "arguments": arguments,
        "tool_call_id": call["id"],
        "command": NAME + " " + json.dumps(arguments["path"], ensure_ascii=True),
    }


@dataclass(frozen=True)
class RejectedDraft:
    """An inert copy of one refused scratch write, owned by the outer attempt."""

    source: Path
    sha256: str
    number: int

    def __post_init__(self):
        if type(self.number) is not int or not 1 <= self.number <= MAX_CALLS:
            raise ValueError("Invalid draft number")

    @property
    def path(self):
        return f"/drafts/d{self.number:04d}"

    def notice(self):
        return (
            f"Your exact draft is read-only at {self.path} for this attempt. "
            "Use Bash to copy it to a path you choose instead of retyping it."
        )

    def validated_bytes(self, output: Path) -> bytes:
        # Never bind a model-selected path, a directory or another attempt's files.
        if self.source != output / f"tool-{self.number:03d}.draft":
            raise ValueError("Invalid draft identity")
        info = self.source.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > WRITE_TEXT_BYTES
        ):
            raise ValueError("Invalid draft file")
        data = self.source.read_bytes()
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise ValueError("Invalid draft content")
        return data


def rejected_draft(output, number, arguments, result):
    """Both runtimes refuse /tmp, but native wraps the error in stdout."""
    if result.get("returncode") != 1 or not arguments["path"].startswith("/tmp/"):
        return None
    try:
        error = json.loads(result.get("stderr") or result.get("stdout") or "")
    except json.JSONDecodeError:
        return None
    if isinstance(error, dict):
        error = error.get("error", error)
    if not isinstance(error, dict) or error.get("code") != "PATH_NOT_ALLOWED":
        return None
    data = validate_write_arguments(arguments)["content"].encode()
    source = output / f"tool-{number:03d}.draft"
    draft = RejectedDraft(source, hashlib.sha256(data).hexdigest(), number)
    with source.open("xb") as stream:
        stream.write(data)
    return draft
