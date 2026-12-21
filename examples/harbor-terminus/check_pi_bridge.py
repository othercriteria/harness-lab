"""Exercise the staged pi CLI through its real sandbox and a scripted loopback model."""

import argparse
import base64
import json
import shlex
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pi_runner import TOOLS, VERSION, run_pi, session_tail

MODEL = "bridge-control"
PATH = "sample file"
ACTIONS = [
    ("write", {"path": PATH, "content": "one\n"}),
    ("read", {"path": PATH}),
    ("edit", {"path": PATH, "edits": [{"oldText": "one", "newText": "two"}]}),
    ("bash", {"command": "printf via-bridge", "timeout": 2}),
    ("read", {"path": "image.png"}),
    ("ls", {"path": "/app"}),  # Built-in tool must be unavailable.
]


class ScriptedModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        i = len(self.server.requests) - 1
        delta = {"role": "assistant"}
        if i < len(ACTIONS):
            name, arguments = ACTIONS[i]
            delta["tool_calls"] = [
                {
                    "index": 0,
                    "id": f"call_{i}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }
            ]
            reason = "tool_calls"
        else:
            delta["content"] = "received"
            reason = "stop"
        self.respond(i, delta, reason)

    def respond(self, i, delta, reason, prompt_tokens=50):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for change, stop in [(delta, None), ({}, reason)]:
            packet = {
                "id": f"step-{i}",
                "object": "chat.completion.chunk",
                "model": MODEL,
                "choices": [{"index": 0, "delta": change, "finish_reason": stop}],
            }
            if stop:
                packet["usage"] = {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": 10,
                    "total_tokens": prompt_tokens + 10,
                }
            self.wfile.write(b"data: " + json.dumps(packet).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


def check(root, output):
    commands = []
    writes = []

    def remote(command, timeout, *, image=False):
        # Record the actual transport. Never execute commands from the CLI.
        commands.append((command, timeout))
        if image:
            return dict(
                source_size=[1, 1],
                size=[1, 1],
                source_sha256="a" * 64,
                source_bytes=70,
                rgb="AAAA",
            )
        stdout = "remote-only" if command.endswith("printf via-bridge") else ""
        if command.startswith("python3 "):
            script, path, *data = shlex.split(command)[4:]
            assert path == "/app/" + PATH
            if "open(sys.argv[1], 'rb')" in script:
                stdout = base64.b64encode(writes[-1]).decode()
            else:
                writes.append(base64.b64decode(data[0], validate=True))
        return dict(stdout=stdout, stderr="", returncode=0)

    with HTTPServer(("127.0.0.1", 0), ScriptedModel) as server:
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run_pi(
                root,
                output,
                "Exercise the remote tools.",
                "/app",
                f"http://127.0.0.1:{server.server_port}",
                MODEL,
                {"seed": 42},
                seconds=45,
                tool=remote,
                vision_enabled=True,
                max_requests=len(ACTIONS) + 1,
            )
        finally:
            server.shutdown()
            thread.join()
    requests = server.requests
    assert len(requests) == len(ACTIONS) + 1
    for request in requests:
        assert request["model"] == MODEL and request["stream"]
        assert {t["function"]["name"] for t in request["tools"]} == TOOLS
    path, last = session_tail(output / "sessions")
    messages = [
        json.loads(line).get("message", {}) for line in path.read_text().splitlines()
    ]
    results = [m for m in messages if m.get("role") == "toolResult"]
    assert [m["toolName"] for m in results] == [name for name, _ in ACTIONS]
    assert all(not m["isError"] for m in results[:-1])
    assert results[-1]["isError"] and "not found" in results[-1]["content"][0]["text"]
    assert results[1]["content"][0]["text"].strip() == "one"
    assert results[3]["content"][0]["text"].strip() == "remote-only"
    assert any(
        t == 2 and isinstance(c, str) and c.endswith("printf via-bridge")
        for c, t in commands
    )
    assert writes == [b"one\n", b"two\n"]
    assert commands[-1][0] == {"path": "image.png"}
    assert "data:image/png;base64," in json.dumps(requests[-1])
    assert "data:image/png;base64," not in path.read_text()
    assert (output / "request-006.media.json").is_file()
    replies = [m for m in messages if m.get("role") == "assistant"]
    assert [m["stopReason"] for m in replies] == ["toolUse"] * len(ACTIONS) + ["stop"]
    assert sum(m["usage"]["output"] for m in replies) == 10 * len(requests)
    assert last["content"][0]["text"] == "received"
    print(f"pi {VERSION} passed tool routing, image, stop, usage and final text checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("This check requires assertions enabled")
    check(args.root.resolve(), args.output.resolve())
