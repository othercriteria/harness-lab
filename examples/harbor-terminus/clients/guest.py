"""Runs only inside a disposable client container. Stdout is the relay."""

import json
import os
import shlex
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

lock = threading.Lock()
wire = sys.stdout


def exchange(kind, data):
    with lock:
        print(json.dumps([kind, data]), file=wire, flush=True)
        return json.loads(sys.stdin.readline())


def exec_command(command: str, cwd: str | None = None) -> str:
    """Run Bash in the task workspace. Returns output and nonzero exit status."""
    if cwd:
        command = f"cd -- {shlex.quote(cwd)} && (\n{command}\n)"
    return exchange("shell", command)


def read_file(path: str) -> str:
    """Read a task file."""
    return exec_command(f"cat -- {shlex.quote(path)}")


def write_file(path: str, content: str) -> str:
    """Write a task file, creating parent directories."""
    p = shlex.quote(path)
    return exec_command(
        f'mkdir -p -- "$(dirname -- {p})" && printf %s {shlex.quote(content)} > {p} && echo ok'
    )


def list_directory(path: str = ".") -> str:
    """List files and directories."""
    return exec_command(f"ls -la -- {shlex.quote(path)}")


def find_files(pattern: str, path: str = ".") -> str:
    """Find files matching a glob pattern."""
    return exec_command(
        f"find {shlex.quote(path)} -name {shlex.quote(pattern)} -type f | head -50"
    )


def search_content(pattern: str, path: str = ".", file_glob: str = "") -> str:
    """Search files using grep."""
    flag = f"--include={shlex.quote(file_glob)}" if file_glob else ""
    return exec_command(
        f"grep -rn {flag} -- {shlex.quote(pattern)} {shlex.quote(path)} | head -100"
    )


def apply_patch(patch: str) -> str:
    """Apply a unified diff in the task."""
    return exec_command(
        f"printf %s {shlex.quote(patch)} | patch -p1 --no-backup-if-mismatch"
    )


def mcp(data):
    method = data["method"]
    if method == "initialize":
        result = dict(
            protocolVersion=data["params"]["protocolVersion"],
            capabilities={"tools": {}},
            serverInfo={"name": "task", "version": "1"},
        )
    elif method == "tools/list":
        result = {
            "tools": [
                dict(
                    name="bash",
                    description=exec_command.__doc__,
                    inputSchema=dict(
                        type="object",
                        properties={"command": {"type": "string"}},
                        required=["command"],
                        additionalProperties=False,
                    ),
                )
            ]
        }
    elif method == "tools/call" and data["params"]["name"] == "bash":
        result = {
            "content": [
                {
                    "type": "text",
                    "text": exec_command(data["params"]["arguments"]["command"]),
                }
            ]
        }
    elif method == "ping":
        result = {}
    else:
        return dict(
            jsonrpc="2.0",
            id=data["id"],
            error=dict(code=-32601, message="Method not found"),
        )
    return dict(jsonrpc="2.0", id=data["id"], result=result)


def stream(reply):
    # Reframe a complete local reply for the streaming OpenAI-compatible SDK.
    choice = reply["choices"][0]
    delta = choice["message"].copy()
    for i, call in enumerate(delta.get("tool_calls") or []):
        call["index"] = i
    base = {k: reply[k] for k in ("id", "model", "created")}

    def event(message, finish=None):
        chunk = dict(
            **base,
            object="chat.completion.chunk",
            choices=[dict(index=0, delta=message, finish_reason=finish)],
        )
        if finish:
            chunk["usage"] = reply["usage"]
        return "data: " + json.dumps(chunk) + "\n\n"

    return (
        event(delta) + event({}, choice["finish_reason"]) + "data: [DONE]\n\n"
    ).encode()


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(405)  # Stateless MCP, no server-initiated stream.

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        mime = "application/json"
        if self.path == "/mcp":
            if "id" not in data:
                self.send_response(202)
                self.end_headers()
                return
            body = json.dumps(mcp(data)).encode()
        elif self.path == "/v1/chat/completions":
            reply = exchange("chat", data)
            if data.get("stream"):
                body = stream(reply)
                mime = "text/event-stream"
            else:
                body = json.dumps(reply).encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def rlm(origin, model, instruction):
    import dspy

    class RemoteTaskInterpreter(dspy.LocalInterpreter):
        execution_instructions = (
            dspy.LocalInterpreter.execution_instructions
            + " This REPL is a separate scratch container. Its files, processes and "
            "Python version can differ from the task. Inspect, edit and verify the "
            "actual task through the supplied task tools, including exec_command. "
            "All model calls here share one serialized backend with a 32,768-token "
            "window per request, including subqueries."
        )

    lm = dspy.LM(
        "openai/" + model,
        api_base=origin + "/v1",
        api_key="local",
        model_type="chat",
        max_tokens=16000,
        cache=False,
        num_retries=0,
    )
    agent = dspy.RLM(
        "instruction, file_tree -> solution",
        max_iters=20,
        max_llm_calls=50,
        max_output_chars=10000,
        tools=[
            exec_command,
            read_file,
            write_file,
            list_directory,
            find_files,
            search_content,
            apply_patch,
        ],
        interpreter_factory=RemoteTaskInterpreter,
    )
    with dspy.context(lm=lm):
        pred = agent(
            instruction=instruction,
            file_tree=exec_command("find . -maxdepth 3 -type f | head -200"),
        )
    print(json.dumps(pred.toDict(), default=str), file=sys.stderr)
    return pred.solution


def opencode(origin, model, instruction, v2):
    key = "lab/" + model
    provider = dict(
        name="Lab",
        npm="@ai-sdk/openai-compatible",
        options=dict(baseURL=origin + "/v1", apiKey="local"),
        models={model: dict(name=model, limit=dict(context=32768, output=16384))},
    )
    server = dict(type="remote", url=origin + "/mcp", oauth=False)
    cfg = dict(
        provider={"lab": provider},
        model=key,
        small_model=key,
        permission={"*": "deny", "task_*": "allow"},
        mcp={"task": server},
        autoupdate=False,
        share="disabled",
    )
    args = [
        "oc2" if v2 else "oc1",
        "run",
        "--model",
        key,
        "--format=json",
        "--thinking",
        "--title",
        "Harbor",
    ]
    if v2:
        args += ["--standalone", "--auto"]
    os.environ.update(
        OPENCODE_CONFIG_CONTENT=json.dumps(cfg),
        OPENCODE_DISABLE_MODELS_FETCH="true",
        OPENCODE_DISABLE_AUTOUPDATE="true",
        OPENCODE_DISABLE_DEFAULT_PLUGINS="true",
    )
    message = (
        "The task workspace is remote. Use the task MCP Bash tool for all workspace access.\n\n"
        + instruction
    )
    with subprocess.Popen(
        args + [message], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE
    ) as proc:
        return cli_ending(proc.stdout, proc.wait)


def cli_ending(lines, wait):
    """A background summary may be the last model call. Use the CLI's own final step."""
    messages = {}
    last = None
    error = False
    for line in lines:
        sys.stderr.buffer.write(line)
        event = json.loads(line)
        part = event.get("part") or {}
        kind = event.get("type")
        if kind == "text":
            messages.setdefault(part["messageID"], []).append(part["text"])
        elif kind == "step_finish":
            last = part
        elif kind == "error":
            error = True
    if wait() or error or not last or last.get("reason") != "stop":
        raise RuntimeError("OpenCode stopped without a clean final step")
    return "\n".join(messages.get(last["messageID"], []))


def main():
    sys.stdout = sys.stderr
    Path.home().mkdir(exist_ok=True)
    client, model, instruction = json.loads(sys.stdin.readline())
    server = ThreadingHTTPServer(("127.0.0.1", 8080), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = "http://127.0.0.1:8080"
    final = (
        rlm(origin, model, instruction)
        if client == "rlm"
        else opencode(origin, model, instruction, client == "oc2")
    )
    exchange("end", final)


if __name__ == "__main__":
    main()
