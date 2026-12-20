"""Characterize native read_file dispatch with an inert view of current context."""

import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.runtime.coding_agent import IsolatedEnvironment
from harness_lab.tools.read_file import range_key, reference, verify_receipt


class InertHistory:
    def __init__(self):
        self.visible = {}
        self.read_sources = {}

    def prior_file_read(self, metadata):
        return self.visible.get(range_key(metadata))


class ReadAdapterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.workspace = self.output / "0000"
        self.workspace.mkdir()
        self.text = "é" * 300 + "\n" + "second line\n"
        self.file = self.workspace / "data.txt"
        self.file.write_text(self.text)
        self.history = InertHistory()

    def first_read(self, **policy):
        self.env = IsolatedEnvironment(
            None,
            self.workspace,
            self.output,
            timeout=10,
            structured_finalization=True,
            read_file=True,
            **policy,
        )
        self.env.history = self.history
        first, decision = self.read(1)
        self.assertEqual(first["output"], self.text)
        self.assertTrue(first["file_read"]["contents_returned"])
        self.assertIsNone(decision["source_observation"])
        self.history.visible[range_key(first["file_read"])] = "o0007"
        self.history.read_sources["o0007"] = "tool-001"
        return first

    def read(self, number, path="data.txt", **options):
        action = dict(
            tool="read_file",
            arguments={"path": path, **options},
            tool_call_id=f"call-{number}",
            model_request=number + 5,
        )
        output = self.env.execute(action)
        prefix = self.output / f"tool-{number:03d}"
        self.assertEqual(action["read_receipt"], prefix.name)
        self.assertEqual(self.env.read_tools[number], "read_file")
        verify_receipt(prefix)
        request = json.loads(prefix.with_suffix(".request.json").read_text())
        result = json.loads(prefix.with_suffix(".result.json").read_text())
        self.assertEqual(request["workspace_generation"], "0000")
        self.assertEqual(request["tool_call_id"], action["tool_call_id"])
        self.assertEqual(request["model_request"], number + 5)
        self.assertEqual(
            request["arguments"],
            dict(path=path, start_line=1, max_lines=200, reread=False) | options,
        )
        self.assertEqual(result["visible"], output)
        self.assertIs(result["ok"], output["returncode"] == 0)
        self.usage = json.loads((self.output / "read-usage.json").read_text())
        self.assertEqual(self.usage["direct_reads"], number)
        return output, result["read_decision"]

    def test_visible_duplicate_by_default(self):
        first = self.first_read()
        duplicate, decision = self.read(2)
        self.assertEqual(duplicate, first)
        self.assertEqual(decision["source_observation"], "o0007")
        self.assertEqual(self.usage["eligible_repeats"], 1)
        self.assertEqual(self.usage["suppressions"], 0)
        self.assertEqual(self.usage["output_bytes_avoided"], 0)

    def test_suppression_then_explicit_reread(self):
        first = self.first_read(deduplicate_file_reads=True)
        duplicate, decision = self.read(2)
        self.assertEqual(duplicate["output"], reference("o0007"))
        self.assertEqual(
            duplicate["file_read"],
            {
                **first["file_read"],
                "contents_returned": False,
                "context_observation_id": "o0007",
            },
        )
        self.assertEqual(decision["source_tool"], "tool-001")
        self.assertEqual(decision["source_observation"], "o0007")
        reread, decision = self.read(3, reread=True)
        self.assertEqual(reread, first)
        self.assertFalse(decision["eligible"])
        self.assertEqual(self.usage["eligible_repeats"], 1)
        self.assertEqual(self.usage["suppressions"], 1)
        self.assertEqual(self.usage["explicit_rereads"], 1)
        avoided = len(self.text.encode()) - len(reference("o0007").encode())
        self.assertEqual(self.usage["output_bytes_avoided"], avoided)
        self.assertEqual(self.usage["repeats"][0]["next_read"]["tool"], "tool-003")

    def test_no_longer_visible(self):
        first = self.first_read(deduplicate_file_reads=True)
        self.history.visible.clear()
        output, decision = self.read(2)
        self.assertEqual(output, first)
        self.assertIsNone(decision["source_observation"])

    def test_changed_range_then_changed_file(self):
        self.first_read(deduplicate_file_reads=True)
        other, decision = self.read(2, start_line=2)
        self.assertEqual(other["output"], "second line\n")
        self.assertIsNone(decision["source_observation"])
        self.file.write_text("changed " + self.text)
        changed, decision = self.read(3)
        self.assertEqual(changed["output"], "changed " + self.text)
        self.assertIsNone(decision["source_observation"])
        self.assertEqual(self.usage["eligible_repeats"], 0)

    def test_missing_file_records_failure(self):
        self.first_read(deduplicate_file_reads=True)
        output, decision = self.read(2, path="missing.txt")
        self.assertEqual(output["returncode"], 1)
        self.assertNotIn("file_read", output)
        self.assertIn("/workspace/missing.txt", output["output"])
        self.assertIsNone(decision["source_observation"])
        self.assertEqual(self.usage["suppressions"], 0)
