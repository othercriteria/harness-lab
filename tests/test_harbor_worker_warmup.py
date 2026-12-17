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
