"""First-request parity with the installed Worker, without a backend or container."""

import io
import json
import sys
import tempfile
import time
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from harness_lab.inference.reasoning_stream import StreamResult


class Dispatched(Exception):
    """Stop after the scored request reaches its transport."""


class HarborWarmupTests(unittest.TestCase):
    def test_mixed_image_batch_repair_names_the_tool_and_executes_nothing(self):
        from unittest.mock import Mock

        from harness_lab.runtime.mini_bootstrap import FormatError
        from harness_lab.tools.finish_attempt import actions

        image = {
            "id": "v",
            "type": "function",
            "function": {"name": "view_image", "arguments": "{}"},
        }
        bash = {
            "id": "b",
            "type": "function",
            "function": {"name": "bash", "arguments": "{}"},
        }
        dispatch = Mock()
        for calls in ([bash, image], [image, bash], [image, image | {"id": "w"}]):
            with self.assertRaises(FormatError) as raised:
                actions(
                    {"tool_calls": calls},
                    {},
                    None,
                    finish_reason="tool_calls",
                    extra_actions={"view_image": dispatch},
                )
            feedback = raised.exception.messages[0]["content"]
            self.assertIn("No calls from that response were executed", feedback)
            self.assertIn("exactly one view_image call", feedback)
        dispatch.assert_not_called()

    def test_private_host_evidence_is_readable_only_in_its_container_copy(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
        with tempfile.TemporaryDirectory() as root:
            output = Path(root)
            env = worker.ContainerEnvironment(
                "", output,
                dict(tool_timeout_seconds=10, tool_call_limit=20, max_command_bytes=8192),
            )
            env.cid = "test-container"
            env.history_archive = output / "private"
            env.history_archive.mkdir(mode=0o700)
            manifest = env.history_archive / "manifest.json"
            env.checks.mkdir(exist_ok=True)
            record = env.checks / "c0001.json"
            for path in (manifest, record):
                path.write_bytes(b"{}")
                path.chmod(0o600)
            with patch.object(worker.subprocess, "run") as run:
                env._publish_evidence()
                initial = run.call_args_list.copy()
                env._publish_evidence()
                self.assertEqual(run.call_args_list, initial)
            commands = [call.args[0] for call in initial]
            self.assertIn(
                ["docker", "exec", "test-container", "chmod", "-R", "a=rX", "/history"],
                commands,
            )
            publish, = [call for call in initial if call.args[0][-1] == "/checks/c0001.json"]
            self.assertIn("umask 022", publish.args[0][-3])
            self.assertEqual(publish.kwargs["input"], b"{}")
            for path in (manifest, record):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_image_read_can_cross_a_real_context_boundary(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
        from types import SimpleNamespace

        from harness_lab.runtime.control import UnsafeCleanup

        with tempfile.TemporaryDirectory() as root:
            output = Path(root)
            env = worker.ContainerEnvironment(
                "",
                output,
                dict(
                    tool_timeout_seconds=10,
                    tool_call_limit=20,
                    max_command_bytes=8192,
                    view_image=True,
                ),
            )
            env.agent_deadline = time.monotonic() + 300
            args = {"path": "missing.png"}
            with patch.object(env, "remote", return_value={"error": "Missing PNG"}):
                result = env.execute(
                    dict(tool="view_image", arguments=args, tool_call_id="1")
                )
            self.assertEqual(env.read_tools, {1: "view_image"})
            messages = [
                {"role": "system", "content": "system"},
                {"role": "user", "content": "task"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "1",
                            "type": "function",
                            "function": {
                                "name": "view_image",
                                "arguments": json.dumps(args),
                            },
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "1", "content": json.dumps(result)},
            ]
            model = SimpleNamespace(
                calls=1,
                completion_tokens=1,
                prompt_tokens=10,
                limits={"step_limit": 10, "total_completion_token_limit": 1000},
            )

            def reset():
                policy = {
                    "after_elapsed_agent_fraction": 0.5,
                    "min_remaining_agent_seconds": 180,
                }
                fresh = worker.FreshContext(output, policy, env)
                fresh.start(env.agent_deadline, 705)
                fresh.completed_cycle(messages[2], messages[3:])
                return fresh.before_query(messages, model)

            env.read_tools[1] = "read_file"
            with self.assertRaises(UnsafeCleanup):
                reset()
            env.read_tools[1] = "view_image"
            self.assertTrue(reset())
            self.assertEqual(env.calls, 1)

    def test_warmup_uses_the_scored_request_and_transport(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
        for vision, override in (
            (False, []),
            (False, ["--no-worker-reasoning-loop"]),
            (False, ["--no-worker-preloop-recovery", "--worker-paragraph-copies", "6"]),
            (True, []),
        ):
            with (
                self.subTest(vision=vision, override=override),
                tempfile.TemporaryDirectory() as root,
            ):

                def invoke(mode):
                    args = [
                        "worker_loop.py",
                        mode,
                        "chess-best-move" if vision else "query-optimize",
                        "http://127.0.0.1:12345",
                        "",
                        str(Path(root) / mode),
                        "900",
                        "inkling-iq4nl-b13171-32k-dspark-n7"
                        + ("-vision" if vision else ""),
                        "23940",
                        *([] if vision else ["--starter-bash", "async"]),
                        *override,
                    ]
                    with (
                        patch.object(sys, "argv", args),
                        patch.object(sys, "stdin", io.StringIO("Test task")),
                    ):
                        worker.main()

                response = {"usage": {"prompt_tokens": 100, "completion_tokens": 1}}
                with (
                    patch.dict("os.environ", {"HARNESS_LAB_CANCELLATION_OWNER": ""}),
                    patch(
                        "harness_lab.inference.reasoning_stream.stream_chat",
                        return_value=StreamResult(response, None, False),
                    ) as stream,
                    patch("urllib.request.OpenerDirector.open") as blocking,
                    patch.object(worker.LocalModel, "count_tokens", return_value=100),
                ):
                    blocking.return_value.__enter__.return_value = io.BytesIO(
                        json.dumps(response).encode()
                    )
                    start = time.monotonic()
                    invoke("warm")
                    stream.side_effect = blocking.side_effect = Dispatched
                    with self.assertRaises(Dispatched):
                        invoke("model")
                scored = json.loads(
                    (Path(root) / "model/request-001.request.json").read_bytes()
                )
                names = [tool["function"]["name"] for tool in scored["tools"]]
                self.assertEqual(names.count("view_image"), int(vision))
                self.assertEqual(
                    "view_image" in scored["messages"][0]["content"], vision
                )
                expected = scored | {"max_tokens": 1}
                self.assertEqual(
                    expected["stream"], "--no-worker-reasoning-loop" not in override
                )
                if expected["stream"]:
                    blocking.assert_not_called()
                    self.assertEqual(stream.call_count, 2)
                    warm, normal = stream.call_args_list
                    self.assertLessEqual(warm.kwargs["deadline"], time.monotonic() + 90)
                    self.assertGreaterEqual(warm.kwargs["deadline"], start + 90)
                    sent = warm.args[1]
                    self.assertEqual(json.loads(normal.args[1]), scored)
                else:
                    stream.assert_not_called()
                    self.assertEqual(blocking.call_count, 2)
                    warm, normal = blocking.call_args_list
                    self.assertEqual(warm.kwargs["timeout"], 90)
                    sent = warm.args[0].data
                    self.assertEqual(json.loads(normal.args[0].data), scored)
                self.assertEqual(json.loads(sent), expected)
                self.assertEqual(
                    json.loads((Path(root) / "warm/warmup.request.json").read_bytes()),
                    expected,
                )
                config = json.loads(
                    (Path(root) / "model/effective-config.json").read_bytes()
                )
                self.assertEqual(config["sampling_policy"], "registry-v1")
                limits = config["limits"]
                self.assertEqual(limits["agent_wall_seconds"], 900)
                self.assertEqual(limits["verification_reserve_seconds"], 0)
                for field in ("status", "success", "budget_note", "timing"):
                    self.assertNotIn(field, limits)
                self.assertEqual(
                    {k: scored[k] for k in config["sampling"]}, config["sampling"]
                )
                self.assertEqual(
                    (Path(root) / "warm/effective-config.json").read_bytes(),
                    (Path(root) / "model/effective-config.json").read_bytes(),
                )
