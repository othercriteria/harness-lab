"""Run the pinned pi CLI outside the task with four remotely executed native tools."""

import contextlib
import hashlib
import http.client
import json
import math
import os
import shutil
import signal
import socketserver
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
PACKAGE = "@earendil-works/pi-coding-agent"
VERSION = json.loads((HERE / "pi/package.json").read_bytes())["dependencies"][PACKAGE]
NODE = "v24.19.0"
TOOLS = {"read", "write", "edit", "bash"}


def staged_runtime(root):
    stage = root / "pi"
    if (stage / "package-lock.json").read_bytes() != (
        HERE / "pi/package-lock.json"
    ).read_bytes():
        raise ValueError("Stage pi using the checked-in npm lockfile")
    package = stage / "node_modules" / PACKAGE
    if json.loads((package / "package.json").read_bytes())["version"] != VERSION:
        raise ValueError("Unexpected pi version")
    node = Path(shutil.which("node")).resolve()
    if subprocess.check_output([node, "--version"], text=True).strip() != NODE:
        raise ValueError(f"This comparison uses Node {NODE}")
    return node


def docker_tool(cid, command, timeout, *, image=False, preview=False):
    request = {
        "mode": "view_image" if image else "execute",
        "args": command if image else {"command": command},
        "timeout": timeout,
        "bash_preview": preview and not image,
    }
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "-e",
            "HOME=/tmp/worker-home",
            "-e",
            "GIT_TERMINAL_PROMPT=0",
            cid,
            "python3",
            "-I",
            "-S",
            "/opt/harness-worker/container_tool.py",
        ],
        input=json.dumps(request).encode(),
        capture_output=True,
        check=True,
        timeout=timeout + 10,
    )
    packet = json.loads(result.stdout)
    if not image and not packet["quiescence"]["verified"]:
        raise RuntimeError("Task descendants did not quiesce")
    return packet


def model_request(data, *, model, sampling, first, warm, max_tokens):
    """pi advertises four native tools on agent turns and none for a summary."""
    names = [tool["function"]["name"] for tool in data.get("tools", [])]
    if (first or names) and (len(names) != len(TOOLS) or set(names) != TOOLS):
        raise ValueError("Unexpected active pi tools")
    if data["model"] != model:
        raise ValueError("Unexpected model")
    payload = {**data, **sampling}
    requested = payload.pop(
        "max_completion_tokens", payload.get("max_tokens", max_tokens)
    )
    payload["max_tokens"] = 1 if warm else min(requested, max_tokens)
    if warm:
        payload["stream"] = False
        payload.pop("stream_options", None)
    return payload


class PiImages:
    """Use the Worker decoder. Give pi one active image, bound to a real tool receipt."""

    def __init__(self, output, cwd, tool):
        self.output = output
        self.cwd = cwd
        self.tool = tool
        self.image_attempts = 0
        self.latest = None
        self.last_image_turn = None

    def remote(self, mode, args, *, timeout):
        if mode != "view_image":
            raise ValueError("Expected image read")
        return self.tool(args, timeout, image=True)

    def read(self, path, call_id, remaining, *, turn):
        import base64

        from harness_lab.tools import vision

        if not isinstance(path, str) or not isinstance(call_id, str):
            raise ValueError("Expected pi path and tool call id")
        if self.last_image_turn == turn:
            return {"error": "Only one PNG per turn. Read this image on the next turn."}
        if path.startswith(self.cwd + "/"):
            path = path[len(self.cwd) + 1 :]
        path = path.removeprefix("./")
        try:
            action = vision.action(
                {"id": call_id, "function": {"arguments": json.dumps({"path": path})}}
            )
        except ValueError as error:
            return {"error": str(error).replace("/workspace", self.cwd)}
        self.agent_deadline = time.monotonic() + remaining
        self.image_attempts += 1
        prefix = self.output / f"image-{self.image_attempts:03d}"
        result = vision.inspect(self, action, prefix, remaining - 5)
        if result["returncode"]:
            return {"error": result["output"]}
        digest = result["image"]["png_sha256"]
        png = (self.output / "images" / (digest + ".png")).read_bytes()
        if hashlib.sha256(png).hexdigest() != digest:
            raise ValueError("pi image snapshot changed")
        self.last_image_turn = turn
        data = base64.b64encode(png).decode("ascii")
        self.latest = (
            "data:image/png;base64," + data,
            {"receipt": prefix.name, "png_sha256": digest},
        )
        return {"data": data, "visible": result}


def archive_request(path, data, images):
    """Accept only an exact issued snapshot, never a client-supplied URL."""
    body = json.dumps(data)
    refs = []
    for message in data.get("messages", []):
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for i, part in enumerate(content):
            if part.keys() == {"type", "text"} and part["type"] == "text":
                continue
            if (
                not images
                or not images.latest
                or refs
                or message.get("role") != "user"
                or part != {"type": "image_url", "image_url": {"url": images.latest[0]}}
            ):
                raise ValueError("Unexpected pi media")
            refs.append(images.latest[1])
            content[i] = {"type": "image_ref", **refs[0]}
    archived = json.dumps(data) if refs else body
    if len(archived.encode()) > 2 * 1024 * 1024:
        raise ValueError("Oversize pi text request")
    path.write_text(archived)
    if refs:
        path.with_suffix(".media.json").write_text(
            json.dumps(
                {
                    "attachments": refs,
                    "wire_sha256": hashlib.sha256(body.encode()).hexdigest(),
                }
            )
        )
    return body


def tool_budget(seconds):
    if type(seconds) not in (float, int) or not 0 < seconds < math.inf:
        raise ValueError("Expected a finite positive command timeout")
    return seconds


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        bridge = self.server
        try:
            size = int(self.headers["Content-Length"])
            images = getattr(bridge, "images", None)
            if not 0 < size <= (5 if images else 2) * 1024 * 1024:
                raise ValueError("Oversize request")
            if bridge.error:
                raise RuntimeError("Previous bridge failure")
            data = json.loads(self.rfile.read(size))
            if self.path == "/tool" and bridge.tool:
                if not bridge.tool_lock.acquire(timeout=bridge.remaining()):
                    raise TimeoutError("Pi deadline elapsed waiting for a tool")
                try:
                    if images and "image_path" in data:
                        reply = images.read(
                            data["image_path"],
                            data["call_id"],
                            bridge.remaining(),
                            turn=bridge.calls,
                        )
                    else:
                        requested = data.get("timeout", bridge.tool_seconds)
                        effective = min(
                            tool_budget(requested),
                            bridge.tool_seconds,
                            bridge.remaining(),
                        )
                        preview = data.get("preview") is True and getattr(
                            bridge, "bash_preview", False
                        )
                        reply = bridge.tool(
                            data["command"],
                            effective,
                            **({"preview": True} if preview else {}),
                        )
                        if preview and "preview" in reply:
                            bridge.previews += 1
                            path = (
                                bridge.output
                                / f"bash-preview-{bridge.previews:03d}.json"
                            )
                            path.write_text(
                                json.dumps(
                                    {
                                        "command": data["command"],
                                        "request": bridge.calls,
                                        **reply,
                                    }
                                )
                            )
                            reply = {
                                k: v
                                for k, v in reply.items()
                                if k not in ("stdout", "stderr")
                            }
                        reply["effective_seconds"] = effective
                finally:
                    bridge.tool_lock.release()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(reply).encode())
                return
            if self.path != "/v1/chat/completions":
                raise ValueError("Unsupported bridge operation")
            data = model_request(
                data,
                model=bridge.model,
                sampling=bridge.sampling,
                first=bridge.calls == 0,
                warm=bridge.warm,
                max_tokens=bridge.max_tokens,
            )
            bridge.calls += 1
            if bridge.calls > (1 if bridge.warm else bridge.max_requests):
                raise ValueError("Request limit reached")
            path = bridge.output / f"request-{bridge.calls:03d}.json"
            body = archive_request(path, data, images)
            with contextlib.closing(
                http.client.HTTPConnection(
                    "127.0.0.1", bridge.port, timeout=bridge.remaining()
                )
            ) as conn:
                conn.request(
                    "POST",
                    self.path,
                    body,
                    {"Content-Type": "application/json"},
                )
                response = conn.getresponse()
                if response.status != 200:
                    # pi uses provider diagnostics to decide whether to compact and retry.
                    body = response.read(65536)
                    path.with_suffix(".http-error.json").write_text(
                        json.dumps(
                            {
                                "status": response.status,
                                "body": body.decode(errors="replace"),
                            }
                        )
                    )
                    self.send_response(response.status)
                    self.send_header(
                        "Content-Type",
                        response.getheader("Content-Type") or "application/json",
                    )
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if bridge.warm:
                    (bridge.output / "warmup.json").write_bytes(response.read())
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    chunk = {
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"role": "assistant", "content": "ready"},
                                "finish_reason": "stop",
                            }
                        ]
                    }
                    self.wfile.write(
                        b"data: " + json.dumps(chunk).encode() + b"\n\ndata: [DONE]\n\n"
                    )
                    return
                self.send_response(200)
                self.send_header("Content-Type", response.getheader("Content-Type"))
                self.end_headers()
                while chunk := response.read1(65536):
                    self.wfile.write(chunk)
        except (ConnectionResetError, BrokenPipeError):
            return
        except Exception as error:
            bridge.error = repr(error)
            self.send_error(502, type(error).__name__)


class Bridge(socketserver.ThreadingUnixStreamServer):
    """Join outstanding bounded operations before leaving the attempt."""

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("Pi deadline elapsed")
        return left


def session_tail(sessions):
    (path,) = sessions.glob("*.jsonl")
    last = {}
    with path.open() as stream:
        for line in stream:
            event = json.loads(line)
            if event.get("type") == "message":
                last = event["message"]
    return path, last


def empty_length_stop(message):
    return (
        message.get("role") == "assistant"
        and message.get("stopReason") == "length"
        and all(
            part["type"] == "thinking"
            or (part["type"] == "text" and not part["text"].strip())
            for part in message["content"]
        )
    )


def invoke_pi(args, prompt, output, bridge):
    before = bridge.calls
    with (output / "pi.log").open("ab") as log:
        child = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=log, stderr=log, start_new_session=True
        )
        try:
            child.communicate(prompt.encode(), timeout=bridge.remaining())
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    if child.returncode or bridge.error or bridge.calls == before:
        raise RuntimeError(
            f"pi exit {child.returncode}, calls {bridge.calls}, bridge {bridge.error}; see {output}/pi.log"
        )


def resume_once(args, sessions, bridge):
    session, last = session_tail(sessions)
    if not empty_length_stop(last) or bridge.calls >= bridge.max_requests:
        return
    prompt = (
        "Your last reply hit the output limit without a visible answer. "
        "Continue the original task from the current workspace. Take a concrete "
        "next step or give your final handoff if finished."
    )
    if bridge.images:
        bridge.images.latest = None
        prompt += " Previous images are no longer attached. Read a PNG again if needed."
    # The optional recovery experiment has its own retention target.
    # Keep the original invocation's settings intact for comparison.
    settings = bridge.output / "settings.json"
    config = json.loads(settings.read_bytes())
    config["compaction"] = {"keepRecentTokens": 4096}
    resumed_settings = bridge.output / "resume-settings.json"
    resumed_settings.write_text(json.dumps(config))
    args = [str(resumed_settings) if arg == str(settings) else arg for arg in args]
    prior = session.read_bytes()
    receipt = {
        "trigger": "empty_length_stop",
        "session": session.name,
        "prior_session_bytes": len(prior),
        "prior_session_sha256": hashlib.sha256(prior).hexdigest(),
        "prior_calls": bridge.calls,
        "max_calls": bridge.max_requests,
        "seconds_remaining": bridge.remaining(),
        "prompt": prompt,
    }
    (bridge.output / "continuation.json").write_text(json.dumps(receipt, indent=2))
    invoke_pi(
        [*args, "--session", "/sessions/" + session.name], prompt, bridge.output, bridge
    )
    current = session.read_bytes()
    if (
        session_tail(sessions)[0] != session
        or len(current) <= len(prior)
        or not current.startswith(prior)
    ):
        raise RuntimeError("pi continuation replaced the original session")


def pi_settings(keep_recent_tokens):
    settings = {"retry": {"enabled": False, "provider": {"maxRetries": 0}}}
    if keep_recent_tokens is not None:
        settings["compaction"] = {"keepRecentTokens": keep_recent_tokens}
    return settings


def run_pi(
    root,
    output,
    instruction,
    cwd,
    origin,
    model,
    sampling,
    *,
    seconds,
    tool=None,
    tool_seconds=60,
    max_tokens=8192,
    max_requests=128,
    vision_enabled=False,
    continue_on_length=False,
    image_hint=False,
    skip_final_compaction=False,
    bash_preview=False,
    keep_recent_tokens=None,
):
    """A missing tool transport selects a one-token preflight before the scored clock."""
    if image_hint and not vision_enabled:
        raise ValueError("Image hint requires vision")
    tool_budget(tool_seconds)
    node = staged_runtime(root)
    closure = subprocess.check_output(
        ["nix-store", "--query", "--requisites", node.parents[1]], text=True
    ).splitlines()
    if not closure or any(Path(path).parent != Path("/nix/store") for path in closure):
        raise RuntimeError("Invalid Node runtime closure")
    closure_mounts = [
        arg for path in sorted(closure) for arg in ("--ro-bind", path, path)
    ]
    addr = urlsplit(origin)
    if addr.hostname != "127.0.0.1" or origin != f"http://127.0.0.1:{addr.port}":
        raise ValueError("Expected an owned local origin")
    output.mkdir(exist_ok=False, parents=True)
    output = output.resolve()
    sessions = output / "sessions"
    sessions.mkdir()
    models = {
        "providers": {
            "lab": {
                "baseUrl": "http://127.0.0.1:18888/v1",
                "api": "openai-completions",
                "apiKey": "local-placeholder",
                "compat": {
                    "supportsDeveloperRole": False,
                    "supportsReasoningEffort": False,
                },
                "models": [
                    {
                        "id": model,
                        "reasoning": True,
                        "input": ["text", "image"] if vision_enabled else ["text"],
                        "contextWindow": 32768,
                        "maxTokens": max_tokens,
                    }
                ],
            }
        }
    }
    config = output / "models.json"
    config.write_text(json.dumps(models))
    settings = output / "settings.json"
    settings.write_text(json.dumps(pi_settings(keep_recent_tokens)))
    warm = tool is None
    with tempfile.TemporaryDirectory() as tmp:
        sock = Path(tmp) / "bridge"
        with Bridge(str(sock), Handler) as bridge:
            bridge.output, bridge.tool, bridge.warm = output, tool, warm
            bridge.bash_preview = bash_preview
            bridge.previews = 0
            bridge.port, bridge.model, bridge.sampling = addr.port, model, sampling
            bridge.tool_seconds = tool_seconds
            bridge.max_tokens, bridge.max_requests = max_tokens, max_requests
            bridge.calls, bridge.error = 0, None
            bridge.tool_lock = threading.Lock()
            bridge.images = PiImages(output, cwd, tool) if vision_enabled else None
            args = [
                "bwrap",
                "--unshare-all",
                "--die-with-parent",
                "--new-session",
                "--clearenv",
                *closure_mounts,
                "--dev",
                "/dev",
                "--proc",
                "/proc",
                "--tmpfs",
                "/tmp",
                *(["--setenv", "LAB_PI_BASH_PREVIEW", "1"] if bash_preview else []),
                *(["--setenv", "LAB_PI_VISION", "1"] if vision_enabled else []),
                *(["--setenv", "LAB_PI_IMAGE_HINT", "1"] if image_hint else []),
                "--dir",
                "/home/pi",
                "--dir",
                "/config",
                "--dir",
                cwd,
                "--setenv",
                "HOME",
                "/home/pi",
                "--setenv",
                "PI_CODING_AGENT_DIR",
                "/config",
                "--setenv",
                "PATH",
                str(node.parent),
                "--setenv",
                "LAB_PI_TOOL_SECONDS",
                str(tool_seconds),
                "--setenv",
                "PI_OFFLINE",
                "1",
                "--ro-bind",
                str(config),
                "/config/models.json",
                "--ro-bind",
                str(settings),
                "/config/settings.json",
                "--ro-bind",
                str(root / "pi"),
                "/runtime",
                "--ro-bind",
                str(HERE / "pi"),
                "/adapter",
                "--ro-bind",
                str(sock),
                "/bridge.sock",
                "--bind",
                str(sessions),
                "/sessions",
                "--chdir",
                cwd,
                str(node),
                "--import",
                "/adapter/relay.mjs",
                f"/runtime/node_modules/{PACKAGE}/dist/cli.js",
                "-p",
                "--offline",
                "--no-approve",
                "--no-builtin-tools",
                "--no-extensions",
                "-e",
                "/adapter/remote-tools.mjs",
                *(
                    ["-e", "/adapter/one-shot.mjs"]
                    if skip_final_compaction and not warm
                    else []
                ),
                "--no-context-files",
                "--no-skills",
                "--no-themes",
                "--no-prompt-templates",
                "--session-dir",
                "/sessions",
                "--provider",
                "lab",
                "--model",
                model,
                "--thinking",
                "medium",
            ]
            thread = threading.Thread(target=bridge.serve_forever, daemon=True)
            bridge.deadline = time.monotonic() + seconds
            thread.start()
            try:
                invoke_pi(args, instruction, output, bridge)
                if not warm and continue_on_length:
                    resume_once(args, sessions, bridge)
            finally:
                bridge.shutdown()
                thread.join()
    if warm:
        if not (output / "warmup.json").is_file():
            raise RuntimeError("No completed backend warmup")
        return
    _, last = session_tail(sessions)
    if (
        last.get("role") != "assistant"
        or last.get("stopReason") != "stop"
        or not any(
            part.get("type") == "text" and part.get("text", "").strip()
            for part in last["content"]
        )
    ):
        raise RuntimeError("pi stopped without a clean final assistant message")


def qwen_sampling(seed, qwen, reasoning_tokens=None):
    if reasoning_tokens is None and qwen:
        reasoning_tokens = 2048
    return {
        "seed": seed,
        "temperature": 0.6,
        "cache_prompt": True,
        **(
            {
                "reasoning_budget_tokens": reasoning_tokens,
                "reasoning_budget_message": "",
            }
            if reasoning_tokens is not None
            else {}
        ),
    }


def pi_options(profile, seed, reasoning_tokens=None):
    from worker_profile import (
        PI_REGISTRY_PROFILES,
        QWEN_PROFILE,
        VISION_PROFILES,
        registered_profile,
    )

    sampling = qwen_sampling(seed, profile == QWEN_PROFILE, reasoning_tokens)
    if profile in PI_REGISTRY_PROFILES:
        sampling.update(registered_profile(profile)["sampling"])
    return {"sampling": sampling, "vision_enabled": profile in VISION_PROFILES}


if __name__ == "__main__":
    import argparse
    import sys
    from functools import partial

    from prepare import WORKDIR
    from worker_profile import model_name

    sys.path.insert(0, str(HERE.parents[1]))

    parser = argparse.ArgumentParser()
    parser.add_argument("--continue-on-length", action="store_true")
    parser.add_argument("--skip-final-compaction", action="store_true")
    parser.add_argument("--keep-recent-tokens", type=int)
    parser.add_argument("--bash-preview", action="store_true")
    parser.add_argument("--image-hint", action="store_true")
    parser.add_argument("inputs", nargs=8)
    parser.add_argument("reasoning", type=int, nargs="?")
    options = parser.parse_args()
    root, output, task, origin, profile, seed, seconds, cid = options.inputs
    run_pi(
        Path(root),
        Path(output),
        sys.stdin.read(),
        WORKDIR[task],
        origin,
        model_name(profile),
        **pi_options(profile, int(seed), options.reasoning),
        continue_on_length=options.continue_on_length,
        image_hint=options.image_hint,
        bash_preview=options.bash_preview,
        keep_recent_tokens=options.keep_recent_tokens,
        skip_final_compaction=options.skip_final_compaction,
        seconds=float(seconds),
        tool=partial(docker_tool, cid),
    )
