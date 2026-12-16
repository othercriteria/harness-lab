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


class Measured(Exception):
    """Stop the scored path at the first context measurement."""


class HarborWarmupTests(unittest.TestCase):
    def test_warmup_uses_the_scored_request_and_transport(self):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with patch.object(sys, "path", [str(example), *sys.path]):
            worker = import_module("examples.harbor-terminus.worker_loop")
        for override in (
            [],
            ["--no-worker-reasoning-loop"],
            ["--no-worker-preloop-recovery", "--worker-paragraph-copies", "6"],
        ):
            with self.subTest(override=override), tempfile.TemporaryDirectory() as root:

                def invoke(mode):
                    args = [
                        "worker_loop.py",
                        mode,
                        "query-optimize",
                        "http://127.0.0.1:12345",
                        "",
                        str(Path(root) / mode),
                        "900",
                        "inkling-iq4nl-b13171-32k-dspark-n7",
                        "23940",
                        "--starter-bash",
                        "async",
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
                    patch.object(
                        worker.LocalModel, "count_tokens", side_effect=Measured
                    ) as scored,
                ):
                    blocking.return_value.__enter__.return_value = io.BytesIO(
                        json.dumps(response).encode()
                    )
                    start = time.monotonic()
                    invoke("warm")
                    with self.assertRaises(Measured):
                        invoke("model")
                expected = scored.call_args.args[0] | {"max_tokens": 1}
                self.assertEqual(
                    expected["stream"], "--no-worker-reasoning-loop" not in override
                )
                if expected["stream"]:
                    blocking.assert_not_called()
                    stream.assert_called_once()
                    self.assertLessEqual(
                        stream.call_args.kwargs["deadline"], time.monotonic() + 90
                    )
                    self.assertGreaterEqual(
                        stream.call_args.kwargs["deadline"], start + 90
                    )
                    sent = stream.call_args.args[1]
                else:
                    stream.assert_not_called()
                    blocking.assert_called_once()
                    self.assertEqual(blocking.call_args.kwargs["timeout"], 90)
                    sent = blocking.call_args.args[0].data
                self.assertEqual(json.loads(sent), expected)
                self.assertEqual(
                    (Path(root) / "warm/effective-config.json").read_bytes(),
                    (Path(root) / "model/effective-config.json").read_bytes(),
                )
