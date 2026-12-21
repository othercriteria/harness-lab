"""The diagnostic reads trusted trace files and emits counts, never commands."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

analysis = import_module("examples.harbor-terminus.replay_checkpoints")


class CheckpointReplay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.worker = Path(temp.name)
        self.tool = {"role": "tool", "tool_call_id": "call", "content": "é"}
        self.event = {
            "status": "applied",
            "model_calls": 3,
            "tool_calls": 2,
            "context_pressure": {
                "model_calls": 1,
                "threshold_tokens": 8192,
                "available_completion_tokens": 3150,
            },
            "notice": {"content": "memo\nHistorical evidence:\n{}"},
        }

    def save(self, name, data):
        (self.worker / name).write_text(json.dumps(data))

    def row(self):
        self.save("fresh-context-reset-001.json", self.event)
        (row,) = analysis.replay(self.worker)
        return row

    def test_repair_and_matching_content_for_parallel_calls(self):
        other = dict(self.tool, tool_call_id="other")
        self.save("context-002.pressure.request.json", {"messages": [self.tool, other]})
        self.save("request-002.request.json", {"messages": [self.tool, other]})
        self.save("request-003.request.json", {"messages": [self.tool]})
        self.save("request-003.response.bin", {"usage": {"completion_tokens": 58}})
        self.save(
            "request-004.request.json",
            {"messages": [dict(self.tool, content="changed"), other]},
        )
        self.save("context-004.usage.json", {"observed_prompt_tokens": 1234})
        self.save("context-checkpoint-001.json", {"summary": "é"})
        row = self.row()
        self.assertEqual(row["checkpoint_generated"], [None, 58])
        self.assertEqual(row["first_prompt_tokens"], 1234)
        self.assertEqual(
            row["last_results"],
            [
                {"delivery": "checkpoint_only", "message_bytes": 2},
                {"delivery": "ordinary", "message_bytes": 2},
            ],
        )
        self.assertEqual(row["summary_bytes"], 2)
        self.assertEqual(
            row["excerpt_section_bytes"], len("\nHistorical evidence:\n{}")
        )

    def test_pressure_only_and_unmeasured_are_distinct(self):
        self.event.update(model_calls=1, summary_skipped_insufficient_headroom=True)
        self.assertIsNone(self.row()["last_results"])
        self.save(
            "context-002.pressure.request.json",
            {"messages": [self.tool, dict(self.tool, content=[])]},
        )
        row = self.row()
        self.assertEqual(row["checkpoint_generated"], [])
        self.assertEqual(row["last_results"][0]["delivery"], "absent")
        self.assertEqual(row["last_results"][1]["delivery"], "nontext")
        self.assertIsNone(row["summary_bytes"])
        self.assertIsNone(row["first_prompt_tokens"])

    def test_history_mentions_are_not_attributed_bytes(self):
        commands = [
            "ls",
            "a",
            "ls",
            "cat /history/manifest.json",
            "checkpoint_context (saved)",
            "b",
        ]
        self.save(
            "observations-006.manifest.json",
            {
                "observations": [
                    {"id": str(i), "command": command, "output_bytes": 42}
                    for i, command in enumerate(commands)
                ]
            },
        )
        first, second = self.row()["first_actions"]
        self.assertTrue(first["repeat_display"])
        self.assertTrue(second["manifest_mentioned"])
        self.assertNotIn("cat", json.dumps(second))

    def test_checkpoint_finish_is_an_offer_without_a_reset(self):
        self.save("context-checkpoint-request-001.json", self.event)
        self.save("context-checkpoint-repair-request-001.json", {})
        self.save(
            "context-checkpoint-response-001.json", {"status": "rejected_response"}
        )
        self.save(
            "context-checkpoint-repair-response-001.json",
            {"status": "valid_response", "accepted_tool": "finish_attempt"},
        )
        self.save("request-003.response.bin", {"usage": {"completion_tokens": 223}})
        self.assertEqual(list(analysis.replay(self.worker)), [])
        (offer,) = analysis.offers(self.worker)
        self.assertEqual(offer["accepted_tool"], "finish_attempt")
        self.assertEqual(offer["generated"], [None, 223])

    def test_inconsistent_attempt_count(self):
        self.event["model_calls"] += 1
        with self.assertRaisesRegex(ValueError, "checkpoint range"):
            self.row()
