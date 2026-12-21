"""CPU-only check of the pinned pi CLI at settlement and recovery boundaries."""

import argparse
import json
import subprocess
import threading
import time
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_runner
from check_pi_bridge import MODEL, ScriptedModel


class EndingModel(ScriptedModel):
    def do_POST(self):
        server = self.server
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        delta = {"role": "assistant"}
        reason = "stop"
        usage = 50
        if not request.get("tools"):
            kind = "summary"
            delta["content"] = "scripted summary"
            if server.case == "deadline" and server.answer_margin:
                time.sleep(max(0, server.deadline - time.monotonic() + 0.25))
        elif server.case != "resume" and server.calls.count("tool") < 3:
            kind = "tool"
            reason = "tool_calls"
            delta["tool_calls"] = [
                {
                    "index": 0,
                    "id": f"call_{len(server.calls)}",
                    "type": "function",
                    "function": {
                        "name": "bash",
                        "arguments": json.dumps({"command": "printf stub"}),
                    },
                }
            ]
        elif server.case in ("length", "resume") and "length" not in server.calls:
            kind = reason = "length"
            delta["content"] = ""
            if server.case == "length":
                usage = 26000
        else:
            kind = "answer"
            if server.case != "resume":
                usage = 26000
            delta["content"] = "visible answer"
            if server.case == "deadline":
                time.sleep(max(0, server.deadline - time.monotonic() - 1))
            server.answer_margin = server.deadline - time.monotonic()
        server.calls.append(kind)
        try:
            self.respond(len(server.calls), delta, reason, usage)
        except (BrokenPipeError, ConnectionResetError):
            if server.case != "deadline" or kind != "summary":
                raise


def exercise(root, output, case, skip):
    original = pi_runner.invoke_pi

    def invoke(args, prompt, path, bridge):
        # Observe the actual deadline so startup time cannot shift the test.
        server.deadline = bridge.deadline
        original(args, prompt, path, bridge)

    def tool(*args):
        # Enough history for pi to find a cut point. Never run model commands.
        return dict(stdout="x" * 36000, stderr="", returncode=0)

    with (
        HTTPServer(("127.0.0.1", 0), EndingModel) as server,
        patch.object(pi_runner, "invoke_pi", invoke),
    ):
        server.case = case
        server.calls = []
        server.answer_margin = None
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            pi_runner.run_pi(
                root,
                output,
                "Test",
                "/app",
                f"http://127.0.0.1:{server.server_port}",
                MODEL,
                {"seed": 42},
                seconds=8 if case == "deadline" else 20,
                tool=tool,
                continue_on_length=True,
                skip_final_compaction=skip,
                max_requests=12,
            )
            outcome = "ok"
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        finally:
            server.shutdown()
            thread.join()
    path, last = pi_runner.session_tail(output / "sessions")
    events = [json.loads(line)["type"] for line in path.read_text().splitlines()]
    assert (
        last["stopReason"] == "stop" and last["content"][0]["text"] == "visible answer"
    )
    assert (output / "continuation.json").exists() == (case == "resume")
    assert outcome == ("timeout" if case == "deadline" and not skip else "ok")
    expected = [] if case == "resume" else ["tool"] * 3
    if case in ("resume", "length"):
        expected.append("length")
    if case == "length":
        expected.append("summary")
    expected.append("answer")
    if case in ("stop", "deadline") and not skip:
        expected.append("summary")
    assert server.calls == expected, server.calls
    assert events.count("compaction") == expected.count("summary") - (
        outcome == "timeout"
    )
    return dict(
        case=case,
        skip=skip,
        outcome=outcome,
        calls=server.calls,
        seconds_left_at_answer=round(server.answer_margin, 3),
        completed_compactions=events.count("compaction"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("This check requires assertions enabled")
    for case in ("stop", "length", "resume", "deadline"):
        baseline = None
        for skip in (False, True):
            output = args.output.resolve() / f"{case}-{'skip' if skip else 'stock'}"
            result = exercise(args.root.resolve(), output, case, skip)
            requests = [
                path.read_bytes() for path in sorted(output.glob("request-*.json"))
            ]
            assert len(requests) == len(result["calls"])
            if skip:
                assert requests == baseline[: len(requests)]
            else:
                baseline = requests
            print(json.dumps(result), flush=True)
