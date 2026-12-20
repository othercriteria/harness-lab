"""Real Worker request schemas, without a model server or dispatch."""

import json
import unittest
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from harness_lab.context.checkpoint import REPLY_TOKENS, THINK_TOKENS
from harness_lab.runtime.coding_agent import LocalModel
from harness_lab.runtime.mini_bootstrap import BASH_TOOL
from harness_lab.tools.menu import build_tools


class WorkerMenuTests(unittest.TestCase):
    def test_ordinary_and_checkpoint_turns_share_the_ordered_tool_prefix(self):
        limits = dict(
            structured_finalization=True,
            max_completion_tokens_per_request=8192,
            reasoning_budget_tokens=1024,
            shared_evidence=True,
            checkpoint_progress=True,
            view_image=True,
            read_file=True,
            exact_text_edit=True,
            whole_file_write=True,
            run_checks=True,
        )
        model = LocalModel("http://127.0.0.1:1", "test", {}, limits, Path.cwd())
        starter = import_module("examples.harbor-terminus.starter_bash")
        model.tool_environment = SimpleNamespace(extra_tools=starter.tools("async"))
        model.fresh_context = SimpleNamespace(summary_enabled=True, project=lambda x: x)
        model.scope_runtime = SimpleNamespace(project=lambda messages, base: base)
        ordinary, _ = model.request_payload([], 6000)
        checkpoint, _ = model.request_payload([], 6000, checkpoint_request=True)
        self.assertEqual(
            [t["function"]["name"] for t in ordinary["tools"]],
            [
                "bash",
                "finish_attempt",
                "starter_bash",
                "starter_job",
                "view_image",
                "read_file",
                "edit_file",
                "write_file",
                "run_checks",
                "checkpoint_context",
                "return_scope",
            ],
        )
        self.assertEqual(json.dumps(ordinary["tools"]), json.dumps(checkpoint["tools"]))
        self.assertEqual(ordinary["max_tokens"], 6000)
        self.assertEqual(ordinary["reasoning_budget_tokens"], 1024)
        self.assertEqual(checkpoint["max_tokens"], REPLY_TOKENS)
        self.assertEqual(checkpoint["reasoning_budget_tokens"], THINK_TOKENS)

    def test_timeout_options_do_not_leak_to_another_request(self):
        before = json.dumps(BASH_TOOL)
        limits = dict(structured_finalization=True, run_checks=True)
        for maximum in (None, 60, None):
            tools = build_tools(dict(limits, max_command_timeout_seconds=maximum))
            for t in tools:
                fn = t["function"]
                fields = fn["parameters"]["properties"]
                if maximum and fn["name"] in ("bash", "run_checks"):
                    self.assertEqual(fields["timeout_seconds"]["maximum"], maximum)
                else:
                    self.assertNotIn("timeout_seconds", fields)
        self.assertEqual(json.dumps(BASH_TOOL), before)

    def test_sampler_extensions_cannot_replace_any_emitted_control(self):
        limits = dict(
            max_completion_tokens_per_request=64,
            seed=73,
            require_tool_call=True,
            interrupt_repeated_reasoning=True,
            reasoning_budget_tokens=16,
        )
        model = LocalModel("http://127.0.0.1:1", "test", {}, limits, Path.cwd())
        messages = [{"role": "user", "content": "hello"}]
        base, _ = model.request_payload(messages, 32)
        self.assertEqual(base["max_tokens"], 32)
        sampler = {"temperature": 0.2, "dry_multiplier": 0.5}
        model.sampling = sampler
        payload, _ = model.request_payload(messages, 32)
        self.assertEqual(payload, base | sampler)
        self.assertEqual([k for k in payload if k in sampler], list(sampler))
        for key in base:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                model.sampling = sampler | {key: None}
                model.request_payload(messages, 32)

    def test_conflict_fails_before_transport(self):
        limits = dict(max_completion_tokens_per_request=64, total_completion_token_limit=32)
        sampler = dict(max_tokens=500, model="wrong", messages=[])
        model = LocalModel("http://127.0.0.1:1", "test", sampler, limits, Path.cwd())
        model.opener = Mock()
        with self.assertRaisesRegex(ValueError, "max_tokens"):
            model.query([{"role": "user", "content": "hello"}])
        model.opener.open.assert_not_called()
