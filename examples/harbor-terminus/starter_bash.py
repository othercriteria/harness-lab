"""WordNet experiment. Own one long shell on frozen public inputs per attempt."""

import json
import os
import subprocess
import tempfile
import time

from harness_lab.runtime.control import UnsafeCleanup, defer_launch_signals
from harness_lab.runtime.sandbox import write_json
from harness_lab.tools.arguments import load_arguments
from harness_lab.tools.command_timeout import long_command_cpu

LIFETIME = 660
HANDLE = "starter-1"


def tools(mode):
    if mode == "off":
        return []
    asynchronous = mode == "async"
    behavior = (
        "Returns immediately. Work independently while it runs on the shared CPU. "
        "Completion is reported with your next tool result. Use starter_job to wait or cancel. "
        "Finishing the attempt cancels unfinished work."
        if asynchronous
        else "Waits for completion before you can continue."
    )
    start = {
        "name": "starter_bash",
        "description": (
            f"Once per attempt, run a long Bash command for up to {LIFETIME} seconds within remaining agent time. "
            "Run on a read-only copy of the initial /app, without live edits, /proc or /dev. "
            "Print the rows you need to stdout. Ordinary bash can read them from /starter.stdout after exit "
            "(128 KiB combined output limit). Files redirected to this shell's /tmp stay private. "
            + behavior
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["command"],
            "properties": {"command": {"type": "string"}},
        },
    }
    control = {
        "name": "starter_job",
        "description": "Inspect starter-1. Wait up to wait_seconds (default 0) for completion or cancel it. Call alone.",
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["handle"],
            "properties": {
                "handle": {"type": "string", "enum": [HANDLE]},
                "wait_seconds": {"type": "integer", "minimum": 0, "maximum": LIFETIME},
                "cancel": {"type": "boolean"},
            },
        },
    }
    return [
        {"type": "function", "function": t}
        for t in ([start, control] if asynchronous else [start])
    ]


class Starter:
    def __init__(self, env):
        self.env = env
        self.proc = None
        self.terminal = None
        self.delivered = False

    def action(self, call):
        name = call["function"]["name"]
        args = load_arguments(call["function"]["arguments"])
        if not isinstance(args, dict):
            raise ValueError("Expected an object")
        if name == "starter_bash":
            command = args.get("command")
            if (
                set(args) != {"command"}
                or not isinstance(command, str)
                or not command.strip()
                or "\0" in command
                or len(command.encode()) > self.env.max_command_bytes
            ):
                raise ValueError("Expected a nonempty bounded Bash command")
        else:
            wait, cancel = args.get("wait_seconds", 0), args.get("cancel", False)
            if (
                set(args) - {"handle", "wait_seconds", "cancel"}
                or args.get("handle") != HANDLE
                or type(wait) is not int
                or not 0 <= wait <= LIFETIME
                or type(cancel) is not bool
                or (cancel and wait)
            ):
                raise ValueError(
                    "Use handle starter-1 with a bounded wait or cancel=true"
                )
        return {
            "tool": name,
            "command": name + " " + json.dumps(args),
            "arguments": args,
            "tool_call_id": call["id"],
        }

    def launch(self, command, seconds):
        self.started = time.monotonic()
        self.budget = seconds
        self.log = tempfile.TemporaryFile()
        with defer_launch_signals():
            self.proc = subprocess.Popen(
                self.env.docker_command(), stdin=subprocess.PIPE, stdout=self.log
            )
            self.proc.stdin.write(
                json.dumps(
                    {
                        "mode": "starter",
                        "args": {"command": command},
                        "timeout": seconds,
                    }
                ).encode()
                + b"\n"
            )
            self.proc.stdin.flush()

    def status(self, wait=0, cancel=False):
        if self.terminal:
            return self.terminal
        if cancel:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5 if cancel else wait)
        except subprocess.TimeoutExpired:
            if cancel or time.monotonic() > self.started + self.budget + 10:
                raise UnsafeCleanup("Starter supervisor did not return")
            return {
                "handle": HANDLE,
                "state": "running",
                "age_seconds": round(time.monotonic() - self.started, 3),
                "budget_seconds": self.budget,
            }
        self.proc.stdin.close()
        if self.proc.returncode:
            raise UnsafeCleanup("Missing starter supervisor receipt")
        lines = os.pread(self.log.fileno(), 2 << 20, 0).splitlines()
        result = json.loads(lines[-1])
        if result["quiescence"].get("verified") is not True:
            raise UnsafeCleanup("Starter descendants unaccounted for")
        self.terminal = {
            "handle": HANDLE,
            "state": "cancelled"
            if result["stopped_by"] == "cancelled"
            else "stopped"
            if result["stopped_by"]
            else "finished",
            "budget_seconds": self.budget,
            "age_seconds": round(time.monotonic() - self.started, 3),
            "command_wall_seconds": round(result["wall_seconds"], 3),
            **long_command_cpu(result),
            "returncode": result["returncode"],
            "stopped_by": result["stopped_by"],
            "stdout_path": "/starter.stdout",
            "quiescence": result["quiescence"],
        }
        write_json(
            self.env.output / "starter-terminal.json", {**result, "job": self.terminal}
        )
        self.log.close()
        return self.terminal

    def preview(self):
        if self.terminal:
            raw = json.loads((self.env.output / "starter-terminal.json").read_bytes())
        else:
            line, end, _ = os.pread(self.log.fileno(), 16384, 0).partition(b"\n")
            if not end:
                return ""
            raw = json.loads(line).get("preview", {})
        return raw.get("stdout", "") + raw.get("stderr", "")

    def operate(self, action, asynchronous, prefix, available):
        started = time.monotonic()
        args = action["arguments"]
        write_json(
            prefix.with_suffix(".request.json"),
            {"mode": "starter", "name": action["tool"], "arguments": args},
        )
        error = None
        job = None
        if action["tool"] == "starter_bash":
            if self.proc:
                error = "The single starter command has already been used."
            elif available <= 0:
                error = "No starter command time remains."
            else:
                seconds = min(available, LIFETIME)
                self.launch(args["command"], seconds)
                job = self.status(0 if asynchronous else seconds + 5)
                if not asynchronous and not self.terminal:
                    raise UnsafeCleanup("Synchronous starter has no terminal receipt")
        elif not self.proc:
            error = "No starter command has been launched."
        else:
            job = self.status(
                min(available, args.get("wait_seconds", 0)), args.get("cancel", False)
            )
        if not job and self.proc:
            job = self.status()
        text = error or self.preview()
        self.delivered = self.terminal is not None
        result = {
            "starter_job": job,
            "wall_seconds": round(time.monotonic() - started, 3),
            "returncode": -1 if error else job.get("returncode"),
            "exception_info": error or job.get("stopped_by") or "",
            "output": text[:12000],
            "truncated": len(text) > 12000
            or bool(text and not self.terminal and not error),
        }
        write_json(prefix.with_suffix(".result.json"), result)
        # A context reset needs the live workspace quiescent. This tool has no
        # writer there. Job-tree quiescence belongs to the terminal receipt.
        write_json(
            prefix.with_suffix(".cleanup.json"),
            {
                "verified": True,
                "boundary": "no live workspace command",
                "starter_state": job and job["state"],
            },
        )
        return result

    def notice(self, prefix):
        if not self.proc or self.delivered:
            return {}
        status = self.status()
        if not self.terminal:
            return {}
        self.delivered = True
        write_json(prefix.with_suffix(".starter.json"), status)
        return {"starter_job": status}

    def close(self):
        if self.proc and not self.terminal:
            try:
                self.status(cancel=True)
            finally:
                if self.proc.poll() is None:
                    self.proc.kill()
                    self.proc.wait()
                self.log.close()
