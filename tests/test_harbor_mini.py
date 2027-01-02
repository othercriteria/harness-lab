"""Exercise the real upstream loop without Docker, a GPU or a model service."""

import json
import os
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch


class MiniTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with (
            patch.dict(os.environ),
            patch.object(sys, "path", [str(example), *sys.path]),
        ):
            cls.mini = import_module("mini_loop")
            cls.profile = import_module("worker_profile").GLIMMER_DFLASH

    def test_scripted_control_and_no_container_warmup(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "control"
            replies = [
                dict(stdout="ready\n", stderr="", returncode=0),
                dict(stdout="", stderr="", returncode=-9, stopped_by="tool_wall_limit"),
                dict(stdout="x" * 12000, stderr="", returncode=0),
                dict(
                    stdout="COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT\n",
                    stderr="",
                    returncode=0,
                ),
            ]
            origin = "http://127.0.0.1:1"
            with patch.object(self.mini, "docker_tool", side_effect=replies) as execute:
                self.mini.run(
                    "control", output, "A task", origin, "a" * 12, self.profile, 9, 900
                )
                self.assertEqual(execute.call_count, 4)
                for cid, command, seconds in (c.args for c in execute.call_args_list):
                    self.assertEqual(cid, "a" * 12)
                    self.assertTrue(command.startswith("exec 2>&1\n"))
                    self.assertEqual(seconds, 1)
                first = json.loads((output / "request-001.json").read_bytes())
                self.assertEqual(first["seed"], 9)
                self.assertEqual(first["tools"], [self.mini.BASH_TOOL])
                last = json.loads((output / "request-004.json").read_bytes())
                self.assertIn("tool_wall_limit", last["messages"][-3]["content"])
                self.assertEqual(
                    json.loads(last["messages"][-1]["content"])["elided_chars"], 2000
                )
                incomplete = json.loads(
                    (output / "incomplete/outcome.json").read_bytes()
                )
                self.assertEqual(incomplete["exit_status"], "RepeatedFormatError")
                self.assertEqual(incomplete["commands"], 0)
                with patch.object(self.mini.LocalChat, "_query") as query:
                    self.mini.run(
                        "warm",
                        output / "warm",
                        "A task",
                        origin,
                        "",
                        self.profile,
                        9,
                        90,
                    )
                    query.assert_called_once_with(first["messages"])
                self.assertEqual(execute.call_count, 4)

    def test_summary_consumes_a_request_and_does_not_execute_bash(self):
        mini = self.mini
        for limit, state in (
            (2, "complete"),
            (2, "empty"),
            (3, "complete"),
            (3, "clipped"),
            (3, "unknown"),
            (3, "empty"),
        ):
            empty = state == "empty"
            with (
                self.subTest(limit=limit, state=state),
                tempfile.TemporaryDirectory() as tmp,
            ):
                output = Path(tmp) / "run"
                action = mini.scripted_reply(1, "pwd")
                action["usage"].update(prompt_tokens=24000, total_tokens=24000)
                summary = mini.scripted_reply(2, None)
                if empty:
                    choice = summary["choices"][0]
                    choice["message"].update(content="", reasoning_content="unfinished")
                    choice["finish_reason"] = "length"
                if state == "clipped":
                    summary["choices"][0]["finish_reason"] = "length"
                if state == "unknown":
                    summary["choices"][0].pop("finish_reason")
                summary["usage"].update(
                    prompt_tokens=31000, completion_tokens=12, total_tokens=31012
                )
                finish = mini.scripted_reply(
                    3, "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
                )
                with (
                    patch.dict(os.environ, MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT="1"),
                    patch.object(mini, "default_call_limit", return_value=limit),
                    patch.object(mini.http.client, "HTTPConnection") as http,
                    patch.object(mini, "docker_tool") as bash,
                ):
                    reply = http.return_value.getresponse.return_value
                    reply.status = 200
                    reply.read.side_effect = [
                        json.dumps(x).encode() for x in (action, summary, finish)
                    ]
                    bash.side_effect = [
                        dict(stdout="/app", stderr="", returncode=0),
                        dict(
                            stdout="COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
                            stderr="",
                            returncode=0,
                        ),
                    ]
                    mini.run(
                        "model",
                        output,
                        "A task",
                        "http://127.0.0.1:1",
                        "a" * 12,
                        self.profile,
                        9,
                        900,
                    )
                    self.assertEqual(http.call_count, limit)
                    self.assertEqual(bash.call_count, limit - 1)
                result = json.loads((output / "outcome.json").read_bytes())
                self.assertEqual(result["requests"], limit)
                native = json.loads((output / "native.json").read_bytes())
                stats = native["info"]["model_stats"]
                self.assertEqual(stats["api_calls"], limit)
                if limit == 2:
                    self.assertEqual(stats["upstream_api_calls"], 3)
                self.assertEqual(result["output_tokens"], 12)
                self.assertEqual(result["summary_requests"], 1)
                (attempt,) = result["summary_attempts"]
                self.assertEqual(attempt["state"], state)
                self.assertIs(attempt["replaced"], not empty)
                self.assertEqual(
                    attempt["finish_reason"],
                    {"complete": "stop", "unknown": None}.get(state, "length"),
                )
                self.assertEqual(attempt["headroom_tokens"], 1768)
                self.assertEqual(attempt["completion_tokens"], 12)
                self.assertEqual(
                    attempt.get("next_prompt_tokens"), 0 if limit == 3 else None
                )
                self.assertEqual(result["compactions"], 0 if empty else 1)
                self.assertEqual(
                    result["exit_status"],
                    "Submitted" if limit == 3 else "LimitsExceeded",
                )
                request = json.loads((output / "request-002.json").read_bytes())
                self.assertEqual(request["tool_choice"], "none")
                if limit == 3:
                    resumed = json.loads((output / "request-003.json").read_bytes())
                    self.assertEqual(resumed["messages"][:2], request["messages"][:2])
                    if empty:
                        (attempt,) = native["info"]["skipped_summaries"]
                        self.assertEqual(attempt["before"], 4)
                        self.assertEqual(
                            attempt["request"]["content"],
                            request["messages"][-1]["content"],
                        )
                        self.assertEqual(resumed["messages"], request["messages"][:-1])
                        continue
                    self.assertEqual(len(resumed["messages"]), 3)
                    self.assertIn(
                        "[Context compaction]", resumed["messages"][2]["content"]
                    )
                    self.assertNotIn("tool_choice", resumed)

    def test_multiple_summaries_then_rejected_prompt(self):
        mini = self.mini
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT="1"),
            patch.object(mini.http.client, "HTTPConnection") as http,
            patch.object(
                mini,
                "docker_tool",
                return_value=dict(stdout="/app", stderr="", returncode=0),
            ),
        ):
            output = Path(tmp) / "run"
            action = mini.scripted_reply(1, "pwd")
            action["usage"].update(prompt_tokens=24000, total_tokens=24000)
            summary = mini.scripted_reply(2, None)
            summary["usage"].update(
                prompt_tokens=25000, completion_tokens=500, total_tokens=25500
            )
            responses = []
            for payload in [
                action,
                summary,
                action,
                summary,
                action,
                {
                    "error": {
                        "type": "exceed_context_size_error",
                        "n_prompt_tokens": 33299,
                    }
                },
            ]:
                response = Mock(status=400 if "error" in payload else 200)
                response.read.return_value = json.dumps(payload).encode()
                responses.append(response)
            http.return_value.getresponse.side_effect = responses
            mini.run(
                "model",
                output,
                "Task",
                "http://127.0.0.1:1",
                "a" * 12,
                self.profile,
                9,
                900,
            )
            result = json.loads((output / "outcome.json").read_bytes())
            self.assertEqual(result["exit_status"], "ContextLengthExceeded")
            self.assertEqual(result["compactions"], 2)
            self.assertEqual(result["summary_requests"], 3)
            self.assertEqual(result["requests"], 6)
            self.assertEqual(result["input_tokens"], 122000)
            self.assertEqual(result["output_tokens"], 1000)
            rows = result["summary_attempts"]
            self.assertEqual([a["request"] for a in rows], [2, 4, 6])
            self.assertEqual(
                [a.get("next_prompt_tokens") for a in rows], [24000, 24000, None]
            )
            self.assertEqual([a["replaced"] for a in rows], [True, True, False])
            self.assertEqual(rows[-1]["state"], "context_rejected")
            self.assertEqual(rows[-1]["prompt_tokens"], 33299)
            self.assertNotIn("completion_tokens", rows[-1])

    def test_only_explicit_context_rejections_are_limits(self):
        mini = self.mini
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT="1"),
            patch.object(mini.http.client, "HTTPConnection") as http,
            patch.object(mini, "docker_tool") as bash,
        ):
            reply = http.return_value.getresponse.return_value
            reply.status = 400
            reply.read.return_value = b'{"error":{"type":"exceed_context_size_error"}}'

            def run(name):
                mini.run(
                    "model",
                    Path(tmp) / name,
                    "Task",
                    "http://127.0.0.1:1",
                    "a" * 12,
                    self.profile,
                    9,
                    900,
                )

            run("overflow")
            outcome = json.loads((Path(tmp) / "overflow/outcome.json").read_bytes())
            self.assertEqual(outcome["exit_status"], "ContextLengthExceeded")
            self.assertEqual(outcome["requests"], 1)
            self.assertEqual(outcome["output_tokens"], 0)
            reply.read.return_value = b'{"error":{"type":"unrelated"}}'
            with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
                run("other")
            bash.assert_not_called()

    def test_invalid_destination_never_dispatches(self):
        with patch.object(self.mini, "docker_tool") as execute:
            for cid in ("", "-it", "123", "a" * 12 + "\n"):
                with self.assertRaises(ValueError):
                    self.mini.TaskBash(cid, Path("."), 0)
            for origin, profile in (
                ("http://example.com:80", self.profile),
                ("http://127.0.0.1:1", "unknown"),
            ):
                with self.assertRaises(ValueError):
                    self.mini.LocalChat(origin, Path("."), profile, 0, 0)
            execute.assert_not_called()
