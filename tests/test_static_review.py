"""Exercise the real mini-SWE-agent adapter with inert tools and no model server."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness_lab.runtime.coding_agent import IsolatedEnvironment, LocalModel
from harness_lab.runtime.mini_bootstrap import FormatError
from harness_lab.tools import static_review
from harness_lab.tools.finish_attempt import actions

FIELDS = {"finding": {"enum": ["unknown", "supported"]}}
ANSWER = {"path": "review.json", "content": '{"finding":"unknown"}'}


def parse(*calls):
    batch = [
        {
            "type": "function",
            "id": str(i),
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }
        for i, (name, arguments) in enumerate(calls)
    ]
    return actions(
        {"tool_calls": batch},
        {},
        None,
        finish_reason="tool_calls",
        edit_file_enabled=True,
        run_checks_enabled=True,
        read_file_enabled=True,
        write_file_enabled=True,
        review_fields=FIELDS,
        extra_actions={"probe": Mock(side_effect=AssertionError)},
    )


class StaticReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = IsolatedEnvironment(
            None,
            self.root,
            self.root,
            5,
            read_file=True,
            whole_file_write=True,
            structured_finalization=True,
            review_fields=FIELDS,
        )

    def test_wire_and_normal_batch(self):
        limits = dict(
            protocol="delegated-v1",
            read_file=True,
            whole_file_write=True,
            structured_finalization=True,
            max_completion_tokens_per_request=512,
        )
        static_review.restrict(limits, FIELDS)
        model = LocalModel("http://127.0.0.1:9001", "mock", {}, limits, self.root)
        self.env.extra_tools = [{"type": "function", "function": {"name": "probe"}}]
        model.tool_environment = self.env
        payload, _ = model.request_payload([], 512)
        self.assertEqual(
            [t["function"]["name"] for t in payload["tools"]],
            ["finish_attempt", "read_file", "write_file"],
        )
        self.assertNotIn("bash", json.dumps(payload).lower())
        for field in ("tools", "tool_choice", "chat_template_kwargs"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                model.sampling = {field: None}
                model.request_payload([], 512)
        (self.root / "data.py").write_text("raise AssertionError")
        read, write = parse(("read_file", {"path": "data.py"}), ("write_file", ANSWER))
        self.assertIn("raise AssertionError", self.env.execute(read)["output"])
        with patch(
            "harness_lab.runtime.coding_agent.perform_tool",
            return_value=({"returncode": 0}, self.root),
        ) as tool:
            self.assertIn("structure only", self.env.execute(write)["output"])
            self.assertEqual(tool.call_args.args[2:4], ("write_file", ANSWER))

    def test_reject_batch_before_any_action_and_deny_direct_dispatch(self):
        with patch("harness_lab.runtime.coding_agent.perform_tool") as tool:
            for tag in (
                "bash",
                "execute",
                "edit_file",
                "run_checks",
                "probe",
                "return_scope",
                "checkpoint_context",
                "starter_bash",
                "starter_job",
            ):
                with self.subTest(tag=tag), self.assertRaises(FormatError):
                    parse(("write_file", ANSWER), (tag, {"command": "true"}))
                with self.assertRaises(ValueError):
                    self.env.execute({"tool": tag, "command": "true"})
            with self.assertRaises(ValueError):
                self.env.execute({"command": "true"})
            with self.assertRaises(ValueError):
                self.env.workspace_tool("execute", {"command": "true"}, self.root)
            for change in (
                {"path": "data.py"},
                {"path": "dir/../review.json"},
                {"content": "{}"},
                {"content": '{"finding":"guess"}'},
            ):
                invalid = ANSWER | change
                with self.assertRaises(FormatError):
                    parse(("read_file", {"path": "data.py"}), ("write_file", invalid))
                with self.assertRaises(ValueError):
                    self.env.workspace_tool("write_file", invalid, self.root)
            tool.assert_not_called()
