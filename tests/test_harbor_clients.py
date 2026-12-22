"""Scripted Harbor clients, without Docker, model execution or network access."""

import io
import json
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from harness_lab.observatory.harbor import HarborCatalog

example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
with patch.dict(sys.modules), patch.object(sys, "path", [str(example), *sys.path]):
    guest = import_module("clients.guest")
    relay = import_module("clients.relay")
    profile = import_module("worker_profile")


def request():
    return {
        "model": "local",
        "messages": [{"role": "user", "content": "test"}],
        "max_completion_tokens": 50000,
        "seed": 98,
        "api_base": "https://invalid.example",
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "task_bash",
                    "parameters": {
                        "type": "object",
                        "properties": {"command": {"type": "string"}},
                        "required": ["command"],
                        "additionalProperties": False,
                    },
                },
            }
        ],
    }


class ClientTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "panel"
        self.enterContext(patch.object(relay, "model_name", return_value="local"))
        self.enterContext(
            patch.object(
                relay,
                "registered_profile",
                return_value={"sampling": {"temperature": 1}},
            )
        )

    def agent(self, runner):
        path = self.root / "trials" / runner / "agent"
        path.mkdir(parents=True)
        return SimpleNamespace(
            client=runner,
            logs_dir=path,
            model_name="local",
            seed=17,
            name=lambda: "test",
            version=lambda: "1",
            worker_profile=profile.GLIMMER_DFLASH,
            control=True,
            request_limit=2,
            tool_limit=2,
            budget_seconds=900,
        )

    def test_wire_allowlist_and_profile(self):
        for runner in profile.CLIENTS:
            for mode in (runner, runner + "-control"):
                profile.validate_runner(
                    profile.GLIMMER_DFLASH, mode, task="prove-plus-comm"
                )
                profile.validate_runner(profile.GLIMMER_DFLASH, mode, task="build-pmars")
                with self.assertRaises(ValueError):
                    profile.validate_runner(
                        profile.QWEN_PROFILE, mode, task="prove-plus-comm"
                    )
                with self.assertRaises(ValueError):
                    profile.validate_runner(
                        profile.GLIMMER_DFLASH, mode, task="unknown"
                    )

        def send(body):
            return relay.payload(body, "oc1", profile.GLIMMER_DFLASH, 17)

        wire = send(request())
        self.assertEqual(wire["seed"], 17)
        self.assertNotIn("api_base", wire)
        self.assertEqual(wire["max_tokens"], 16384)
        for patch_data in (
            {"tools": []},
            {"model": "other"},
            {"max_completion_tokens": -1},
            {"messages": [{"role": "user", "content": [{"type": "image_url"}]}]},
        ):
            with self.assertRaises(ValueError):
                send(request() | patch_data)
        data = request()
        data["tools"][0]["function"]["name"] = "other"
        with self.assertRaises(ValueError):
            send(data)
        with self.assertRaises(ValueError):
            relay.complete("http://localhost:8000", wire, self.root, "001", 1)

    def test_control_must_act_and_receive_real_observation(self):
        obj = relay.Relay(self.agent("oc2"), "fixed-cid", "task")
        reply = obj.chat(request())
        with self.assertRaises(RuntimeError):
            obj.finish("done")
        (cmd,) = reply["choices"][0]["message"]["tool_calls"]
        with patch.object(
            relay,
            "docker_tool",
            return_value=dict(
                stdout="/app\n10001\nisolated\n", stderr="", returncode=0
            ),
        ) as tool:
            with self.assertRaises(ValueError):
                obj.shell("other")
            observed = obj.shell(json.loads(cmd["function"]["arguments"])["command"])
            tool.assert_called_once_with("fixed-cid", relay.PROBE, 30)
        with self.assertRaises(RuntimeError):
            obj.finish("done")
        data = request()
        data["messages"].append({"role": "tool", "content": observed})
        obj.chat(data)
        with self.assertRaises(RuntimeError):
            obj.chat(data)
        obj.finish("Control complete")
        self.assertEqual(
            json.loads((obj.dest / "outcome.json").read_bytes())["final"],
            "Control complete",
        )

    def test_rlm_action_contract_matches_the_local_transport(self):
        original = (
            "Preserve the fields\n"
            "- `llm_query(prompt)` - ~500K char capacity and images\n"
            "- `llm_query_batched(prompts)` - much faster\n"
            "Additional tools available:\n- `write_file(path, content)`"
        )
        adapted = guest.action_instructions(original)
        for stale in ("500K", "images", "much faster", "Additional tools"):
            self.assertNotIn(stale, adapted)
        for kept in (
            "Preserve the fields",
            "write_file(path, content)",
            "serialized",
            "never message recipients",
        ):
            self.assertIn(kept, adapted)
        for changed in (
            original + "\n" + original,
            original.replace("llm_query(", "ask("),
        ):
            with self.assertRaisesRegex(ValueError, "DSPy action signature"):
                guest.action_instructions(changed)

    def test_rlm_window_preserves_complete_entries_and_uses_json_serialization(self):
        class History:
            def __init__(self, sizes):
                self.messages = [object() for _ in sizes]
                self.sizes = sizes

            def model_dump(self, *, mode):
                if mode != "json":
                    raise ValueError(mode)
                return {"messages": [{"output": "é" * n} for n in self.sizes]}

        for sizes, retained in (
            ([100, 20], 2),
            ([40000], 1),
            ([100, 40000], 1),
            ([9000, 9000, 9000, 9000], 2),
        ):
            history = History(sizes)
            before = history.messages.copy()
            with patch.object(sys, "stderr", io.StringIO()) as log:
                guest.recent_history(history)
            self.assertEqual(history.messages, before[-retained:])
            self.assertEqual(bool(log.getvalue()), retained < len(before))

    def test_rlm_script_rejects_local_or_incomplete_exchange(self):
        obj = relay.Relay(self.agent("rlm"), "fixed-cid", "task")
        with self.assertRaises(ValueError):
            obj.chat(request())
        with patch.object(
            relay,
            "docker_tool",
            return_value=dict(stdout="0\nisolated\n", stderr="", returncode=0),
        ):
            obj.shell(relay.TREE)
            with self.assertRaises(ValueError):
                obj.shell(relay.TREE)
            with self.assertRaises(ValueError):
                obj.shell(relay.RLM_PROBE)
        with self.assertRaises(RuntimeError):
            obj.finish("done")

    def test_native_exit_needs_a_final_text_from_the_matching_stop(self):
        def event(kind, **part):
            return json.dumps(dict(type=kind, part=part)).encode() + b"\n"

        def end(lines, rc=0):
            with patch.object(sys, "stderr", SimpleNamespace(buffer=io.BytesIO())):
                return guest.cli_ending(lines, lambda: rc)

        text = event("text", messageID="last", text="done")
        stop = event("step_finish", messageID="last", reason="stop")
        prior = event("text", messageID="prior", text="starting")
        self.assertEqual(end([prior, text, stop]), "done")
        self.assertFalse(end([prior, stop]))
        for events, rc in [
            ([text], 0),
            ([text, stop], 1),
            ([text, event("error"), stop], 0),
            ([text, event("step_finish", messageID="last", reason="length")], 0),
        ]:
            with self.assertRaises(RuntimeError):
                end(events, rc)

    def test_rlm_control_counts_batched_children_even_in_reverse_order(self):
        agent = self.agent("rlm")
        agent.request_limit = 3
        obj = relay.Relay(agent, "fixed-cid", "task")
        data = request() | {"tools": []}
        with patch.object(
            relay,
            "docker_tool",
            return_value=dict(
                stdout="/app\n10001\nisolated\n", stderr="", returncode=0
            ),
        ):
            obj.shell(relay.TREE)
            obj.chat(data)
            obj.shell(relay.RLM_PROBE)
        with self.assertRaises(RuntimeError):
            obj.finish("Control complete")
        for word in ("two", "one"):
            reply = obj.chat(data | {"messages": [{"role": "user", "content": word}]})
            self.assertEqual(reply["choices"][0]["message"]["content"], word)
        obj.finish("Control complete")
        self.assertEqual(obj.calls, 3)

    def test_observatory_filters_controls_and_shows_distinct_runners(self):
        for client in profile.CLIENTS:
            for control in (True, False):
                path = self.root / "trials" / (client + ("-control" if control else ""))
                (path / "agent").mkdir(parents=True)
                kwargs = dict(
                    client=client,
                    control=control,
                    task_key="task",
                    budget_seconds=900,
                    request_limit=256,
                    tool_limit=256,
                    context_capacity_tokens=32768,
                    seed=12,
                )
                (path / "config.json").write_text(
                    json.dumps(
                        {
                            "agent": {
                                "import_path": "harbor_clients:Client",
                                "model_name": "local",
                                "kwargs": kwargs,
                            }
                        }
                    )
                )
                (path / "agent/trajectory.json").write_text(
                    json.dumps(
                        {"steps": [{"step_id": 1, "source": "user", "message": "go"}]}
                    )
                )
        catalog = HarborCatalog([self.root])
        rows = catalog.run("panel")["trials"]
        self.assertEqual(
            sorted(row["runner"] for row in rows),
            ["DSPy RLM (Lab)", "OpenCode 1 (Lab)", "OpenCode 2 (Lab)"],
        )
        self.assertEqual(rows[0]["configuration"]["step_limit"], 256)
        self.assertEqual(
            catalog.trace("panel", "oc2")["events"][0]["step"]["message"], "go"
        )
        directory = self.root / "trials/rlm/agent/rlm"
        directory.mkdir()
        (directory / "outcome.json").write_text(json.dumps({"final": "answer"}))
        for marker, solution, expected in (
            ("extract_fallback", "answer", "extracted"),
            ("entry", "answer", "submitted"),
            ("entry", "different", None),
            ("unknown", "answer", None),
        ):
            entry = {"repl_entry": {"__dspy_repl__": marker}, "solution": solution}
            prediction = {"history": {"messages": [entry]}}
            (directory / "client.log").write_text(
                "POST\n" + json.dumps(prediction) + "\n"
            )
            summary = catalog.trace("panel", "rlm")["summary"]
            self.assertEqual(summary["rlm_ending"], expected)
        (directory / "client.log").write_text("truncated")
        self.assertIsNone(catalog.trace("panel", "rlm")["summary"]["rlm_ending"])
        (directory / "outcome.json").unlink()
        (directory / "request-014.json").write_text("{}")
        (directory / "response-014.bin").write_text(
            json.dumps({"error": {"message": "invalid model output"}})
        )
        error = dict(
            exception_type="RuntimeError",
            exception_message="Client model response rejected (500)",
        )
        (directory.parent.parent / "result.json").write_text(
            json.dumps(
                {
                    "exception_info": error,
                    "verifier_result": {"rewards": {"reward": 0}},
                    "reward_valid": True,
                }
            )
        )
        self.assertIn("request-014 failed", catalog.trace("panel", "rlm")["trace_note"])
        row = next(t for t in catalog.run("panel")["trials"] if t["name"] == "rlm")
        self.assertIn("HTTP 500", row["state"])
        self.assertEqual(row["reward"], 0)
        error["exception_message"] = "Client model response rejected (400)"
        (directory.parent.parent / "result.json").write_text(
            json.dumps({"exception_info": error})
        )

        def stop():
            return next(t for t in catalog.run("panel")["trials"] if t["name"] == "rlm")["stop_kind"]

        self.assertEqual(stop(), "error")
        (directory / "response-014.bin").write_text(
            json.dumps({"error": {"type": "exceed_context_size_error", "message": "too long"}})
        )
        self.assertEqual(stop(), "limit")
        (directory / "request-015.json").write_text("{}")
        self.assertEqual(stop(), "error")
        self.assertIsNone(catalog.trace("panel", "rlm")["trace_note"])
