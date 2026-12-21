"""CPU-only streaming protocol, deadline and disconnect controls."""

import http.client
import io
import json
import socket
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager, suppress
from pathlib import Path
from unittest.mock import patch

from harness_lab.inference import reasoning_stream as stream

BODY = b'{"stream":true,"stream_options":{"include_usage":true}}'
DEFAULT_HEADERS = (
    b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n"
)
META = {"id": "abc", "model": "local", "object": "chat.completion.chunk", "created": 1}
COUNTS = {
    "prompt_tokens": 5,
    "completion_tokens": 3,
    "total_tokens": 8,
    "prompt_tokens_details": {"cached_tokens": 4},
}
DONE = b"data: [DONE]\n\n"


def event(obj):
    return b"data: " + json.dumps(obj, ensure_ascii=False).encode() + b"\n\n"


def choice(delta, finish=None, *, index=0, **meta):
    return {
        **META,
        **meta,
        "choices": [{"index": index, "delta": delta, "finish_reason": finish}],
    }


def end(finish="stop"):
    return (
        event(choice({}, finish))
        + event({**META, "choices": [], "usage": COUNTS, "timings": {"cache_n": 4}})
        + DONE
    )


class Probe:
    def __init__(self, target=None):
        self.target = target
        self.seen = []

    def feed(self, text):
        self.seen.append(text)
        return {"position": 1} if text == self.target else None


@contextmanager
def backend(reply):
    # Exercise the real HTTP parser/connection with a private socket pair.
    client, server = socket.socketpair()
    server.settimeout(2)
    peer_closed = threading.Event()
    failures = []

    def serve():
        try:
            with server:
                with server.makefile("rb") as req:
                    assert req.readline().startswith(
                        b"POST /v1/chat/completions HTTP/1.1"
                    )
                    headers = http.client.parse_headers(req)
                    assert req.read(int(headers["Content-Length"])) == BODY
                reply(server)
                with suppress(OSError):
                    server.shutdown(socket.SHUT_WR)
                if not server.recv(1):
                    peer_closed.set()
        except (ConnectionResetError, BrokenPipeError):
            peer_closed.set()
        except BaseException as exc:
            failures.append(exc)

    def connect(conn):
        client.settimeout(conn.timeout)
        conn.sock = client

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        with patch.object(http.client.HTTPConnection, "connect", connect):
            yield peer_closed
    finally:
        client.close()
        thread.join(3)
        assert not thread.is_alive()
        if failures:
            raise failures[0]


class StreamParserTests(unittest.TestCase):
    def test_deadline_view_enforces_limits_and_excludes_malformed_intact_events(self):
        raw = event({"choices": [{"index": 0, "delta": {"reasoning_content": "🧪"}}]})
        for limit in ("WIRE_LIMIT", "EVENT_LIMIT", "MESSAGE_LIMIT"):
            with self.subTest(limit=limit), patch.object(stream, limit, 3):
                with self.assertRaises(ValueError):
                    stream.read_deadline_reasoning(io.BytesIO(raw))
        for invalid in (b"{", b'{"choices":[null]}', b'{"choices":[],"choices":[]}'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                stream.read_deadline_reasoning(io.BytesIO(raw + b"data: " + invalid + b"\n\n"))
        partial = stream.read_deadline_reasoning(io.BytesIO(raw + b"data: " + bytes([0xf0])))
        self.assertEqual(partial["text"], "🧪")
        self.assertTrue(partial["incomplete_tail"])

    def test_finished_reasoning_can_be_observed_without_cutting_final_usage(self):
        state = stream._Completion()
        probe = Probe("hit")
        state.add(
            choice({"reasoning_content": "hit"}, "length"), probe, time.monotonic()
        )
        state.add({**META, "choices": [], "usage": COUNTS}, probe, time.monotonic())
        self.assertEqual(state.detection["position"], 1)
        self.assertEqual(state.response()["usage"], COUNTS)

    def test_partial_json_and_raw_bytes_stay_bounded(self):
        wire = io.BytesIO()
        source = io.BytesIO(b"data: incomplete")
        with self.assertRaisesRegex(ValueError, r"before \[DONE\]"):
            list(stream._events(source, wire, time.monotonic() + 2))
        self.assertEqual(wire.getvalue(), b"data: incomplete")

    def test_multiline_json_is_one_event(self):
        source = io.BytesIO(b'data: {"a":\r\ndata: 1}\r\n\r\ndata: [DONE]\n\n')
        events = stream._events(source, io.BytesIO(), time.monotonic() + 2)
        self.assertEqual(json.loads(next(events)), {"a": 1})
        self.assertEqual(next(events), b"[DONE]")


class ReasoningStreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A few test environments forbid even writes on a private socketpair.
        left, right = socket.socketpair()
        with left, right:
            try:
                left.sendall(b"test")
            except PermissionError as error:
                raise unittest.SkipTest(
                    "Private socketpair writes are restricted"
                ) from error

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.raw = Path(directory.name) / "raw.sse"

    def call(self, probe=None, interrupt=True, timeout=2, retain=False):
        return stream.stream_chat(
            "http://127.0.0.1:5711",
            BODY,
            self.raw,
            deadline=time.monotonic() + timeout,
            detector=probe or Probe(),
            interrupt=interrupt,
            retain_interrupted_reasoning=retain,
        )

    def test_split_unicode_tools_count_cache_and_reasoning(self):
        def tool(index, **d):
            return {"index": index, **d}

        frames = [
            choice({"role": "assistant", "content": None}),
            choice({"reasoning_content": "ré"}),
            choice(
                {
                    "content": "✓",
                    "tool_calls": [
                        tool(
                            0,
                            id="first",
                            type="function",
                            function={"name": "foo", "arguments": "{"},
                        ),
                        tool(
                            1,
                            id="second",
                            type="function",
                            function={"name": "ba", "arguments": '{"b"'},
                        ),
                    ],
                }
            ),
            choice(
                {
                    "tool_calls": [
                        tool(1, function={"name": "r", "arguments": ":2}"}),
                        tool(0, function={"arguments": "}"}),
                    ]
                },
                created=2,
            ),
        ]
        wire = (
            b": keepalive\r\n\r\n"
            + b"".join(event(f) for f in frames)
            + end("tool_calls")
        )

        def reply(sock):
            sock.sendall(DEFAULT_HEADERS)
            for offset in range(0, len(wire), 13):
                sock.sendall(wire[offset : offset + 13])

        probe = Probe()
        with backend(reply) as closed:
            result = self.call(probe)
        self.assertTrue(closed.is_set())
        self.assertFalse(result.interrupted)
        self.assertEqual(self.raw.read_bytes(), wire)
        self.assertEqual(probe.seen, ["ré"])
        expected = {
            "role": "assistant",
            "content": "✓",
            "reasoning_content": "ré",
            "tool_calls": [
                {
                    "id": "first",
                    "type": "function",
                    "function": {"name": "foo", "arguments": "{}"},
                },
                {
                    "id": "second",
                    "type": "function",
                    "function": {"name": "bar", "arguments": '{"b":2}'},
                },
            ],
        }
        self.assertEqual(
            result.response["choices"],
            [{"index": 0, "finish_reason": "tool_calls", "message": expected}],
        )
        self.assertEqual(result.response["usage"], COUNTS)
        self.assertEqual(result.response["timings"], {"cache_n": 4})
        self.assertEqual(result.response["object"], "chat.completion")

    def test_direct_tool_calls_preserve_action_and_usage_without_visible_reasoning(self):
        for index, fields in enumerate(({}, {"reasoning_content": None}, {"reasoning_content": ""})):
            with self.subTest(fields=fields):
                self.raw = self.raw.with_name(f"no-reasoning-{index}.sse")
                action = {
                    "id": "call1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": '{"path":"README"}'},
                }
                frames = [
                    choice({"role": "assistant", **fields}),
                    choice({"tool_calls": [{"index": 0, **action}]}),
                ]
                wire = b"".join(event(frame) for frame in frames) + end("tool_calls")
                probe = Probe()
                with backend(lambda sock: sock.sendall(DEFAULT_HEADERS + wire)):
                    result = self.call(probe)
                self.assertFalse(result.interrupted)
                self.assertEqual(probe.seen, [])
                msg = result.response["choices"][0]["message"]
                self.assertFalse(msg.get("reasoning_content"))
                self.assertEqual(msg["tool_calls"], [action])
                self.assertEqual(result.response["usage"], COUNTS)
                self.assertEqual(self.raw.read_bytes(), wire)

    def test_literal_integer_runs_in_split_tool_arguments_are_not_reasoning(self):
        # Both a useful byte table and a long enumeration can cross SSE
        # boundaries mid-number. Reassemble the exact call without executing it.
        for size in (95, 3900):
            with self.subTest(size=size):
                self.raw = self.raw.with_name(f"table-{size}.sse")
                command = "values=(" + " ".join(map(str, range(size))) + ")"
                args = json.dumps({"command": command})
                tool = {"index": 0, "id": "call1", "type": "function",
                        "function": {"name": "bash", "arguments": ""}}
                wire = event(choice({"tool_calls": [tool]}))
                wire += b"".join(
                    event(choice({"tool_calls": [
                        {"index": 0, "function": {"arguments": args[i:i+37]}}
                    ]})) for i in range(0, len(args), 37)
                ) + end("tool_calls")
                probe = Probe()
                with backend(lambda sock: sock.sendall(DEFAULT_HEADERS + wire)):
                    result = self.call(probe)
                self.assertFalse(result.interrupted)
                self.assertEqual(probe.seen, [])
                call, = result.response["choices"][0]["message"]["tool_calls"]
                self.assertEqual(call["function"]["arguments"], args)
                self.assertEqual(self.raw.read_bytes(), wire)

    def test_detect_disconnects_before_next_event_and_has_no_usage_or_action(self):
        wire = event(choice({"reasoning_content": "repeat"}))

        def reply(sock):
            sock.sendall(DEFAULT_HEADERS + wire)
            self.assertEqual(sock.recv(1), b"")

        with backend(reply) as closed:
            r = self.call(Probe("repeat"))
        self.assertTrue(closed.is_set())
        self.assertTrue(r.interrupted)
        self.assertIsNone(r.response)
        self.assertGreaterEqual(r.detection["elapsed_seconds"], 0)
        self.assertEqual(self.raw.read_bytes(), wire)
        self.assertIsNone(r.interrupted_reasoning)

    def test_opt_in_retains_only_received_reasoning_until_hit(self):
        wire = event(choice({"reasoning_content": "café "})) + event(
            choice({"reasoning_content": "repeat"})
        )

        def reply(sock):
            sock.sendall(DEFAULT_HEADERS + wire + event(choice({"content": "outward"})))
            self.assertEqual(sock.recv(1), b"")

        with backend(reply):
            result = self.call(Probe("repeat"), retain=True)
        self.assertIsNone(result.response)
        self.assertEqual(result.interrupted_reasoning, "café repeat")

    def test_visible_or_action_suppresses_detection_including_same_chunk(self):
        for i, delta in enumerate(
            [
                {"content": " "},
                {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "tc",
                            "type": "function",
                            "function": {"name": "foo", "arguments": "{}"},
                        }
                    ]
                },
            ]
        ):
            with self.subTest(delta=delta):
                self.raw = self.raw.with_name(str(i))
                probe = Probe("repeat")
                wire = (
                    event(choice({**delta, "reasoning_content": "repeat"}))
                    + event(choice({"reasoning_content": "repeat"}))
                    + end("tool_calls" if "tool_calls" in delta else "stop")
                )
                with backend(lambda sock: sock.sendall(DEFAULT_HEADERS + wire)):
                    r = self.call(probe)
                self.assertFalse(r.interrupted)
                self.assertEqual(probe.seen, [])
                self.assertIsNone(r.detection)

    def test_observe_only_and_terminal_length_preserve_model_response(self):
        wire = (
            event(choice({"reasoning_content": "repeat"}))
            + event(
                choice(
                    {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "a",
                                "type": "function",
                                "function": {
                                    "name": "unfinished",
                                    "arguments": '{"a":',
                                },
                            }
                        ]
                    }
                )
            )
            + end("length")
        )
        with backend(lambda s: s.sendall(DEFAULT_HEADERS + wire)):
            r = self.call(Probe("repeat"), interrupt=False)
        self.assertFalse(r.interrupted)
        self.assertEqual(r.detection["position"], 1)
        self.assertEqual(r.response["choices"][0]["finish_reason"], "length")
        self.assertEqual(
            r.response["choices"][0]["message"]["tool_calls"][0]["function"][
                "arguments"
            ],
            '{"a":',
        )
        self.assertEqual(r.response["usage"], COUNTS)

    def test_incomplete_or_malformed_sequences_never_return_a_message(self):
        first = event(
            choice(
                {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "a",
                            "type": "function",
                            "function": {"name": "abc", "arguments": "{"},
                        }
                    ]
                }
            )
        )
        invalid = [
            b"event: unexpected\n\n",
            b"data: \xff\n\n",
            b"data: {\n\n",
            b'data: {"choices":[],"choices":[]}\n\n',
            b'data: {"error":{}}\n\n',
            b'data: {"choices":NaN}\n\n',
            DONE,
            event(choice({"role": "user"})),
            first + b"data: {",
            first + event(choice({}, "length")) + DONE,
            first + event(choice({"tool_calls": [{"index": 0, "id": "other"}]})),
            first + event(choice({"reasoning_content": 42})),
            first + event(choice({}, index=True)),
            first + event(choice({}, model="different")),
            first + event(choice({}, index=1)),
            event(choice({}, "stop")) + event(choice({"content": "late"})),
            event({**META, "choices": [], "usage": COUNTS}) + DONE,
            event(choice({}, "stop"))
            + event(
                {**META, "choices": [], "usage": {**COUNTS, "completion_tokens": True}}
            )
            + DONE,
            event(choice({}, "stop"))
            + event({**META, "choices": [], "usage": COUNTS})
            + event({**META, "choices": [], "usage": COUNTS})
            + DONE,
            event(
                choice({"tool_calls": [{"index": 2, "function": {"arguments": "{}"}}]})
            )
            + end("tool_calls"),
        ]
        for i, wire in enumerate(invalid):
            with self.subTest(i=i):
                self.raw = self.raw.with_name(str(i))
                with backend(lambda s: s.sendall(DEFAULT_HEADERS + wire)):
                    with self.assertRaises(ValueError):
                        self.call()
                self.assertEqual(self.raw.read_bytes(), wire)

    def test_declared_bounds_and_http_errors(self):
        with backend(
            lambda s: s.sendall(b"HTTP/1.1 503 Busy\r\nContent-Length: 4\r\n\r\nbusy")
        ):
            with self.assertRaisesRegex(http.client.HTTPException, "503"):
                self.call()
        self.assertEqual(self.raw.read_bytes(), b"busy")
        self.raw = self.raw.with_name("oversize")
        with (
            patch.object(stream, "WIRE_LIMIT", 16),
            backend(lambda s: s.sendall(DEFAULT_HEADERS + b"data: " + b"a" * 64)),
        ):
            with self.assertRaisesRegex(ValueError, "wire byte"):
                self.call()
        self.assertEqual(self.raw.stat().st_size, 16)
        self.raw = self.raw.with_name("event")
        with (
            patch.object(stream, "EVENT_LIMIT", 16),
            backend(lambda s: s.sendall(DEFAULT_HEADERS + b"data: " + b"a" * 64)),
        ):
            with self.assertRaisesRegex(ValueError, "event byte"):
                self.call()
        self.raw = self.raw.with_name("message")
        with (
            patch.object(stream, "MESSAGE_LIMIT", 1),
            backend(
                lambda s: s.sendall(DEFAULT_HEADERS + event(choice({"content": "ab"})))
            ),
        ):
            with self.assertRaisesRegex(ValueError, "response byte"):
                self.call()
        self.raw = self.raw.with_name("wrong-media")
        with backend(
            lambda s: s.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}"
            )
        ):
            with self.assertRaisesRegex(ValueError, "text/event-stream"):
                self.call()

    def test_deadline_interrupts_dribbling_headers_and_saves_incomplete_body(self):
        for i, head in enumerate(
            [b"HTTP/1.1 200 OK\r\nX: ", DEFAULT_HEADERS + b"data: {"]
        ):
            with self.subTest(i=i):
                self.raw = self.raw.with_name(str(i))

                def reply(sock):
                    sock.sendall(head)
                    while True:
                        time.sleep(0.015)
                        sock.sendall(b"a")

                start = time.monotonic()
                with backend(reply), self.assertRaises(TimeoutError):
                    self.call(timeout=0.15)
                self.assertLess(time.monotonic() - start, 1.5)
                if i:
                    self.assertTrue(self.raw.read_bytes().startswith(b"data: {"))

    def test_no_redirect_and_explicit_request_policy(self):
        for origin in [
            "https://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:80/else",
        ]:
            with self.assertRaises(ValueError):
                stream.stream_chat(
                    origin,
                    BODY,
                    self.raw,
                    deadline=time.monotonic() + 2,
                    detector=Probe(),
                )
        with self.assertRaisesRegex(ValueError, "usage-reporting"):
            stream.stream_chat(
                "http://127.0.0.1:81",
                b"{}",
                self.raw,
                deadline=time.monotonic() + 2,
                detector=Probe(),
            )
        with self.assertRaises(TimeoutError):
            stream.stream_chat(
                "http://127.0.0.1:81",
                BODY,
                self.raw,
                deadline=time.monotonic() - 1,
                detector=Probe(),
            )
        with backend(
            lambda s: s.sendall(
                b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:1/else\r\nContent-Length: 0\r\n\r\n"
            )
        ):
            with self.assertRaisesRegex(http.client.HTTPException, "302"):
                self.call()
