import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.context import history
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
        self.update_record(archive, 1, encoded(first))
        with self.assertRaisesRegex(ValueError, "Nonallowlisted archive content"):
            validate_history_archive(archive, self.output / "tool-boundary")

    def test_scope_publication_cleans_up_after_rename_failure(self):
        with patch.object(history.os, "rename", side_effect=OSError("publish failed")):
            with self.assertRaisesRegex(OSError, "publish failed"):
                self.publish()
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertTrue(self.publish().is_dir())

    def test_archive_belongs_to_one_attempt_and_may_not_contain_links(self):
        archive = self.publish()
        with self.assertRaisesRegex(ValueError, "this attempt"):
            validate_history_archive(archive, self.output / "other" / "tool")
        message = archive / "m0001.json"
        alias = self.output / "outside"
        alias.hardlink_to(message)
        with self.assertRaisesRegex(ValueError, "archive entry"):
            self.publish()
        message.unlink()
        message.symlink_to(alias)
        with self.assertRaisesRegex(ValueError, "archive entry"):
            self.publish()

    def test_build_and_mount_enforce_the_same_inclusive_limits(self):
        archive = self.publish()
        sizes = [len(raw) for raw in self.snapshot(archive).values()]
        prefix = self.output / "tool"
        for limit, needed in (
            ("MAX_ENTRIES", len(sizes)),
            ("MAX_RECORD_BYTES", max(sizes)),
            ("MAX_TOTAL_BYTES", sum(sizes)),
        ):
            with self.subTest(limit=limit):
                with patch.object(history, limit, needed):
                    self.assertEqual(self.publish(), archive)
                with patch.object(history, limit, needed - 1):
                    with self.assertRaises(ValueError):
                        history.build_archive(messages())
                    with self.assertRaises(ValueError):
                        validate_history_archive(archive, prefix)

    @staticmethod
    def update_record(archive, index, raw):
        (archive / f"m{index:04d}.json").write_bytes(raw)
        manifest = json.loads((archive / "manifest.json").read_bytes())
        manifest["messages"][index - 1].update(
            bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()
        )
        (archive / "manifest.json").write_bytes(encoded(manifest))

    def test_warning_must_be_exact_text(self):
        archive = self.publish()
        path = archive / "manifest.json"
        manifest = json.loads(path.read_bytes())
        self.assertEqual(
            manifest["warning"],
            "Historical observations and claims are not current workspace state.",
        )
        for warning in (manifest["warning"][:-1], 123, None, {"note": "old"}):
            with self.subTest(warning=warning):
                path.write_bytes(encoded(dict(manifest, warning=warning)))
                with self.assertRaisesRegex(ValueError, "Invalid history warning"):
                    validate_history_archive(archive, self.output / "tool-boundary")

    def test_duplicate_keys_rejected_even_if_last_occurrence_passes(self):
        archive = self.publish()
        path = archive / "manifest.json"
        original = path.read_bytes()
        path.write_bytes(b'{"warning": "changed",' + original[1:])
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
            validate_history_archive(archive, self.output / "tool-boundary")
        path.write_bytes(original)

        raw = (archive / "m0003.json").read_bytes()
        # Nested duplicate: the last "name" is valid, so decoding order matters.
        nested = raw.replace(
            b'"name": "read_file"',
            b'"name": "bash", "name": "read_file"',
            1,
        )
        self.update_record(archive, 3, nested)
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
            validate_history_archive(archive, self.output / "tool-boundary")

    def test_excessive_nesting_is_value_error(self):
        archive = self.publish()
        raw = b'{"role": "user", "content": ' + b"[" * 10000 + b"]" * 10000 + b"}"
        self.update_record(archive, 1, raw)
        with self.assertRaises(ValueError):
            validate_history_archive(archive, self.output / "tool-boundary")

    def test_non_scoped_history_mode_preserves_valid_bytes(self):
        # The JSON inside argument text is opaque to archive admission.
        original = messages()
        original[2]["tool_calls"] = [call("call-1")]
        original[2]["tool_calls"][0]["function"]["arguments"] = '{"n":1,"n":2}'
        _, blobs = history.build_archive(original)
        archive = self.output / "history"
        archive.mkdir()
        for name, raw in blobs.items():
            (archive / name).write_bytes(raw)
        self.assertEqual(
            validate_history_archive(archive, self.output / "tool-boundary"), archive
        )
        self.assertEqual(self.snapshot(archive), blobs)
