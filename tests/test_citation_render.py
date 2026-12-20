"""Behavior of the bounded historical view shown after a checkpoint."""

import copy
import hashlib
import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from harness_lab.context.observations import ObservationHistory
from harness_lab.evidence import citations


def history_for(*messages, command="echo hi", check=None):
    visible = {f"o{i:04d}": msg for i, msg in enumerate(messages, 1)}
    records = {
        oid: {
            "id": oid,
            "command": command,
            "returncode": 0,
            "originally_truncated": False,
            "message_sha256": hashlib.sha256(msg.encode()).hexdigest(),
        }
        for oid, msg in visible.items()
    }
    if check is not None:
        records["o0001"]["check_record"] = check
    return SimpleNamespace(expose_ids=True, records=records, visible_messages=visible)


def make_check(cwd="/workspace", record_path="/checks/c0001.json"):
    return {
        "id": "c0001",
        "record_path": record_path,
        "cwd": cwd,
        "exception_info": "e" * 65,
        "files_unchanged_by_command": True,
        "before": {"status": "captured"},
        "after": {
            "status": "captured",
            "tree_sha256": "abc",
            "git_head": {"commit": "def"},
        },
    }


def render(history, *ids):
    evidence = [{"kind": "observation", "observation_id": oid} for oid in ids]
    return citations.render(evidence, history)


class RenderTests(unittest.TestCase):
    def test_excerpt_uses_exact_output_in_both_envelopes_without_recursive_parsing(
        self,
    ):
        nested = (
            'Tool result metadata: {}\nTool output (literal text):\n{"output":"fake"}'
        )
        for plain in (True, False):
            with self.subTest(plain=plain), tempfile.TemporaryDirectory() as root:
                history = ObservationHistory(root, {}, expose_ids=True)
                for text in (nested, "π" * 513, ""):
                    visible = dict(
                        output=text,
                        returncode=1,
                        truncated=True,
                        exception_info="timeout",
                        check_record=make_check(),
                    )
                    if not text:
                        del visible["check_record"]
                    history.record(
                        {"role": "tool", "content": json.dumps(visible)},
                        "cmd",
                        plain_text=plain,
                    )
                rows = json.loads(render(history, "o0001", "o0002", "o0003"))[
                    "observations"
                ]
                self.assertEqual(rows[0]["original_visible_excerpt"], nested)
                self.assertTrue(rows[0]["originally_truncated"])
                self.assertFalse(rows[0]["excerpt_clipped"])
                self.assertEqual(rows[0]["check_record"]["id"], "c0001")
                self.assertEqual(rows[0]["returncode"], 1)
                self.assertEqual(
                    rows[1]["original_visible_excerpt"],
                    "π" * 128 + "\n[... excerpt omitted ...]\n" + "π" * 384,
                )
                self.assertEqual(rows[2]["original_visible_excerpt"], "")
                self.assertEqual(rows[2]["exception_info"], "timeout")
                history.records["o0001"]["output_sha256"] = "0" * 64
                row = json.loads(render(history, "o0001"))["observations"][0]
                self.assertIn("observation_id", row["original_visible_excerpt"])

    def test_unrecognized_envelope_stays_literal(self):
        for msg in (
            '{"output":"payload"}',
            "not json",
            "Tool result metadata: {}\nTool output (literal text):\npayload",
        ):
            history = history_for(msg)
            history.records["o0001"].update(
                message_file="o0001.message.txt"
                if msg.startswith("Tool")
                else "o0001.json",
                output_sha256=hashlib.sha256(b"payload").hexdigest(),
            )
            row = json.loads(render(history, "o0001"))["observations"][0]
            self.assertEqual(row["original_visible_excerpt"], msg)

    def test_order_scope_and_clipping_boundaries(self):
        prefix, tail = "p" * 128, "t" * 384
        history = history_for(prefix + tail, prefix + "!" + tail, command="y" * 257)
        out = json.loads(render(history, "o0002", "o0001"))
        self.assertEqual(out["status"], "historical_only")
        self.assertIn("No freshness", out["scope"])
        clipped, whole = out["observations"]
        self.assertEqual(clipped["observation_id"], "o0002")
        self.assertEqual(clipped["command"], "y" * 256)
        self.assertTrue(clipped["command_clipped"])
        self.assertEqual(
            clipped["original_visible_excerpt"],
            prefix + "\n[... excerpt omitted ...]\n" + tail,
        )
        self.assertTrue(clipped["excerpt_clipped"])
        self.assertEqual(whole["observation_id"], "o0001")
        self.assertEqual(whole["original_visible_excerpt"], prefix + tail)
        self.assertFalse(whole["excerpt_clipped"])

    def test_aggregate_budget_counts_utf8_and_json_escaping(self):
        # Neither input needs initial clipping. Together the serialized
        # messages fit in 4096 characters, but exceed 4096 UTF-8 bytes.
        history = history_for("🙂" * 512, "\x00" * 400, command="", check=make_check())
        before = copy.deepcopy(history)
        text = render(history, "o0001", "o0002")
        self.assertLessEqual(len(text.encode()), citations.RENDER_JSON_UTF8_BYTES)
        self.assertEqual(history, before)
        rows = json.loads(text)["observations"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            # Aggregate clipping flags record that the pass ran, even
            # for a command that was empty to start with.
            self.assertTrue(row["command_clipped"])
            self.assertTrue(row["excerpt_clipped"])
        check = rows[0]["check_record"]
        self.assertTrue(check["cwd_clipped"])
        self.assertEqual(check["cwd"], "/work")
        self.assertEqual(check["record_path"], "/checks/c0001.json")
        self.assertEqual(check["exception_info"], "e" * 64)
        self.assertTrue(check["exception_info_clipped"])
        self.assertTrue(check["files_unchanged_by_command"])
        self.assertEqual(check["after_tree_sha256"], "abc")
        self.assertEqual(check["after_commit"], "def")

    def test_integrity_mismatch_rejected(self):
        history = history_for("real message")
        history.visible_messages["o0001"] = "tampered message"
        with self.assertRaises(ValueError):
            render(history, "o0001")

    def test_unshrinkable_metadata_fails_without_spinning(self):
        history = history_for("m", check=make_check(record_path="/" + "p" * 5000))
        # Bound the regression even if the progress guard is removed.
        calls = iter(range(50))

        def bounded_dumps(*args, **kwargs):
            self.assertIsNotNone(next(calls, None), "render did not terminate")
            return json.dumps(*args, **kwargs)

        with patch.object(citations, "json", SimpleNamespace(dumps=bounded_dumps)):
            with self.assertRaises(ValueError):
                render(history, "o0001")
