import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.context.history import (
    encoded,
    publish_scope_history,
    validate_history_archive,
)

ARGS = '{"path": "café-🌍.txt"}'
CALL = {
    "id": "call-1",
    "type": "function",
    "function": {
        "name": "read_file",
        "arguments": ARGS,
        "diagnostics": {"nested": "DIAG-SECRET"},
    },
    "extra": "DIAG-SECRET",
}


def messages():
    return [
        {"role": "system", "content": "héllo 🌍 — system"},
        {
            "role": "user",
            "content": "héllo 🌍 — exact",
            "response": {"raw": "DIAG-SECRET"},
            "extra": {"nested": ["DIAG-SECRET"]},
        },
        {
            "role": "assistant",
            "content": None,
            "reasoning_content": "café 🌍 reasoning",
            "tool_calls": [CALL],
            "raw": "DIAG-SECRET",
        },
        {
            "role": "tool",
            "tool_call_id": "call-1",
            "content": "café 🌍 result",
            "diagnostics": "DIAG-SECRET",
        },
        {"role": "assistant", "content": "héllo 🌍 — done"},
    ]


def call(cid):
    return {
        "id": cid,
        "type": "function",
        "function": {"name": "bash", "arguments": "{}"},
    }


class ScopeHistoryTests(unittest.TestCase):
    def setUp(self):
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def publish(self, msgs=None, scope_id="s0001"):
        return publish_scope_history(
            self.output, scope_id, messages() if msgs is None else msgs
        )

    @staticmethod
    def snapshot(archive):
        return {p.name: p.read_bytes() for p in sorted(archive.iterdir())}

    def test_round_trip_withholds_diagnostics_preserves_visible(self):
        archive = self.publish()
        self.assertEqual(
            validate_history_archive(archive, self.output / "tool-boundary"), archive
        )
        manifest = json.loads((archive / "manifest.json").read_bytes())
        visible = [
            json.loads((archive / r["file"]).read_bytes()) for r in manifest["messages"]
        ]
        self.assertEqual(visible[1], {"role": "user", "content": "héllo 🌍 — exact"})
        self.assertEqual(
            visible[2]["tool_calls"][0]["function"],
            {"name": "read_file", "arguments": ARGS},
        )
        self.assertEqual(visible[2]["reasoning_content"], "café 🌍 reasoning")
        for raw in self.snapshot(archive).values():
            self.assertNotIn(b"DIAG-SECRET", raw)

    def test_identical_reuse_and_different_content_refusal(self):
        archive = self.publish()
        before = self.snapshot(archive)
        self.assertEqual(self.publish(), archive)
        self.assertEqual(self.snapshot(archive), before)
        changed = messages()
        changed[1] = {"role": "user", "content": "different"}
        with self.assertRaisesRegex(ValueError, "Existing scope archive differs"):
            self.publish(changed)
        self.assertEqual(self.snapshot(archive), before)

    def test_incomplete_tool_cycle_rejected(self):
        with self.assertRaises(ValueError):
            self.publish(messages()[:3])  # call with no tool result
        self.assertFalse((self.output / "scope-history-0001").exists())
        multi = [
            {"role": "user", "content": "go"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [call("a"), call("b")],
            },
            {"role": "tool", "tool_call_id": "a", "content": "only one"},
        ]
        with self.assertRaises(ValueError):
            self.publish(multi, scope_id="s0002")

    def test_tampered_archive_rejected_despite_updated_manifest(self):
        archive = self.publish()
        first = json.loads((archive / "m0001.json").read_bytes())
        first["raw"] = {"nested": "DIAG-SECRET"}  # nonallowlisted field
        raw = encoded(first)
        (archive / "m0001.json").write_bytes(raw)
        manifest = json.loads((archive / "manifest.json").read_bytes())
        manifest["messages"][0].update(
            bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()
        )
        (archive / "manifest.json").write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, "Nonallowlisted archive content"):
            validate_history_archive(archive, self.output / "tool-boundary")
