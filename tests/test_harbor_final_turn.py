"""Replay late Harbor decisions with the real Worker adapter and no live tools."""

import json
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch


class HarborFinalTurnTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            self.worker = import_module("examples.harbor-terminus.worker_loop")
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name)
        self.env = self.worker.ContainerEnvironment(
            "",
            self.output,
            dict(tool_timeout_seconds=10, tool_call_limit=256, max_command_bytes=32768),
            workdir="/app",
        )

    def test_remote_read_records_time_after_dispatch_without_a_local_generation(self):
        from harness_lab.tools.read_file import read, verify_receipt

        (self.output / "notes").write_text("first\nsecond\n")
        self.env.agent_deadline = 100
        now = Mock(return_value=90)

        def remote(mode, args):
            self.assertEqual(mode, "read_file")
            self.assertEqual(
                args, dict(path="notes", start_line=2, max_lines=200, reread=False)
            )
            now.return_value = 93.5
            return read(self.output, args)

        action = dict(
            tool="read_file", arguments=dict(path="/workspace/notes", start_line=2)
        )
        with (
            patch.object(self.env, "remote", side_effect=remote),
            patch.object(self.worker.time, "monotonic", now),
        ):
            visible = self.env.execute(action)
        self.assertEqual(visible["output"], "second\n")
        self.assertEqual(visible["remaining_agent_seconds"], 6.5)
        prefix = self.output / action["read_receipt"]
        verify_receipt(prefix)
        request = json.loads(prefix.with_suffix(".request.json").read_text())
        result = json.loads(prefix.with_suffix(".result.json").read_text())
        self.assertIsNone(request["workspace_generation"])
        self.assertEqual(result["wall_seconds"], 3.5)
        self.assertEqual(result["visible"], visible)

    def test_failed_read_receipt_cannot_publish_a_citation_or_count_a_read(self):
        action = dict(tool="read_file", arguments=dict(path="notes"))
        usage = self.output / "read-usage.json"
        before = usage.read_bytes()
        (self.output / "tool-001.result.json").touch()
        with (
            patch.object(self.env, "remote", return_value=dict(returncode=1, output="missing")),
            self.assertRaises(FileExistsError),
        ):
            self.env.execute(action)
        self.assertTrue((self.output / "tool-001.request.json").exists())
        self.assertNotIn("read_receipt", action)
        self.assertEqual(self.env.read_tools, {})
        self.assertEqual(self.env.read_usage.direct_reads, 0)
        self.assertEqual(usage.read_bytes(), before)

    def test_draft_bytes_only_on_stdin_after_a_rejected_write(self):
        args = {"path": "/tmp/test $(exit 3)", "content": "quoted '$(exit 2)'\r\n"}
        write = dict(command="write_file", tool="write_file", arguments=args)
        refusal = dict(returncode=1, stderr=json.dumps({"code": "PATH_NOT_ALLOWED"}))
        with (
            patch.object(self.env, "remote", return_value=refusal),
            patch.object(self.worker.subprocess, "run") as send,
        ):
            result = self.env.execute(write)
            self.assertEqual(result["returncode"], 1)
            self.assertIn("/drafts/d0001", result["rejected_draft"])
            send.assert_called_once()
            argv = send.call_args.args[0]
            self.assertEqual(argv[-1], "/drafts/d0001")
            self.assertNotIn(args["path"], str(argv))
            self.assertNotIn(args["content"], str(argv))
            self.assertEqual(send.call_args.kwargs["input"], args["content"].encode())
            self.assertTrue(send.call_args.kwargs["check"])
            self.env.tool_call_limit = 2
            self.assertNotIn("rejected_draft", self.env.execute(write))
            send.assert_called_once()

    def test_recheck_at_dispatch_after_killed_command_and_at_refusal(self):
        self.env.agent_deadline = 100
        now = Mock(return_value=65.3)

        def remote(mode, args, *, timeout):
            self.assertEqual(mode, "execute")
            if timeout == 21:
                now.return_value = 86.3
                return dict(
                    returncode=-9,
                    stopped_by="tool_wall_limit",
                    wall_seconds=21,
                    quiescence=dict(verified=True, reaped_descendants=2),
                )
            self.assertEqual(timeout, 1)
            return dict(returncode=0, quiescence=dict(verified=True))

        with (
            patch.object(self.worker.time, "monotonic", now),
            patch.object(self.env, "remote", side_effect=remote) as dispatch,
            patch.object(self.env, "check_identity", return_value={}),
        ):
            killed = self.env.execute(dict(command="slow", timeout_seconds=90))
            self.assertEqual(killed["exception_info"], "tool_wall_limit")
            self.assertEqual(killed["remaining_agent_seconds"], 13.7)
            self.assertEqual(killed["process_cleanup"]["reaped_descendants"], 2)
            self.assertIn("smaller", killed["command_recovery"])
            self.assertNotIn("timeout_seconds", killed["command_recovery"])
            now.return_value = 90.2
            save = self.env.execute(dict(command="save"))
            self.assertEqual(save["command_budget"]["effective_seconds"], 1)
            self.assertNotIn("command_recovery", save)
            now.return_value = 94.3
            declined = self.env.execute(
                dict(
                    tool="run_checks",
                    command="check",
                    arguments=dict(command="check", cwd="."),
                )
            )
            self.assertEqual(declined["exception_info"], "agent_time_reserve")
            self.assertNotIn("command_recovery", declined)
            self.assertNotIn("check_record", declined)
            self.assertFalse(list(self.env.checks.glob("c*.json")))
            now.return_value = 100
            with self.assertRaises(self.worker.DeadlineExceeded):
                self.env.execute(dict(command="late"))
            self.assertEqual(dispatch.call_count, 2)

    def test_check_timeout_uses_post_command_budget_and_keeps_evidence_literal(self):
        self.env.agent_deadline = 100
        now = Mock(return_value=40)

        def remote(mode, args, *, timeout):
            self.assertEqual(timeout, 10)
            now.return_value = 50
            return dict(
                stopped_by="tool_wall_limit",
                returncode=-9,
                stdout="partial output\n",
                quiescence=dict(verified=True, reaped_descendants=2),
            )

        with (
            patch.object(self.worker.time, "monotonic", now),
            patch.object(self.env, "remote", side_effect=remote) as dispatch,
            patch.object(self.env, "check_identity", return_value={}),
        ):
            result = self.env.execute(
                dict(
                    tool="run_checks",
                    command="slow",
                    arguments=dict(command="slow", cwd="."),
                )
            )
        dispatch.assert_called_once()
        self.assertIn('"timeout_seconds": 37', result["command_recovery"])
        self.assertEqual(result["output"], "partial output\n")
        record = json.loads((self.env.checks / "c0001.json").read_bytes())
        self.assertNotIn("command_recovery", record)
        self.assertEqual(record["command_budget"]["effective_seconds"], 10)
        self.assertEqual(record["process_cleanup"]["reaped_descendants"], 2)
        self.assertEqual(record["output"], result["output"])

    def test_cleanup_hint_and_shell_timeout_are_distinct(self):
        with patch.object(
            self.env,
            "remote",
            side_effect=[
                dict(
                    returncode=0, quiescence=dict(verified=True, reaped_descendants=1)
                ),
                dict(
                    returncode=124,
                    stdout="tool_wall_limit",
                    quiescence=dict(verified=True),
                ),
            ],
        ) as dispatch:
            ended = self.env.execute(dict(command="job &"))
            expired = self.env.execute(dict(command="timeout 1 check"))
        self.assertEqual(dispatch.call_count, 2)
        self.assertIn("foreground", ended["command_recovery"])
        self.assertNotIn("timeout_seconds", ended["command_recovery"])
        self.assertNotIn("command_recovery", expired)

    def test_fixed_native_budget_never_offers_an_unavailable_parameter(self):
        env = self.worker.IsolatedEnvironment(None, None, self.output, 10, 2)
        with patch.object(
            env, "workspace_tool", return_value=dict(stopped_by="tool_wall_limit")
        ):
            first = env.execute(dict(command="check"))
            last = env.execute(dict(command="check"))
        self.assertNotIn("timeout_seconds", first["command_recovery"])
        self.assertNotIn("command_recovery", last)

    def test_native_completion_depends_on_the_full_capture(self):
        from harness_lab.runtime.mini_bootstrap import Submitted
        from harness_lab.tools.finish_attempt import ECHO
        from harness_lab.tools.menu import TOOL_OUTPUT_CHARS

        env = self.worker.IsolatedEnvironment(None, None, self.output, 10)
        marker = ECHO.removeprefix("echo ")
        stdout = marker.ljust(TOOL_OUTPUT_CHARS)
        with patch.object(
            env, "workspace_tool", return_value=dict(ok=True, stdout=stdout, stderr="extra")
        ) as tool:
            visible = env.execute(dict(command=ECHO))
            self.assertTrue(visible["truncated"])
            self.assertEqual(visible["output"].strip(), marker)
            tool.return_value = dict(ok=True, stdout=marker + "\n")
            with self.assertRaises(Submitted):
                env.execute(dict(command=ECHO))

    def model(self):
        model = self.worker.HarborModel(
            "http://127.0.0.1:1",
            "fake",
            {},
            dict(
                structured_finalization=True,
                total_completion_token_limit=131072,
                max_completion_tokens_per_request=32768,
                context_capacity_tokens=32768,
                request_timeout_seconds=60,
            ),
            self.output,
        )
        model.control = Mock()
        model.history = self.worker.ObservationHistory(
            self.output, dict(mode="none", keep_recent=8, safety_tokens=256)
        )
        model.fresh_context = self.worker.FreshContext(
            self.output,
            dict(
                trigger="context_headroom",
                headroom_tokens=8192,
                max_resets=8,
                summary_checkpoint=True,
                min_remaining_agent_seconds=60,
            ),
            self.env,
            model=model,
        )
        model.fresh_context.sequence = model.fresh_context.reset_count = 8
        model.fresh_context.attempted = True
        model.fresh_context.decision = "applied"
        return model

    def test_physical_check_directory_is_canonicalized_before_dispatch(self):
        from io import BytesIO

        model = self.model()
        model.tool_environment = self.env
        model.limits.update(run_checks=True, max_command_timeout_seconds=120)
        model.history = model.fresh_context = None
        args = dict(command="python3 /tmp/test_term.py", cwd="/app", timeout_seconds=70)
        call = dict(
            id="id",
            type="function",
            function=dict(name="run_checks", arguments=json.dumps(args)),
        )
        response = dict(
            choices=[
                dict(
                    finish_reason="tool_calls",
                    message=dict(role="assistant", tool_calls=[call]),
                )
            ],
            usage=dict(prompt_tokens=20, completion_tokens=12),
        )
        with patch(
            "urllib.request.OpenerDirector.open",
            return_value=BytesIO(json.dumps(response).encode()),
        ):
            message = model.query([dict(role="user", content="task")])
        [action] = message["extra"]["actions"]
        self.assertEqual(action["arguments"], dict(command=args["command"], cwd="."))
        self.assertEqual(action["timeout_seconds"], 70)
        self.assertEqual(message["tool_calls"], [call])
        self.assertEqual(
            json.loads((self.output / "request-001.response.bin").read_bytes()),
            response,
        )

    def test_notice_only_after_last_reset_with_room_to_act(self):
        model = self.model()
        for resets, room, remaining in [
            (7, 7315, 13912),
            (8, 8193, 13912),
            (8, 131, 8916),
            (8, 7315, 33),
        ]:
            model.fresh_context.reset_count = resets
            self.assertIsNone(
                model.context_notice(dict(available_completion_tokens=room), remaining)
            )

    def test_shared_notice_only_names_available_tools(self):
        from harness_lab.runtime.coding_agent import LocalModel

        model = self.model()
        self.assertIs(type(model).context_notice, LocalModel.context_notice)
        room = dict(available_completion_tokens=4096)
        self.assertIn("finish_attempt", model.context_notice(room, 8192))
        model.limits["structured_finalization"] = False
        self.assertIsNone(model.context_notice(room, 8192))

    def test_advisory_never_displaces_a_usable_reply_or_breaks_the_byte_cap(self):
        from harness_lab.inference.preloop import ContextRequestTooLarge

        model = self.model()
        messages = [
            dict(role="system", content="system"),
            dict(role="user", content="task"),
        ]
        for count, reason in [
            (31550, "reply headroom"),
            (ContextRequestTooLarge(), "request byte limit"),
        ]:
            report = dict(
                input_tokens_after=31488,
                available_completion_tokens=1024,
                requested_completion_tokens=4096,
            )
            payload = dict(messages=messages.copy(), max_tokens=1024)
            with patch.object(model, "count_tokens", side_effect=[count]):
                model.add_budget_notice(messages, payload, report, 4096)
            self.assertEqual(report["budget_notice_skipped"], reason)
            self.assertEqual(len(messages), 2)
            self.assertEqual(payload, dict(messages=messages, max_tokens=1024))
            self.assertFalse(model.budget_feedback_sent)

    def test_path_pressure_recounts_once_and_keeps_both_limits(self):
        model = self.model()
        model.calls = 136
        model.completion_tokens = 131072 - 13912
        messages = [
            dict(role="system", content="system"),
            dict(role="user", content="task"),
        ]
        # Stop at dispatch to inspect the exact payload, then prepare the next attempt.
        with (
            patch.object(
                model, "count_tokens", side_effect=[25197, 25267, 25767]
            ) as counts,
            patch(
                "urllib.request.OpenerDirector.open", side_effect=ConnectionRefusedError
            ),
        ):
            for i, cap in [(137, 7245), (138, 6745)]:
                with self.assertRaises(ConnectionRefusedError):
                    model.query(messages)
                req = json.loads(
                    (self.output / f"request-{i}.request.json").read_bytes()
                )
                self.assertEqual(len(req["messages"]), 3)
                self.assertIn("No resets remain", req["messages"][-1]["content"])
                self.assertEqual(req["max_tokens"], cap)
        report = json.loads((self.output / "context-137.json").read_bytes())
        self.assertEqual(report["feedback_render_token_delta"], 70)
        self.assertEqual(report["budget_notice"]["completion_tokens_remaining"], 13912)
        self.assertEqual(counts.call_count, 3)
        self.assertEqual(model.fresh_context.reset_count, 8)
        self.assertEqual(self.env.calls, 0)
