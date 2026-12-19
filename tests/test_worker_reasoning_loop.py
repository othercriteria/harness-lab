"""Worker request, retry and budget controls with the pinned mini-SWE-agent."""

import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.context.observations import ObservationHistory
from harness_lab.inference.reasoning_stream import StreamResult
from harness_lab.runtime.coding_agent import LocalModel
from harness_lab.runtime.control import DeadlineExceeded
from harness_lab.runtime.mini_bootstrap import FormatError
from harness_lab.runtime.protocol import remaining_completion_tokens


class WorkerReasoningLoopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)
        self.model = LocalModel(
            "http://127.0.0.1:12345",
            "fake",
            {},
            {
                "total_completion_token_limit": 50,
                "max_completion_tokens_per_request": 32,
                "request_timeout_seconds": 10,
            },
            self.output,
        )
        self.model.interrupt_repeated_reasoning = True
        self.messages = [{"role": "user", "content": "inspect the workspace"}]

    @staticmethod
    def dispatched(*replies):
        responses = iter(replies)

        def send(*args, on_dispatch, **kwargs):
            on_dispatch()
            return next(responses)

        return send

    def completed(self, finish):
        call = {
            "id": "a",
            "type": "function",
            "function": {"name": "bash", "arguments": '{"command":"pwd"}'},
        }
        return StreamResult(
            {
                "usage": {"prompt_tokens": 11, "completion_tokens": 4},
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [call],
                        },
                        "finish_reason": finish,
                    }
                ],
            },
            None,
            False,
        )

    def reasoning_stop(self, finish="length"):
        response = self.completed(finish)
        response.response["choices"][0]["message"] = {
            "role": "assistant",
            "content": "",
            "reasoning_content": "private draft",
        }
        response.response["usage"]["completion_tokens"] = 32
        return response

    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_reasoning_only_length_bills_once_and_suggests_a_step(self, stream):
        self.model.limits["structured_finalization"] = True
        stream.side_effect = self.dispatched(
            self.reasoning_stop(), self.completed("tool_calls")
        )
        with self.assertRaises(FormatError) as failure:
            self.model.query(self.messages)
        note = failure.exception.messages[0]
        self.assertIn("32 of 32", note["content"])
        self.assertIn("finish_attempt", note["content"])
        self.assertNotIn("private draft", note["content"])
        self.assertIn(
            "private draft", (self.output / "request-001.response.bin").read_text()
        )
        self.model.query([*self.messages, note])
        payload = json.loads(stream.call_args.args[1])
        self.assertEqual(payload["max_tokens"], 18)
        self.assertNotIn("private draft", str(payload))
        self.assertEqual(remaining_completion_tokens(self.model), 14)

    def test_listener_must_come_from_the_current_qualified_launch(self):
        from harness_lab.inference.recovery_policy import (
            OWNER_VARIABLE,
            client_environment,
        )

        inherited = {OWNER_VARIABLE: "stale", "OTHER": "preserve"}
        owner = {"port": 12345}
        for flags, listener in (([], owner), (["--sleep-idle-seconds", "-1"], None)):
            self.assertEqual(client_environment(inherited, flags, listener), {"OTHER": "preserve"})
        env = client_environment(inherited, ["--sleep-idle-seconds", "-1"], owner)
        with patch.dict("os.environ", env):
            for enabled in (False, True):
                model = LocalModel(
                    self.model.origin, "fake", {},
                    self.model.limits | {"interrupt_repeated_reasoning": enabled}, self.output,
                )
                self.assertEqual(model.cancellation_owner, owner if enabled else None)

    def test_blocking_length_exhaustion_and_truncated_action(self):
        self.model.interrupt_repeated_reasoning = False
        self.model.limits["total_completion_token_limit"] = 36
        partial = self.completed("length").response
        partial["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{"
        responses = [partial, self.reasoning_stop().response]
        with patch.object(
            self.model.opener,
            "open",
            side_effect=[io.BytesIO(json.dumps(r).encode()) for r in responses],
        ) as send:
            for expected in ("before tool completion", "No generation budget remains"):
                with self.assertRaises(FormatError) as failure:
                    self.model.query(self.messages)
                self.assertIn(expected, failure.exception.messages[0]["content"])
            with self.assertRaises(DeadlineExceeded):
                self.model.query(self.messages)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(self.model.completion_tokens, 36)

    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_ordinary_missing_calls_do_not_get_length_diagnosis(self, stream):
        self.model.limits["structured_finalization"] = True
        stream.side_effect = self.dispatched(self.reasoning_stop("stop"))
        with self.assertRaises(FormatError) as failure:
            self.model.query(self.messages)
        self.assertNotIn("stopped for length", failure.exception.messages[0]["content"])

    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_cut_bills_reservation_and_leaves_repair_budget(self, stream):
        stream.side_effect = self.dispatched(
            StreamResult(None, {"copies": 6}, True),
            self.completed("tool_calls"),
        )
        with self.assertRaises(FormatError) as failure:
            self.model.query(self.messages)
        self.assertEqual(self.model.calls, 1)
        self.assertFalse((self.output / "request-001.response.bin").exists())
        receipt = json.loads((self.output / "request-001.repetition.json").read_text())
        self.assertEqual(
            (
                receipt["completion_tokens"],
                receipt["reserved_completion_tokens"],
                receipt["executed_tool_calls"],
            ),
            (None, 32, 0),
        )
        self.messages.extend(failure.exception.messages)
        reply = self.model.query(self.messages)
        body = json.loads(stream.call_args.args[1])
        self.assertIn("interrupted", body["messages"][-1]["content"])
        self.assertEqual(body["max_tokens"], 18)
        self.assertEqual(reply["extra"]["actions"][0]["command"], "pwd")
        usage = self.model.serialize()["info"]["local_model"]
        self.assertIsNone(usage["output_tokens"])
        self.assertEqual(usage["completion_budget_spent"], 36)
        self.assertEqual(usage["interrupted_token_reserve"], 32)
        self.assertEqual(usage["completed_request_output_tokens"], 4)
        self.assertEqual(
            (
                self.model.calls,
                self.model.completion_tokens,
                remaining_completion_tokens(self.model),
            ),
            (2, 4, 14),
        )

    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_length_finished_bash_with_valid_arguments_never_dispatches(self, stream):
        stream.side_effect = self.dispatched(self.completed("length"))
        with self.assertRaises(FormatError) as failure:
            self.model.query(self.messages)
        self.assertIn(
            "No calls were executed", failure.exception.messages[0]["content"]
        )
        self.assertEqual(self.model.completion_tokens, 4)
        self.assertEqual(self.model.interrupted_token_reserve, 0)

    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_reservation_consumes_last_allowance_without_sending_again(self, stream):
        self.model.limits["total_completion_token_limit"] = 28
        stream.side_effect = self.dispatched(StreamResult(None, {"copies": 6}, True))
        with self.assertRaises(FormatError):
            self.model.query(self.messages)
        with self.assertRaises(DeadlineExceeded):
            self.model.query(self.messages)
        self.assertEqual(self.model.completion_tokens, 0)
        self.assertEqual(self.model.interrupted_token_reserve, 28)
        self.assertEqual((self.model.calls, stream.call_count), (1, 1))

    def test_deadline_accounting_at_http_dispatch_boundary(self):
        self.model.prompt_tokens = 11
        self.model.completion_tokens = 4
        with patch(
            "harness_lab.inference.reasoning_stream.http.client.HTTPConnection"
        ) as http:
            connection = http.return_value
            connection.connect.side_effect = DeadlineExceeded("while connecting")
            with self.assertRaises(DeadlineExceeded):
                self.model.query(self.messages)
            connection.request.assert_not_called()
            self.assertEqual(
                self.model.token_usage(),
                {
                    "input_tokens": 11,
                    "output_tokens": 4,
                    "completed_request_prompt_tokens": 11,
                    "completed_request_output_tokens": 4,
                    "interrupted_token_reserve": 0,
                    "completion_budget_spent": 4,
                },
            )

            connection.connect.side_effect = None
            connection.getresponse.side_effect = DeadlineExceeded("awaiting backend")
            with self.assertRaises(DeadlineExceeded):
                self.model.query(self.messages)
            connection.request.assert_called_once()
            self.assertEqual(
                self.model.token_usage(),
                {
                    "input_tokens": None,
                    "output_tokens": None,
                    "completed_request_prompt_tokens": 11,
                    "completed_request_output_tokens": 4,
                    "interrupted_token_reserve": 32,
                    "completion_budget_spent": 36,
                },
            )
            self.assertEqual(remaining_completion_tokens(self.model), 14)

        # A later measured reply reconciles only its own reservation.
        def complete(origin, body, path, *, on_dispatch, **kwargs):
            self.assertEqual(json.loads(body)["max_tokens"], 14)
            on_dispatch()
            return self.completed("tool_calls")

        with patch("harness_lab.inference.reasoning_stream.stream_chat", complete):
            self.model.query(self.messages)
        self.assertEqual(
            self.model.token_usage(),
            {
                "input_tokens": None,
                "output_tokens": None,
                "completed_request_prompt_tokens": 22,
                "completed_request_output_tokens": 8,
                "interrupted_token_reserve": 32,
                "completion_budget_spent": 40,
            },
        )

    @patch("harness_lab.inference.cancellation.reconcile_cancellation")
    @patch("harness_lab.inference.cancellation.begin_accounting")
    @patch("harness_lab.inference.reasoning_stream.stream_chat")
    def test_proven_upper_bound_releases_allowance_and_preserves_unknown_usage(
        self, stream, begin, reconcile
    ):
        self.model.cancellation_owner = {"port": 12345}
        begin.return_value = {"ok": True}
        stream.side_effect = self.dispatched(
            StreamResult(None, {"reasoning_position_bytes": 8192}, True),
            self.completed("tool_calls"),
        )
        reconcile.return_value = {
            "basis": "owned_metrics_upper_bound",
            "charge": 12,
            "usage_exact": False,
        }
        with self.assertRaises(FormatError) as error:
            self.model.query(self.messages)
        receipt = json.loads((self.output / "request-001.repetition.json").read_bytes())
        self.assertEqual(
            (
                receipt["request_completion_cap"],
                receipt["reserved_completion_tokens"],
                receipt["remaining_completion_allowance"],
            ),
            (32, 12, 38),
        )
        self.assertIsNone(receipt["completion_tokens"])
        self.messages.extend(error.exception.messages)
        self.model.query(self.messages)
        self.assertEqual(json.loads(stream.call_args.args[1])["max_tokens"], 32)
        self.assertEqual(self.model.token_usage()["completion_budget_spent"], 16)
        self.assertIsNone(self.model.token_usage()["output_tokens"])
        reconcile.assert_called_once()

    def test_cut_retry_following_action_and_eviction(self):
        reason = "prior reasoning\n\n" + ("repeat" * 460 + "\n\n") * 3
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            model = LocalModel(
                "http://127.0.0.1:12345",
                "fake",
                {},
                dict(
                    interrupt_repeated_reasoning=True,
                    paragraph_repetition_min_copies=3,
                    preloop_recovery=True,
                    total_completion_token_limit=22000,
                    max_completion_tokens_per_request=4000,
                    request_timeout_seconds=10,
                    context_capacity_tokens=8000,
                ),
                output,
            )
            model.history = ObservationHistory(
                output, dict(mode="none", keep_recent=2, safety_tokens=256)
            )
            model.agent_deadline = time.monotonic() + 30
            messages = [{"role": "user", "content": "task"}]
            fired = False

            def send(origin, wire, path, *, on_dispatch, **kwargs):
                nonlocal fired
                on_dispatch()
                self.assertTrue(kwargs["retain_interrupted_reasoning"])
                if not fired:
                    fired = True
                    hit = kwargs["detector"].feed(reason)
                    self.assertEqual(hit["copies"], 3)
                    return StreamResult(None, hit, True, reason)
                return StreamResult(
                    dict(
                        usage=dict(prompt_tokens=expected_count, completion_tokens=3),
                        choices=[
                            dict(
                                finish_reason="tool_calls",
                                message=dict(
                                    role="assistant",
                                    content="",
                                    tool_calls=[
                                        dict(
                                            id="t",
                                            type="function",
                                            function=dict(
                                                name="bash",
                                                arguments='{"command":"pwd"}',
                                            ),
                                        )
                                    ],
                                ),
                            )
                        ],
                    ),
                    None,
                    False,
                )

            expensive = False

            def count(p, phase, *, required_render=None):
                exists = any(m.get("reasoning_content") for m in p["messages"])
                if required_render:
                    self.assertIn(
                        "<|message_model|><|content_thinking|>", required_render
                    )
                return (7500 if expensive else 2500) if exists else 1000

            with (
                patch.object(model, "count_tokens", count),
                patch("harness_lab.inference.reasoning_stream.stream_chat", send),
            ):
                with self.assertRaises(FormatError) as error:
                    model.query(messages)
                messages.extend(error.exception.messages)
                self.assertIn("cycle began", messages[-1]["content"])
                expected_count = 2500
                reply = model.query(messages)
                self.assertEqual(reply["extra"]["actions"][0]["command"], "pwd")
                messages.extend(
                    [
                        reply,
                        dict(role="tool", content="workspace-path", tool_call_id="t"),
                    ]
                )
                model.query(messages)
                for n in [2, 3]:
                    p = json.loads(
                        (output / f"request-{n:03}.request.json").read_bytes()
                    )
                    self.assertEqual(
                        sum("reasoning_content" in m for m in p["messages"]), 1
                    )
                self.assertFalse((output / "request-003.preloop.json").exists())
                expensive = True
                expected_count = 1000
                model.query(messages)
                self.assertTrue(
                    (output / "request-004.preloop-eviction.json").is_file()
                )
                self.assertIsNone(model.preloop)
