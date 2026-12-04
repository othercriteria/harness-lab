import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.observatory.harbor import HarborCatalog


class HarborObservatoryTests(unittest.TestCase):
    def test_terminus_visible_before_result_and_pages_native_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "panel"
            trial = source / "trials/inkling-terminus"
            agent = trial / "agent"
            agent.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "task": {"path": "prepared/overfull-hbox"},
                        "agent": {
                            "name": "terminus-2",
                            "model_name": "openai/inkling",
                            "kwargs": {"llm_call_kwargs": {"seed": 42}},
                        },
                    }
                )
            )
            catalog = HarborCatalog([source])
            (row,) = catalog.run("panel")["trials"]
            self.assertEqual(
                (row["runner"], row["task"], row["seed"]),
                ("Terminus-2", "overfull-hbox", 42),
            )
            self.assertIsNone(row["reward"])
            path = agent / "trajectory.json"
            path.write_text('{"steps":')
            self.assertEqual(catalog.trace("panel", trial.name)["events"], [])
            steps = [
                {"source": "agent", "message": str(i), "observation": {"results": []}}
                for i in range(82)
            ]
            path.write_text(json.dumps({"steps": steps}))
            latest = catalog.trace("panel", trial.name)
            self.assertEqual(latest["event_window"]["total_events"], 82)
            self.assertEqual(latest["events"][0]["step"], steps[2])
            self.assertEqual(
                catalog.trace("panel", trial.name, 0)["events"][-1]["step"], steps[79]
            )
            path.unlink()
            path.symlink_to(Path(tmp) / "outside.json")
            with self.assertRaises(ValueError):
                catalog.trace("panel", trial.name)

    def test_live_trace_then_interrupted_attempt_with_zero_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "smoke"
            trial = source / "trials/run-a"
            worker = trial / "agent/worker"
            worker.mkdir(parents=True)
            agent = {
                "import_path": "harbor_worker:Worker",
                "kwargs": {"control": False, "task_key": "task"},
                "model_name": "qwen",
            }
            (trial / "config.json").write_text(json.dumps({"agent": agent}))
            data = HarborCatalog([source])
            (worker / "tool-001.request.json").write_text(
                json.dumps(
                    {
                        "mode": "execute",
                        "interface": {"tool": "run_checks", "arguments": {"cwd": "."}},
                        "arguments": {"command": "true"},
                    }
                )
            )
            (worker / "request-001.request.json").write_text('{"messages":[]}')
            row = data.runs()["runs"][0]["trials"][0]
            self.assertEqual(row["model"], "qwen")
            self.assertIsNone(row["reward"])
            self.assertTrue(row["has_trace"])
            events = data.trace("smoke", "run-a")["events"]
            self.assertEqual(
                next(e for e in events if e["kind"] == "tool")["tool_name"],
                "run_checks",
            )
            self.assertEqual(
                next(e for e in events if e["kind"] == "model")["state"],
                "awaiting response",
            )
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "started_at": "2026-11-23T15:00:00Z",
                        "finished_at": "2026-11-23T15:01:00Z",
                        "reward_valid": True,
                        "verifier_result": {"rewards": {"reward": 0}},
                        "exception_info": {
                            "exception_type": "AgentTimeoutError",
                            "exception_message": "timed out",
                        },
                    }
                )
            )
            row = data.run("smoke")["trials"][0]
            self.assertEqual(
                (row["state"], row["reward"], row["outcome"]),
                ("stopped with error", 0, None),
            )
            trace = data.trace("smoke", "run-a")
            self.assertEqual(trace["cost_breakdown"]["task_seconds"], 60)
            self.assertEqual(trace["cost_breakdown"]["status"], "recorded Harbor trial")
            self.assertEqual(
                next(e for e in trace["events"] if e["kind"] == "model")["state"],
                "attempt deadline reached",
            )
            saved = json.loads((trial / "result.json").read_text())
            saved.update(verifier_result=None, reward_valid=False)
            saved["exception_info"]["exception_type"] = "VerifierTimeoutError"
            (trial / "result.json").write_text(json.dumps(saved))
            row = data.run("smoke")["trials"][0]
            self.assertEqual(
                (row["state"], row["reward"], row["whole_trial_seconds"]),
                ("stopped with error", None, 60),
            )
            trace = data.trace("smoke", "run-a")
            self.assertIsNone(trace["summary"]["agent_error"])
            self.assertEqual(
                trace["summary"]["trial_error"]["type"], "VerifierTimeoutError"
            )
            self.assertEqual(
                next(e for e in trace["events"] if e["kind"] == "model")["state"],
                "attempt ended / response unavailable",
            )
            with self.assertRaises(ValueError):
                data.artifact("smoke", "run-a", "../../result.json")
            agent["kwargs"]["control"] = True
            (trial / "config.json").write_text(json.dumps({"agent": agent}))
            self.assertEqual(data.run("smoke")["trials"], [])
            with self.assertRaises(ValueError):
                data.trace("smoke", "run-a")
