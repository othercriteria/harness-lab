"""One bounded, single-choice streaming completion from the owned loopback server."""

import http.client
import json
import math
import re
import socket
import threading
import time
from contextlib import closing, nullcontext, suppress
from dataclasses import dataclass

WIRE_LIMIT = 32 << 20
EVENT_LIMIT = 256 << 10
MESSAGE_LIMIT = 4 << 20
MAX_CALLS = 128


@dataclass(frozen=True)
class StreamResult:
    response: dict | None
    detection: dict | None
    interrupted: bool
    interrupted_reasoning: str | None = None


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field in stream")
    return data


def _nonfinite(value):
    raise ValueError("Non-finite number in stream")


class _Completion:
    def __init__(self):
        self.metadata = {}
        self.content = []
        self.reasoning = []
        self.tools = {}
        self.message_bytes = 0
        self.finish_reason = None
        self.usage = None
        self.timings = None
        self.detection = None
        self.outward = False

    def _append(self, fragments, part):
        if part is None:
            return
        if not isinstance(part, str):
            raise ValueError("Expected text in stream delta")
        self.message_bytes += len(part.encode("utf-8"))
        if self.message_bytes > MESSAGE_LIMIT:
            raise ValueError("Decoded response byte limit exceeded")
        if part:
            fragments.append(part)

    def _tool(self, tool):
        if not isinstance(tool, dict) or tool.keys() - {
            "index",
            "id",
            "type",
            "function",
        }:
            raise ValueError("Invalid tool delta")
        index = tool.get("index")
        if type(index) is not int or not 0 <= index < MAX_CALLS:
            raise ValueError("Invalid tool index")
        call = self.tools.setdefault(index, {"name": [], "arguments": []})
        for key in ("id", "type"):
            if key in tool:
                value = tool[key]
                if (
                    not isinstance(value, str)
                    or not value
                    or len(value.encode("utf-8")) > 1024
                    or (key in call and value != call[key])
                ):
                    raise ValueError("Conflicting or invalid tool identity")
                if key == "type" and value != "function":
                    raise ValueError("Unsupported tool type")
                call[key] = value
        function = tool.get("function", {})
        if not isinstance(function, dict) or function.keys() - {"name", "arguments"}:
            raise ValueError("Invalid function delta")
        for key in ("name", "arguments"):
            self._append(call[key], function.get(key))

    def add(self, chunk, detector, started):
        if not isinstance(chunk, dict) or "error" in chunk:
            raise ValueError("Invalid or failed backend stream event")
        if self.usage is not None:
            raise ValueError("Unexpected event after final usage")
        if chunk.get("object", "chat.completion.chunk") != "chat.completion.chunk":
            raise ValueError("Unexpected stream object")
        for key in ("id", "model", "system_fingerprint", "created"):
            if key in chunk:
                value = chunk[key]
                if key == "created":
                    if type(value) is not int:
                        raise ValueError("Invalid stream timestamp")
                elif not isinstance(value, str) or (
                    key in self.metadata and self.metadata[key] != value
                ):
                    raise ValueError("Inconsistent stream identity")
                # The local backend timestamps individual chunks.
                self.metadata.setdefault(key, value)
        choices = chunk.get("choices")
        if not isinstance(choices, list) or len(choices) > 1:
            raise ValueError("Expected a single-choice stream")
        if choices:
            choice = choices[0]
            if (
                not isinstance(choice, dict)
                or type(choice.get("index")) is not int
                or choice["index"] != 0
                or self.finish_reason is not None
            ):
                raise ValueError("Invalid or repeated stream choice")
            delta = choice.get("delta")
            if not isinstance(delta, dict) or delta.keys() - {
                "role",
                "content",
                "reasoning_content",
                "tool_calls",
            }:
                raise ValueError("Unsupported stream delta")
            if delta.get("role", "assistant") != "assistant":
                raise ValueError("Unexpected stream role")
            tools = delta.get("tool_calls", [])
            if tools is None:
                tools = []
            if not isinstance(tools, list):
                raise ValueError("Invalid tool call fragments")
            for tool in tools:
                self._tool(tool)
            text = delta.get("content")
            reasoning = delta.get("reasoning_content")
            self._append(self.content, text)
            self._append(self.reasoning, reasoning)
            self.outward |= bool(text) or bool(tools)
            finish = choice.get("finish_reason")
            if finish is not None:
                if not isinstance(finish, str) or not finish:
                    raise ValueError("Invalid finish reason")
                self.finish_reason = finish
            if reasoning and not self.outward and self.detection is None:
                hit = detector.feed(reasoning)
                if hit is not None:
                    self.detection = {
                        **hit,
                        "elapsed_seconds": time.monotonic() - started,
                    }
        elif self.finish_reason is None or chunk.get("usage") is None:
            raise ValueError("Unexpected empty choices")
        usage = chunk.get("usage")
        if usage is not None:
            if self.finish_reason is None or not isinstance(usage, dict):
                raise ValueError("Unexpected usage before terminal choice")
            for key in ("prompt_tokens", "completion_tokens"):
                if type(usage.get(key)) is not int or usage[key] < 0:
                    raise ValueError("Invalid final backend usage")
            if "total_tokens" in usage and (
                type(usage["total_tokens"]) is not int
                or usage["total_tokens"]
                != usage["prompt_tokens"] + usage["completion_tokens"]
            ):
                raise ValueError("Inconsistent final backend usage")
            self.usage = usage
        if self.finish_reason is not None and "timings" in chunk:
            if not isinstance(chunk["timings"], dict):
                raise ValueError("Invalid timing metadata")
            self.timings = chunk["timings"]

    def response(self):
        if self.finish_reason is None or self.usage is None:
            raise ValueError("Incomplete stream termination or missing final usage")
        message = {"role": "assistant", "content": "".join(self.content)}
        if self.reasoning:
            message["reasoning_content"] = "".join(self.reasoning)
        if self.tools:
            if set(self.tools) != set(range(len(self.tools))):
                raise ValueError("Missing streamed tool index")
            assembled = []
            for index in range(len(self.tools)):
                tool = self.tools[index]
                assembled.append(
                    {k: tool[k] for k in ("id", "type") if k in tool}
                    | {"function": {k: "".join(tool[k]) for k in ("name", "arguments")}}
                )
            message["tool_calls"] = assembled
        result = {
            **self.metadata,
            "object": "chat.completion",
            "choices": [
                {"index": 0, "finish_reason": self.finish_reason, "message": message}
            ],
            "usage": self.usage,
        }
        if self.timings is not None:
            result["timings"] = self.timings
        return result


class _StreamEnded(ValueError):
    def __init__(self, incomplete_tail):
        super().__init__("Stream ended before [DONE]")
        self.incomplete_tail = incomplete_tail


def _events(response, wire, deadline):
    """Keep the bounded raw body, including incomplete lines on loss or deadline."""
    pending = bytearray()
    lines = []
    frame_bytes = total = 0
    while True:
        data = response.read1(16384)
        available = WIRE_LIMIT - total
        if wire is not None:
            wire.write(data[:available])
        total += len(data)
        if time.monotonic() >= deadline:
            raise TimeoutError("Streaming completion deadline expired")
        if total > WIRE_LIMIT:
            raise ValueError("Streaming wire byte limit exceeded")
        if not data:
            raise _StreamEnded(bool(pending or frame_bytes))
        pending.extend(data)
        pos = 0
        while (end := pending.find(b"\n", pos)) != -1:
            line = bytes(pending[pos:end]).removesuffix(b"\r")
            frame_bytes += end - pos + 1
            pos = end + 1
            if frame_bytes > EVENT_LIMIT:
                raise ValueError("SSE event byte limit exceeded")
            if not line:
                if lines:
                    yield b"\n".join(lines)
                lines.clear()
                frame_bytes = 0
            elif line.startswith(b"data:"):
                lines.append(line[5:].removeprefix(b" "))
            elif not line.startswith(b":"):
                raise ValueError("Unexpected SSE field")
        del pending[:pos]
        if len(pending) + frame_bytes > EVENT_LIMIT:
            raise ValueError("SSE event byte limit exceeded")


def read_interrupted_reasoning(stream, byte_count):
    """Decode reasoning through the recorded trigger position, excluding read-ahead."""
    if type(byte_count) is not int or not 0 < byte_count <= MESSAGE_LIMIT:
        raise ValueError("Missing or invalid interruption byte position")
    reasoning = bytearray()
    for frame in _events(stream, None, math.inf):
        if frame == b"[DONE]":
            break
        chunk = json.loads(frame)
        choices = chunk.get("choices") if isinstance(chunk, dict) else None
        if (
            not isinstance(choices, list)
            or len(choices) != 1
            or not isinstance(choices[0], dict)
        ):
            break
        delta = choices[0].get("delta")
        if (
            not isinstance(delta, dict)
            or delta.get("content")
            or delta.get("tool_calls")
        ):
            break
        part = delta.get("reasoning_content")
        if part is None:
            continue
        if not isinstance(part, str):
            break
        reasoning.extend(part.encode("utf-8")[: byte_count - len(reasoning)])
        if len(reasoning) == byte_count:
            return reasoning.decode("utf-8")
    raise ValueError("Recorded stream does not contain reasoning through the trigger")


def read_deadline_reasoning(stream):
    """Read intact reasoning deltas without assembling a reply or final usage."""
    text = []
    size = frames = 0
    last_created = None
    incomplete_tail = False
    try:
        for frame in _events(stream, None, math.inf):
            if frame == b"[DONE]":
                break
            chunk = json.loads(
                frame.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite
            )
            choices = chunk.get("choices") if isinstance(chunk, dict) else None
            if not isinstance(choices, list) or len(choices) > 1 or "error" in chunk:
                raise ValueError("Expected a single-choice stream")
            if choices:
                choice = choices[0]
                if not isinstance(choice, dict) or (
                    type(choice.get("index", 0)) is not int or choice.get("index", 0) != 0
                ):
                    raise ValueError("Invalid archive choice")
                delta = choice.get("delta")
                if not isinstance(delta, dict):
                    raise ValueError("Invalid archive delta")
                part = delta.get("reasoning_content")
                if part is not None:
                    if not isinstance(part, str):
                        raise ValueError("Invalid archived reasoning text")
                    size += len(part.encode("utf-8"))
                    if size > MESSAGE_LIMIT:
                        raise ValueError("Decoded reasoning byte limit exceeded")
                    if part:
                        text.append(part)
            elif not isinstance(chunk.get("usage"), dict):
                raise ValueError("Expected usage for an empty choices list")
            frames += 1
            last_created = chunk.get("created")
            if last_created is not None and type(last_created) is not int:
                raise ValueError("Invalid backend frame timestamp")
    except _StreamEnded as end:
        incomplete_tail = end.incomplete_tail
    except RecursionError as error:
        raise ValueError("Excessively nested archive frame") from error
    return {
        "text": "".join(text),
        "frames": frames,
        "last_frame_created": last_created,
        "incomplete_tail": incomplete_tail,
    }


def _shutdown(sock):
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("Streaming completion deadline expired")
    return seconds


def stream_chat(
    origin,
    body,
    raw_path,
    *,
    deadline,
    detector,
    interrupt=True,
    on_dispatch=None,
    watch_socket=None,
    retain_interrupted_reasoning=False,
):
    """Return a complete reply or a detector-only cut. The caller owns the deadline.

    The raw file is created exclusively. It contains received entity bytes (HTTP
    framing removed), including any read-ahead in the triggering socket read.
    The optional callback marks the start of the HTTP send after connection and
    deadline checks. A failed send can still have reached the backend.
    Disconnect does not attest to the backend's eventual slot state.
    """
    started = time.monotonic()
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/?", origin)
    if not match or not 1 <= (port := int(match[1])) <= 65535:
        raise ValueError("Expected an explicit numeric HTTP loopback endpoint")
    if not math.isfinite(deadline) or deadline <= started:
        raise TimeoutError("No streaming completion time remaining")
    payload = json.loads(body)
    if (
        not isinstance(payload, dict)
        or payload.get("stream") is not True
        or not isinstance(payload.get("stream_options"), dict)
        or payload["stream_options"].get("include_usage") is not True
    ):
        raise ValueError("Expected an explicitly streamed, usage-reporting request")
    state = _Completion()
    with (
        raw_path.open("xb") as wire,
        closing(
            http.client.HTTPConnection("127.0.0.1", port, timeout=_remaining(deadline))
        ) as connection,
    ):
        connection.connect()
        # Socket timeouts alone restart on each successful underlying read. A
        # duplicate handle lets the absolute deadline interrupt a slow header,
        # chunk header, or continuously trickled body without changing SIGALRM.
        with (
            connection.sock.dup() as guard,
            watch_socket(guard) if watch_socket else nullcontext(),
        ):
            timer = threading.Timer(
                max(0, deadline - time.monotonic()), _shutdown, (guard,)
            )
            timer.daemon = True
            timer.start()
            try:
                _remaining(deadline)
                if on_dispatch is not None:
                    on_dispatch()
                connection.request(
                    "POST",
                    "/v1/chat/completions",
                    body,
                    {"Content-Type": "application/json", "Accept": "text/event-stream"},
                )
                with connection.getresponse() as response:
                    if response.status != 200:
                        wire.write(response.read(65536))
                        raise http.client.HTTPException(
                            f"Backend streaming HTTP {response.status}"
                        )
                    media = (
                        response.getheader("content-type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if media != "text/event-stream":
                        raise ValueError("Expected text/event-stream")
                    for event in _events(response, wire, deadline):
                        _remaining(deadline)
                        if event == b"[DONE]":
                            result = state.response()
                            _remaining(deadline)
                            return StreamResult(result, state.detection, False)
                        chunk = json.loads(
                            event.decode("utf-8"),
                            object_pairs_hook=_unique,
                            parse_constant=_nonfinite,
                        )
                        state.add(chunk, detector, started)
                        _remaining(deadline)
                        if (
                            interrupt
                            and state.detection is not None
                            and state.finish_reason is None
                        ):
                            _shutdown(guard)
                            return StreamResult(
                                None,
                                state.detection,
                                True,
                                "".join(state.reasoning)
                                if retain_interrupted_reasoning
                                else None,
                            )
            except (OSError, ValueError, http.client.HTTPException) as exc:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Streaming completion deadline expired") from exc
                raise
            finally:
                timer.cancel()
                timer.join()
