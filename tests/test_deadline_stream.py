"""Reasoning evidence from complete frames of an interrupted SSE stream."""

import io
import json
import unittest

from harness_lab.inference.reasoning_stream import read_deadline_reasoning


def _sse(events):
    """Build an SSE byte stream from a list of event dicts."""
    payload = b""
    for event in events:
        payload += (
            b"data: " + json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n\n"
        )
    return payload


class ReadDeadlineReasoningTests(unittest.TestCase):
    def test_intact_reasoning_content_with_unicode_and_excluded_fields(self):
        events = [
            {
                "created": 1700000000,
                "choices": [{"index": 0, "delta": {"reasoning_content": "héllo "}}],
            },
            {
                "created": 1700000001,
                "choices": [{"index": 0, "delta": {"reasoning_content": "wörld ✓"}}],
            },
            {
                "created": 1700000002,
                "choices": [
                    {
                        "index": 0,
                        "delta": {
                            "content": "visible reply",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "bash", "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ],
            },
        ]
        result = read_deadline_reasoning(io.BytesIO(_sse(events)))
        self.assertEqual(result["text"], "héllo wörld ✓")
        self.assertEqual(result["frames"], len(events))
        self.assertIs(result["incomplete_tail"], False)
        self.assertEqual(result["last_frame_created"], 1700000002)

    def test_mid_frame_tail_omitted(self):
        valid_event = {
            "created": 1700000000,
            "choices": [{"index": 0, "delta": {"reasoning_content": "valid"}}],
        }
        partial = (
            'data: {"created": 1700000001, "choices":[{"index":0,'
            '"delta":{"reasoning_content":"cut off'
        )
        payload = _sse([valid_event]) + partial.encode("utf-8")
        result = read_deadline_reasoning(io.BytesIO(payload))
        self.assertEqual(result["text"], "valid")
        self.assertEqual(result["frames"], 1)
        self.assertIs(result["incomplete_tail"], True)
        self.assertEqual(result["last_frame_created"], 1700000000)

    def test_eof_exactly_at_frame_boundary(self):
        events = [
            {
                "created": 1700000000,
                "choices": [{"index": 0, "delta": {"reasoning_content": "one"}}],
            },
            {
                "created": 1700000001,
                "choices": [{"index": 0, "delta": {"reasoning_content": "two"}}],
            },
        ]
        result = read_deadline_reasoning(io.BytesIO(_sse(events)))
        self.assertEqual(result["text"], "onetwo")
        self.assertEqual(result["frames"], len(events))
        self.assertIs(result["incomplete_tail"], False)
        self.assertEqual(result["last_frame_created"], 1700000001)

    def test_missing_created_yields_none_last_frame_created(self):
        events = [
            {
                "created": 1700000000,
                "choices": [{"index": 0, "delta": {"reasoning_content": "a"}}],
            },
            {
                "choices": [{"index": 0, "delta": {"reasoning_content": "b"}}],
            },
        ]
        result = read_deadline_reasoning(io.BytesIO(_sse(events)))
        self.assertEqual(result["text"], "ab")
        self.assertEqual(result["frames"], len(events))
        self.assertIs(result["incomplete_tail"], False)
        self.assertIsNone(result["last_frame_created"])


if __name__ == "__main__":
    unittest.main()
