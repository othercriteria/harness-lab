"""Recorded isolated checks; file identities are evidence, never correctness claims."""

import hashlib
import json
import os
import re
import shlex
import stat
from pathlib import Path

from harness_lab import strict_json
from harness_lab.call_budget import MAX_CALLS
from harness_lab.tools.read_file import read_bytes

NAME = "run_checks"
MAX_COMMAND_BYTES = 8192
MAX_FILES = 2048
MAX_BYTES = 16 * 1024 * 1024
MAX_RECORD_BYTES = 256 * 1024
MAX_ARCHIVE_BYTES = MAX_CALLS * MAX_RECORD_BYTES
INSTRUCTION = (
    " Use run_checks(command, cwd) for verification commands. It runs in the same"
    " isolated environment as bash and records exit status, file identities immediately"
    " before/after this command, and available Git HEAD metadata."
    " files_unchanged_by_command compares these two snapshots, not the task's starting files;"
    " null means comparison unavailable. Long captured output keeps a bounded beginning and end"
    " without changing the command's exit status, so output-limiting pipelines are unnecessary."
    " Prefer separate check calls for distinct assertions. For compound shell commands,"
    " inspect the output: a final zero status does not prove earlier commands ran or passed."
    " Use a repository root as cwd"
    " for Git checks. Cite its observation ID in checkpoints and finish_attempt."
    " Read-only /checks/cNNNN.json records let bash scripts copy recorded revision"
    " IDs into delivery files without manual transcription. Records are historical:"
    " a zero exit status does not establish coverage or correctness, and observed"
    " Git HEAD alone does not prove a clean committed tree."
)
TOOL = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Run a verification command and save a historical check record. Same"
            " isolation and timeout as bash; long captured output keeps the beginning and end"
            " within the 12000-character display bound. Records the selected"
            " directory's regular files immediately before/after this command"
            " (excluding .git), observed Git"
            " HEAD, exit status and displayed output. This is not a correctness"
            " certification. Compound commands must preserve relevant exit status."
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["command", "cwd"],
            "properties": {
                "command": {
                    "type": "string",
                    "description": (
                        "Run the verification command directly; this tool already bounds displayed output."
                        " Use separate calls for checks whose individual outcomes matter."
                        " Command plus cwd wrapper must fit 8192 UTF-8 bytes."
                    ),
                },
                "cwd": {
                    "type": "string",
                    "description": "Directory under /workspace; use the repository root for Git checks.",
                },
            },
        },
    },
}


def validate(value, *, workspace_alias=None):
    if not isinstance(value, dict) or set(value) != {"command", "cwd"}:
        raise ValueError("run_checks requires command and cwd")
    command, cwd = value["command"], value["cwd"]
    if (
        not isinstance(command, str)
        or not command.strip()
        or "\0" in command
        or len(command.encode()) > MAX_COMMAND_BYTES
    ):
        raise ValueError("Check command must be nonempty text of at most 8192 bytes")
    if not isinstance(cwd, str) or not cwd or "\0" in cwd or len(cwd.encode()) > 512:
        raise ValueError("Invalid check directory")
    # Harbor mounts /workspace as an alias of the task's physical working
    # directory. Map only that prefix, then apply the same lexical checks.
    if workspace_alias and (
        cwd == workspace_alias or cwd.startswith(workspace_alias + "/")
    ):
        cwd = "/workspace" + cwd[len(workspace_alias) :]
    if cwd in (".", "/workspace", "/workspace/"):
        cwd = "."
    else:
        if cwd.startswith("/workspace/"):
            cwd = cwd[len("/workspace/") :]
        if cwd.startswith("/") or any(p in ("", ".", "..") for p in cwd.split("/")):
            raise ValueError(
                "Check directory must stay inside /workspace without traversal"
            )
    normalized = {"command": command, "cwd": cwd}
    if len(_shell_command(normalized).encode()) > MAX_COMMAND_BYTES:
        raise ValueError(
            "Check command plus cwd wrapper exceeds 8192 UTF-8 bytes; shorten the command"
        )
    return normalized


def action(call, *, workspace_alias=None):
    raw = call["function"]["arguments"]
    if not isinstance(raw, str) or len(raw.encode()) > 65536:
        raise ValueError("Oversized run_checks arguments")
    arguments = validate(strict_json.loads(raw), workspace_alias=workspace_alias)
    return {
        "tool": NAME,
        "arguments": arguments,
        "tool_call_id": call["id"],
        "command": NAME + " " + json.dumps(arguments, ensure_ascii=True),
    }


def shell_command(arguments):
    args = validate(arguments)
    return _shell_command(args)


def _shell_command(args):
    cwd = "/workspace" + ("/" + args["cwd"] if args["cwd"] != "." else "")
    return "cd " + shlex.quote(cwd) + " && (\n" + args["command"] + "\n)"


def git_head(workspace, cwd):
    """Read bounded metadata as data; never invoke host Git or load its config."""
    base = (cwd + "/" if cwd != "." else "") + ".git/"
    try:
        head = read_bytes(workspace, base + "HEAD").decode("ascii").strip()
        branch = None
        if head.startswith("ref: "):
            ref = head[5:]
            if not re.fullmatch(r"refs/heads/[A-Za-z0-9_./-]{1,200}", ref) or any(
                p in ("", ".", "..") for p in ref.split("/")
            ):
                return {"status": "unavailable"}
            branch = ref[len("refs/heads/") :]
            try:
                head = read_bytes(workspace, base + ref).decode("ascii").strip()
            except FileNotFoundError:
                lines = (
                    read_bytes(workspace, base + "packed-refs")
                    .decode("ascii")
                    .splitlines()
                )
                values = [
                    line.split(" ")[0] for line in lines if line.endswith(" " + ref)
                ]
                if len(values) != 1:
                    return {"status": "unavailable"}
                head = values[0]
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head):
            return {"status": "unavailable"}
        return {"status": "observed_reference_only", "branch": branch, "commit": head}
    except (OSError, UnicodeError, ValueError):
        return {"status": "unavailable"}


def identity(workspace, cwd):
    return {
        key: value for key, value in snapshot(workspace, cwd).items() if key != "files"
    }


class SnapshotUnavailable(ValueError):
    """A fixed diagnostic safe to include in model-visible evidence."""


def snapshot(workspace, cwd, *, include_git=False):
    """Hash normalized snapshot data through no-follow directory descriptors."""
    cwd = validate({"command": "true", "cwd": cwd})["cwd"]
    descriptor = None
    try:
        descriptor = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        if cwd != ".":
            for part in cwd.split("/"):
                child = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=descriptor,
                )
                os.close(descriptor)
                descriptor = child
        rows = []
        count = total = 0

        def walk(directory, relative, depth):
            nonlocal count, total
            if depth > 32:
                raise SnapshotUnavailable("Directory depth limit")
            with os.scandir(directory) as entries:
                names = []
                for entry in entries:
                    count += 1
                    if count > MAX_FILES:
                        raise SnapshotUnavailable("File count limit")
                    names.append(entry.name)
            for name in sorted(names):
                if name == ".git" and not include_git:
                    continue
                path = relative + name
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    child = os.open(
                        name,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=directory,
                    )
                    try:
                        rows.append([path, "directory"])
                        walk(child, path + "/", depth + 1)
                    finally:
                        os.close(child)
                elif stat.S_ISREG(info.st_mode):
                    total += info.st_size
                    if total > MAX_BYTES:
                        raise SnapshotUnavailable("Byte limit")
                    data = read_bytes(
                        workspace, (cwd + "/" if cwd != "." else "") + path
                    )
                    rows.append(
                        [path, info.st_mode & 0o111, hashlib.sha256(data).hexdigest()]
                    )
                else:
                    raise SnapshotUnavailable("Nonregular snapshot entry")

        walk(descriptor, "", 0)
        return {
            "status": "captured",
            "tree_sha256": hashlib.sha256(
                json.dumps(rows, ensure_ascii=True).encode()
            ).hexdigest(),
            "entries": len(rows),
            "bytes": total,
            "git_head": git_head(workspace, cwd),
            "files": {
                row[0]: {"executable": row[1], "sha256": row[2]}
                for row in rows
                if len(row) == 3
            },
        }
    except SnapshotUnavailable as exc:
        return {"status": "unavailable", "reason": str(exc)}
    except FileNotFoundError:
        return {"status": "unavailable", "reason": "Missing path"}
    except (OSError, ValueError):
        return {"status": "unavailable", "reason": "Unreadable path"}
    finally:
        if descriptor is not None:
            os.close(descriptor)


def recovery_snapshot(workspace, paths):
    """Separately sample a small list of public, root-level Harbor outputs."""
    if len(paths) > 8 or any(
        not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}", p) for p in paths
    ):
        raise ValueError("Expected bounded output filenames")
    state = snapshot(workspace, ".")
    if not paths:
        return state
    # Sample even on a successful full walk. The other endpoint may fail.
    outputs = {}
    for path in paths:
        try:
            data = read_bytes(workspace, path, maximum=1024 * 1024)
        except FileNotFoundError:
            outputs[path] = {"status": "missing"}
        except (OSError, ValueError):
            outputs[path] = {"status": "unavailable"}
        else:
            outputs[path] = {"status": "read", "sha256": hashlib.sha256(data).hexdigest()}
    state["output_sample"] = outputs
    return state


def save(directory, number, arguments, before, after, output):
    identifier = f"c{number:04d}"
    summary = {
        "id": identifier,
        "record_path": f"/checks/{identifier}.json",
        "cwd": arguments["cwd"],
        "before": before,
        "after": after,
        "files_unchanged_by_command": (
            before["tree_sha256"] == after["tree_sha256"]
            if before.get("status") == after.get("status") == "captured"
            else None
        ),
        "scope": "Selected cwd before/after this command, excluding .git; not comparison to task start or a coverage claim.",
        "returncode": output["returncode"],
        "exception_info": output["exception_info"],
    }
    record = {
        **summary,
        **{
            key: output[key]
            for key in (
                "command_budget",
                "process_cleanup",
                "wall_seconds",
                "reaped_cpu_seconds",
            )
            if key in output
        },
        "command": arguments["command"],
        "output": output["output"],
        "truncated": output["truncated"],
        "exception_info": output["exception_info"],
        "output_window": output.get("output_window"),
        "scope": "Historical command boundary snapshots of cwd, excluding .git. No claim about transient edits, dependencies elsewhere, committed-tree cleanliness, coverage or correctness.",
    }
    data = json.dumps(record, ensure_ascii=True).encode()
    if len(data) > MAX_RECORD_BYTES:
        raise ValueError("Check record byte limit")
    with (Path(directory) / (identifier + ".json")).open("xb") as stream:
        stream.write(data)
    return summary


def bounded_output(text, limit):
    """Keep diagnostics at both ends without a shell pipeline or extra execution."""
    if len(text) <= limit:
        return text, {"mode": "complete_capture", "captured_characters": len(text)}
    # Reserve a fixed part of the existing display allowance for the omission
    # notice; include it in the bound, including for non-ASCII output.
    marker = "\n[... check output middle omitted ...]\n"
    if limit <= len(marker):
        raise ValueError("Check output limit too small")
    available = limit - len(marker)
    head = available // 4
    tail = available - head
    return text[:head] + marker + text[-tail:], {
        "mode": "head_tail",
        "captured_characters": len(text),
        "head_characters": head,
        "tail_characters": tail,
        "omitted_characters": len(text) - available,
    }


def validate_archive(directory, prefix):
    archive = Path(directory)
    if (
        archive.is_symlink()
        or archive.resolve() != (prefix.parent / "checks").resolve()
    ):
        raise ValueError("Check archive must belong to this attempt")
    count = total = 0
    for path in archive.iterdir():
        count += 1
        info = path.lstat()
        total += info.st_size
        if (
            count > MAX_CALLS
            or total > MAX_ARCHIVE_BYTES
            or not stat.S_ISREG(info.st_mode)
            or not re.fullmatch(r"c[0-9]{4}\.json", path.name)
            or info.st_size > MAX_RECORD_BYTES
        ):
            raise ValueError("Invalid bounded check archive")
    return archive
