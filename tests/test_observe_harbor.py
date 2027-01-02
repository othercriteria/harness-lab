import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.observatory.harbor import HarborCatalog, HarborSource, pytest_cases

MIXED_REPORT = """================ test session starts ================
collected 3 items
============== short test summary info ==============
PASSED test_group.py::test_group[0]
PASSED test_group.py::test_group[2]
FAILED test_group.py::test_group[1] - AssertionError
============ 1 failed, 2 passed in 0.03s =============
"""


class HarborObservatoryTests(unittest.TestCase):
    def test_mini_native_trace_configuration_and_incomplete_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "panel"
            for name, control in [("graded", False), ("control", True)]:
                trial = root / "trials" / name
                (trial / "agent/mini").mkdir(parents=True)
                config = {
                    "agent": {
                        "import_path": "harbor_mini:ExternalMini",
                        "model_name": "glimmer",
                        "kwargs": {
                            "control": control,
                            "worker_profile": "glimmer-high",
                            "task_key": "task",
                            "budget_seconds": 900,
                            "seed": 12,
                        },
                    }
                }
                (trial / "config.json").write_text(json.dumps(config))
            trial = root / "trials/graded"
            (trial / "agent/trajectory.json").write_text(
                json.dumps(
                    {"steps": [{"step_id": 1, "source": "agent", "message": "check"}]}
                )
            )
            (trial / "agent/mini/outcome.json").write_text(
                '{"exit_status":"LimitsExceeded"}'
            )
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "reward_valid": True,
                        "verifier_result": {"rewards": {"reward": 1}},
                        "exception_info": {
                            "exception_type": "RuntimeError",
                            "exception_message": "mini stopped without submitting: LimitsExceeded",
                        },
                    }
                )
            )
            catalog = HarborCatalog([root])
            (row,) = catalog.run("panel")["trials"]
            self.assertEqual(row["runner"], "mini-SWE-agent (Lab)")
            self.assertEqual(row["configuration"]["profile"], "glimmer-high")
            self.assertEqual(row["configuration"]["context_capacity_tokens"], 32768)
            self.assertNotIn("pi_bash_preview", row["configuration"])
            self.assertEqual(row["reward"], 1)
            self.assertEqual(row["stop_kind"], "limit")
            self.assertEqual(row["outcome"], "LimitsExceeded")
            trace = catalog.trace("panel", "graded")
            self.assertEqual(trace["events"][0]["step"]["message"], "check")
            self.assertIsNone(row["configuration"]["mini_version"])
            (trial / "agent/mini/settings.json").write_text(json.dumps({
                "version": "3.1.0", "context": {"context_class": "compact"},
                "context_window": 16384,
            }))
            (updated,) = catalog.run("panel")["trials"]
            self.assertEqual(updated["configuration"]["mini_version"], "3.1.0")
            self.assertEqual(updated["configuration"]["mini_context"], "compact")
            self.assertEqual(updated["configuration"]["context_capacity_tokens"], 16384)

    def test_context_pressure_requires_a_full_window_of_measured_length_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = HarborSource(Path(tmp))
            trial = source.root / "case"
            root = trial / "agent/worker"
            root.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_worker:Worker",
                            "model_name": "example",
                            "kwargs": {"task_key": "case", "control": False},
                        }
                    }
                )
            )
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "reward_valid": True,
                        "verifier_result": {"rewards": {"reward": 0}},
                        "exception_info": {
                            "exception_type": "RuntimeError",
                            "exception_message": "Worker stopped: RepeatedFormatError",
                        },
                    }
                )
            )
            outcome = {"exit_status": "RepeatedFormatError", "calls": 122}
            (root / "outcome.json").write_text(json.dumps(outcome))
            (root / "effective-config.json").write_text(
                '{"agent":{"max_consecutive_format_errors":3}}'
            )
            for n, cap in enumerate((395, 344, 293), 120):
                context = {
                    "capacity_tokens": 32768,
                    "safety_tokens": 256,
                    "input_tokens_after": 32512 - cap,
                    "requested_completion_tokens": 29528,
                    "available_completion_tokens": cap,
                    "effective_completion_tokens": cap,
                }
                (root / f"context-{n}.json").write_text(json.dumps(context))
                (root / f"request-{n}.request.json").write_text(
                    json.dumps({"max_tokens": cap, "messages": []})
                )
                response = {
                    "choices": [{"finish_reason": "length", "message": {}}],
                    "usage": {"completion_tokens": cap, "prompt_tokens": 32512 - cap},
                }
                (root / f"request-{n}.response.bin").write_text(json.dumps(response))

            row = source.run("panel")["trials"][0]
            self.assertEqual(row["stop_kind"], "limit")
            self.assertEqual(row["state"], "reply context caps 395 → 344 → 293")
            self.assertEqual(row["outcome"], "RepeatedFormatError")
            self.assertEqual((row["reward_status"], row["reward"]), ("valid", 0))
            events = source.trace("panel", "case")["events"]
            self.assertEqual(
                [e["limit"] for e in events if e.get("context_limited_reply")],
                [395, 344, 293],
            )

            def stop():
                return source.trial_stop(root, "Worker", None, outcome)

            for n in (120, 121, 122):
                path = root / f"context-{n}.json"
                cap = json.loads(path.read_bytes())
                path.write_text(json.dumps(cap | {"reset_bypassed": "minimum remaining time"}))
                if n < 122:
                    self.assertEqual(stop(), ("limit", row["state"]))
            self.assertEqual(stop(), ("limit", row["state"] + " · reset skipped (below time floor)"))
            path.write_text(json.dumps(cap | {"reset_bypassed": ["untrusted"]}))
            self.assertEqual(stop(), ("limit", row["state"]))
            path.write_text(json.dumps(cap))

            # A smaller total, checkpoint or per-call allowance can bind or tie.
            generic_length = ("harness", "repeated reply length stops")
            for override in (
                {"requested_completion_tokens": 293},
                {"requested_completion_tokens": 200},
                {"safety_tokens": 0},
                {"input_tokens_after": True},
                {},
            ):
                report = context | override if override else {}
                (root / "context-122.json").write_text(json.dumps(report))
                self.assertEqual(stop(), generic_length)
            (root / "context-122.json").write_text(json.dumps(context))
            response["usage"]["completion_tokens"] -= 1
            (root / "request-122.response.bin").write_text(json.dumps(response))
            self.assertEqual(stop(), generic_length)
            fallback = ("harness", "format retries exhausted")
            for n in (121, 120, 122):
                (root / f"request-{n}.response.bin").write_text(
                    '{"choices":[{"finish_reason":"tool_calls","message":{"tool_calls":[]}}]}'
                )
                self.assertEqual(stop(), fallback)
            for n in (121, 120, 122):
                (root / f"request-{n}.response.bin").unlink()
                self.assertEqual(stop(), fallback)
                (root / f"request-{n}.repetition.json").write_text(
                    '{"event":"reasoning_repetition_interrupted"}'
                )
            self.assertEqual(
                stop(), ("harness", "reasoning loop interruptions exhausted retries")
            )

    def test_parameterized_cases_stay_separate_from_grouped_entries_and_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = HarborSource(Path(tmp))
            trial = source.root / "trial"
            verifier = trial / "verifier"
            verifier.mkdir(parents=True)
            (trial / "result.json").write_text(
                '{"verifier_result":{"rewards":{"reward":0}},"reward_valid":false}'
            )
            ctrf = {"tests": 1, "passed": 0, "failed": 1}
            (verifier / "ctrf.json").write_text(
                json.dumps({"results": {"summary": ctrf}})
            )
            (verifier / "test-stdout.txt").write_text(MIXED_REPORT)
            for root in (trial / "agent", trial / "agent/worker"):
                summary = source.trace_summary(root)
                self.assertEqual(summary["ctrf_summary"], ctrf)
                self.assertNotIn("upstream_checks", summary)
                self.assertEqual(
                    summary["pytest_cases"],
                    {"passed": 2, "failed": 1, "total": 3, "deselected": 0},
                )
                self.assertEqual(summary["upstream_reward"], 0)
                self.assertFalse(summary["reward_valid"])
                with patch.object(source, "text", wraps=source.text) as reader:
                    source.trace_summary(root, include_evidence=False)
                    self.assertFalse(
                        any(c.args[0].parent == verifier for c in reader.call_args_list)
                    )

    def test_verifier_crash_is_separate_from_agent_timeout_and_zero_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            source = HarborSource(trial)
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "exception_info": {"exception_type": "AgentTimeoutError"},
                        "verifier_result": {"rewards": {"reward": 0}},
                        "reward_valid": True,
                    }
                )
            )
            log = trial / "verifier/test-stdout.txt"
            log.parent.mkdir()
            diagnostic = (
                "/tests/test.sh: line 10:    58 Segmentation fault      (core dumped) "
                "python -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n"
            )
            log.write_text("collected 27 items\n" + diagnostic)
            summary = source.trace_summary(trial / "agent/worker")
            self.assertEqual(summary["pytest_crash"], "Segmentation fault")
            self.assertIsNone(summary["pytest_cases"])
            self.assertEqual(summary["upstream_reward"], 0)
            self.assertTrue(summary["reward_valid"])
            self.assertEqual(summary["agent_error"]["type"], "AgentTimeoutError")
            for text in (
                "Fatal Python error: Segmentation fault",
                diagnostic.replace("python -m pytest", "python helper.py"),
                diagnostic + MIXED_REPORT,
                "x" * 262144 + "\n" + diagnostic,
            ):
                log.write_text(text)
                self.assertIsNone(source.trace_summary(trial / "agent")["pytest_crash"])

    def test_independent_missing_partial_or_oversize_verifier_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = HarborSource(root)
            verifier = root / "verifier"
            verifier.mkdir()
            (root / "result.json").write_text('{"reward_valid":true}')
            log = verifier / "test-stdout.txt"
            report = verifier / "ctrf.json"
            report.write_text('{"results":{"summary":{"tests":9}}}')
            summary = source.trace_summary(root / "agent")
            self.assertEqual(summary["ctrf_summary"], {"tests": 9})
            self.assertIsNone(summary["pytest_cases"])
            log.write_text(MIXED_REPORT + " " * 262144)
            self.assertIsNone(source.trace_summary(root / "agent")["pytest_cases"])
            log.write_text(MIXED_REPORT)
            for bad in ("{", "[]", '{"results":null}', '{"results":{"summary":42}}'):
                report.write_text(bad)
                summary = source.trace_summary(root / "agent")
                self.assertIsNone(summary["ctrf_summary"])
                self.assertEqual(summary["pytest_cases"]["total"], 3)

    def test_pytest_uses_selected_cases_and_ignores_warning_counts(self):
        transcript = MIXED_REPORT.replace(
            "collected 3 items",
            "collecting ... collected 4 items / 1 deselected / 3 selected",
        ).replace(
            "2 passed in 0.03s",
            "2 passed, 1 deselected, 2 warnings in 78.30s (0:01:18)",
        )
        self.assertEqual(
            pytest_cases(transcript),
            {"passed": 2, "failed": 1, "total": 3, "deselected": 1},
        )
        for bad in (
            transcript.replace("4 items", "3 items"),
            transcript.replace("3 selected", "2 selected"),
            transcript.replace("1 failed", "1 passed"),
            transcript.replace("FAILED", "PASSED"),
            transcript.replace("1 deselected,", "2 deselected,"),
            transcript.replace("1 failed", "1 error"),
            transcript.split("FAILED")[0],
            transcript + transcript,
        ):
            self.assertIsNone(pytest_cases(bad))

    def test_search_nested_campaign_and_open_trace_by_id_or_legacy_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "harbor-flash-next"
            child = parent / "recovery"
            (parent / "trials").mkdir(parents=True)
            trial = child / "trials/first"
            (trial / "agent").mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {"name": "terminus-2", "model_name": "test"},
                        "task": {"name": "test"},
                    }
                )
            )
            catalog = HarborCatalog([child, parent])
            canonical = "harbor-flash-next/recovery"
            rows = catalog.runs(query="FLASH-NEXT")
            self.assertEqual(
                [r["name"] for r in rows["runs"]], [canonical, parent.name]
            )
            self.assertEqual(rows["newest"], canonical)
            self.assertEqual(catalog.run("recovery")["name"], canonical)
            self.assertEqual(
                catalog.trace(canonical, "first"), catalog.trace("recovery", "first")
            )
            with self.assertRaises(KeyError):
                catalog.run("../recovery")

    def test_duplicate_leaf_names_are_order_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / n / "same" / "recovery" for n in ("a", "b")]
            for root in roots:
                (root / "trials").mkdir(parents=True)
            for order in (roots, reversed(roots)):
                catalog = HarborCatalog(order)
                self.assertEqual(
                    set(catalog.sources), {"a/same/recovery", "b/same/recovery"}
                )
                with self.assertRaises(KeyError):
                    catalog.run("recovery")

    def test_warmup_visible_before_trial_start_and_separate_from_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "panel"
            trial = root / "trials/first"
            trial.mkdir(parents=True)
            warm = root / "warm/first"
            warm.mkdir(parents=True)
            (trial / "lock.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_worker:Worker",
                            "model_name": "test",
                            "kwargs": {"control": False, "task_key": "task", "seed": 8},
                        }
                    }
                )
            )
            catalog = HarborCatalog([root])

            def first():
                return catalog.run("panel")["trials"][0]

            self.assertFalse(first()["has_trace"])
            (warm / "warmup.request.json").write_text("{}")
            row = first()
            self.assertEqual(
                row["state"], "prefix warmup requested · completion unrecorded"
            )
            self.assertEqual(row["prefix_warmup"], {"state": "requested"})
            receipt = {
                "usage": {"prompt_tokens": 80, "completion_tokens": 1},
                "seconds": 8,
            }
            (warm / "warmup.json").write_text(json.dumps(receipt))
            self.assertEqual(
                first()["state"], "prefix warmup complete · awaiting trial start"
            )
            self.assertEqual(first()["prefix_warmup"]["prompt_tokens"], 80)
            (trial / "config.json").write_bytes((trial / "lock.json").read_bytes())
            self.assertEqual(first()["state"], "result pending")
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "reward_valid": True,
                        "verifier_result": {"rewards": {"reward": 1}},
                    }
                )
            )
            self.assertEqual(first()["state"], "upstream reward 1")
            self.assertEqual(first()["prefix_warmup"]["seconds"], 8)
            self.assertIsNone(first()["configuration"]["sampling"])
            sampling = {
                "policy": "temperature-only-v1",
                "registered": {"top_k": 20},
                "warmup": {"requested": {"temperature": 0.6}, "inherited": {"top_k": 50}},
            }
            (trial / "sampling.json").write_text(json.dumps(sampling))
            self.assertEqual(first()["configuration"]["sampling"], sampling)

    def test_controlled_worker_stops_and_separate_infrastructure_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = HarborSource(root)
            for status, reason, expected in (
                (
                    "LimitsExceeded",
                    "Model request limit reached (128/128)",
                    "model request limit reached (128/128)",
                ),
                ("LimitsExceeded", None, "Worker limit reached"),
                (
                    "BudgetExceeded",
                    "No context headroom after observation policy",
                    "context limit reached",
                ),
                (
                    "BudgetExceeded",
                    "Tool-call budget exhausted",
                    "tool-call limit reached",
                ),
                (
                    "BudgetExceeded",
                    "Completion-token budget exhausted",
                    "generated-token limit reached",
                ),
                (
                    "BudgetExceeded",
                    "Whole-stage wall deadline expired",
                    "agent deadline reached",
                ),
                ("RepeatedFormatError", None, "format retries exhausted"),
            ):
                with self.subTest(reason=reason, status=status):
                    outcome = {"exit_status": status, "reason": reason}
                    wrapper = {
                        "type": "RuntimeError",
                        "message": f"Worker stopped: {reason or status}",
                    }
                    kind = "harness" if status == "RepeatedFormatError" else "limit"
                    self.assertEqual(
                        source.trial_stop(root, "Worker", wrapper, outcome),
                        (kind, expected),
                    )
            self.assertEqual(
                source.trial_stop(
                    root,
                    "Worker",
                    {
                        "type": "RuntimeError",
                        "message": "Worker stopped: Completion-token budget exhausted",
                    },
                    {},
                ),
                ("limit", "generated-token limit reached"),
            )
            other = {"type": "RuntimeError", "message": "verifier container failed"}
            self.assertEqual(
                source.trial_stop(root, "Worker", other, outcome),
                ("error", "trial error"),
            )

    def test_pi_length_stop_requires_a_terminal_agent_record_and_matching_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = HarborSource(root)
            error = {
                "type": "RuntimeError",
                "message": "pi exited 1; see agent/pi-runner.log",
            }

            def observed():
                return source.trial_stop(root, "pi", error, {})

            trace = root / "trajectory.json"
            last = {"source": "agent", "extra": {"stop_reason": "length"}}
            trace.write_text(json.dumps({"steps": [last]}))
            self.assertEqual(observed(), ("error", "trial error"))
            (root / "pi-runner.log").write_text(
                "RuntimeError: pi stopped without a clean final assistant message\n"
            )
            self.assertEqual(observed(), ("limit", "response length limit reached"))
            summary = {"source": "agent", "extra": {"pi_event_type": "compaction"},
                       "message": "x" * 270000}
            trace.write_text(json.dumps({"steps": [last, summary]}))
            self.assertEqual(observed(), ("limit", "response length limit reached"))
            trace.write_text(json.dumps({"steps": [last, {"source": "system"}]}))
            self.assertEqual(observed(), ("harness", "pi final response incomplete"))

    def test_pi_backend_context_rejection_needs_the_last_request_and_exact_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = HarborSource(root)
            (root / "pi").mkdir()
            (root / "pi-runner.log").write_text(
                "RuntimeError: pi stopped without a clean final assistant message\n"
            )
            step = {"source": "agent", "extra": {"stop_reason": "error"}}
            (root / "trajectory.json").write_text(json.dumps({"steps": [step]}))
            (root / "pi/request-007.json").write_text("{}")
            receipt = root / "pi/request-007.http-error.json"
            error = dict(type="exceed_context_size_error", n_prompt_tokens=33273, n_ctx=32768)
            fallback = ("harness", "pi final response incomplete")
            for bad in ["broken", None, error | {"type": "other"}, error | {"n_ctx": True},
                        error | {"n_prompt_tokens": 10}]:
                receipt.write_text(json.dumps(dict(status=400, body=json.dumps({"error": bad}))))
                self.assertEqual(source.pi_stop(root), fallback)
            receipt.write_text(json.dumps(dict(status=400, body=json.dumps({"error": error}))))
            self.assertEqual(source.pi_stop(root),
                             ("limit", "prompt exceeds context window (33,273 > 32,768 tokens)"))
            (root / "pi/request-008.json").write_text("{}")
            self.assertEqual(source.pi_stop(root), fallback)

    def test_pi_reopen_matches_receipt_across_trajectory_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent = root / "agent"
            (agent / "pi").mkdir(parents=True)
            source = HarborSource(root)
            path = agent / "trajectory.json"
            receipt = agent / "pi/continuation.json"
            cutoff = dict(source="agent", message="", extra={"stop_reason": "length"})
            compact = dict(source="agent", extra={"pi_event_type": "compaction"})
            prompt = dict(source="user", message="Continue.")
            reply = dict(source="agent", message="done", extra={"stop_reason": "stop"})
            steps = [reply] * 79 + [cutoff, compact, prompt, cutoff, compact, reply]
            path.write_text(json.dumps({"steps": steps}))
            record = dict(trigger="empty_length_stop", prior_calls=81, max_calls=128,
                          seconds_remaining=21.5, prompt="Continue.")
            for invalid in [None, {}, record | {"prompt": "other"}, record | {"max_calls": 81},
                            record | {"seconds_remaining": False}, record | {"trigger": "other"}]:
                receipt.write_text(json.dumps(invalid))
                self.assertNotIn("pi_continuation", source.native_trace(agent, None, "pi")["summary"])
            receipt.write_text(json.dumps(record))
            live = source.native_trace(agent, 0, "pi")
            self.assertEqual(live["events"][-1]["pi_kind"], "length")
            self.assertNotIn("pi_ending", live["summary"])
            (root / "result.json").write_text(json.dumps({"reward_valid": False}))
            trace = source.native_trace(agent, 80, "pi")
            self.assertEqual([e["pi_kind"] for e in trace["events"]],
                             ["compaction", "reopen", "length", "compaction", "answer"])
            self.assertEqual(trace["summary"]["pi_continuation"], {
                "cutoff_step": 80, "prompt_step": 82, "calls_left": 47, "seconds_left": 21.5})
            self.assertEqual(trace["summary"]["pi_ending"]["step"], 85)
            for bad in [[reply, prompt], [cutoff, prompt, cutoff, prompt], [cutoff, compact]]:
                path.write_text(json.dumps({"steps": bad}))
                self.assertNotIn("pi_continuation", source.native_trace(agent, None, "pi")["summary"])

    def test_pi_ending_uses_full_trace_without_changing_steps_or_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent = root / "agent"
            agent.mkdir()
            source = HarborSource(root)
            path = agent / "trajectory.json"
            reply = dict(source="agent", message="done", extra={"stop_reason": "stop"})
            compact = dict(source="agent", message="summary", extra={"pi_event_type": "compaction"},
                           metrics={"completion_tokens": 10})
            steps = [compact] * 79 + [reply, compact, compact]
            path.write_text(json.dumps(dict(steps=steps, final_metrics={"total_completion_tokens": 900})))
            live = source.native_trace(agent, None, "pi")
            self.assertNotIn("pi_ending", live["summary"])
            self.assertEqual(live["events"][-1]["pi_kind"], "compaction")
            (root / "result.json").write_text(json.dumps({"reward_valid": False}))
            for offset in (0, 80, None):
                trace = source.native_trace(agent, offset, "pi")
                self.assertEqual(trace["summary"]["pi_ending"], {
                    "kind": "answer", "step": 80, "trailing_compactions": 2,
                    "trailing_output_tokens": 20, "total_output_tokens": 900})
                self.assertFalse(trace["summary"]["reward_valid"])
                for event in trace["events"]:
                    answer = event["id"] == "step-80"
                    self.assertEqual(event["pi_kind"], "answer" if answer else "compaction")
                    self.assertEqual(event["step"], reply if answer else compact)
            for last in (reply | {"tool_calls": [{}]}, reply | {"message": " "},
                         reply | {"is_copied_context": True}, {"source": "user"},
                         reply | {"extra": {"pi_event_type": "branch_summary"}}, compact):
                path.write_text(json.dumps(dict(steps=[last, compact])))
                trace = source.native_trace(agent, None, "pi")
                self.assertNotIn("pi_ending", trace["summary"])
            path.write_text(json.dumps(dict(steps=[
                dict(source="agent", extra={"stop_reason": "length"}), compact,
                compact | {"metrics": None}])))
            trace = source.native_trace(agent, None, "pi")
            self.assertIsNone(trace["summary"]["pi_ending"]["trailing_output_tokens"])
            self.assertEqual(trace["events"][0]["pi_kind"], "length")

    def test_campaign_selector_counts_rewards_errors_and_unscored_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "mixed"
            trials = source / "trials"
            trials.mkdir(parents=True)
            catalog = HarborCatalog([source])
            self.assertEqual(catalog.run("mixed")["state"], "No observed attempts")
            for name, reward, valid in (
                ("one", 1, True),
                ("zero-error", 0, True),
                ("partial", 0.5, True),
                ("invalid", 1, False),
                ("old", 1, None),
                ("missing", None, None),
                ("live", None, None),
            ):
                trial = trials / name
                trial.mkdir()
                (trial / "config.json").write_text(
                    json.dumps(
                        {
                            "task": {"name": "test"},
                            "agent": {"name": "terminus-2", "model_name": "test"},
                        }
                    )
                )
                if name == "live":
                    continue
                result = {"finished_at": "2026-12-04T12:00:00Z"}
                if valid is not None:
                    result["reward_valid"] = valid
                if reward is not None:
                    result["verifier_result"] = {"rewards": {"reward": reward}}
                if name == "zero-error":
                    result["exception_info"] = {"exception_type": "AgentTimeoutError"}
                (trial / "result.json").write_text(json.dumps(result))
            expected = (
                "7 attempts · 1 with reward 1 · 1 with reward 0.5 · 1 with reward 0"
                " · 1 awaiting result · 1 with invalid reward · 1 without reward"
                " · 1 with unconfirmed reward · 1 limit stop"
            )
            self.assertEqual(catalog.runs()["runs"][0]["state"], expected)
            self.assertEqual(catalog.run("mixed")["state"], expected)
            self.assertIn(
                "No Terminus-2 trajectory steps were recorded",
                catalog.trace("mixed", "missing")["trace_note"],
            )

    def test_recovery_adapter_visible_before_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "panel/trials/recovery"
            (path / "agent").mkdir(parents=True)
            adapter = "terminus_recovery:BoundedTerminus2"
            (path / "config.json").write_text(
                json.dumps(
                    {
                        "task": {"path": "prepared/cobol-modernization"},
                        "agent": {"import_path": adapter, "model_name": "openai/qwen"},
                    }
                )
            )
            catalog = HarborCatalog([path.parent.parent])
            (row,) = catalog.run("panel")["trials"]
            self.assertEqual(row["runner"], "Terminus-2")
            self.assertEqual(row["configuration"]["adapter"], adapter)
            self.assertEqual(
                catalog.sources["panel"].trial_stop(
                    path,
                    row["runner"],
                    {
                        "type": "OutputLengthExceededError",
                        "message": "second length limit",
                    },
                    {},
                ),
                ("limit", "second length limit"),
            )

    def test_harbor_model_labels_group_routes_and_keep_raw_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            panel = Path(tmp) / "panel"
            inkling = "inkling2-mini-iq4nl"
            qwen = "qwen38-27b-ranalayout-q4"
            cases = [
                (inkling, "Inkling 2 Mini · IQ4_NL"),
                ("openai/" + inkling, "Inkling 2 Mini · IQ4_NL"),
                ("openai/" + qwen, "Qwen3.8-27B · Q4_K_M · RANA layout"),
                ("openai/unknown", "openai/unknown"),
            ]
            for index, (route, _) in enumerate(cases):
                trial = panel / "trials" / str(index)
                (trial / "agent").mkdir(parents=True)
                (trial / "config.json").write_text(
                    json.dumps(
                        {
                            "agent": {"name": "terminus-2", "model_name": route},
                            "task": {"name": "sample"},
                        }
                    )
                )
            catalog = HarborCatalog([panel])
            run = catalog.run("panel")
            self.assertEqual(
                run["model"], ", ".join(sorted({label for _, label in cases}))
            )
            for row in run["trials"]:
                route, label = cases[int(row["name"])]
                self.assertEqual(row["model"], label)
                self.assertEqual(row["configuration"]["model"], route)
            self.assertEqual(catalog.runs()["runs"][0]["model"], run["model"])

    def test_pacing_adapter_visible_before_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "panel/trials/paced"
            (path / "agent").mkdir(parents=True)
            adapter = "terminus_pacing:PacedTerminus2"
            (path / "config.json").write_text(
                json.dumps(
                    {
                        "task": {"path": "prepared/large-scale-text-editing"},
                        "agent": {
                            "import_path": adapter,
                            "model_name": "openai/inkling",
                        },
                    }
                )
            )
            (row,) = HarborCatalog([path.parent.parent]).run("panel")["trials"]
            self.assertEqual(row["runner"], "Terminus-2")
            self.assertEqual(row["configuration"]["adapter"], adapter)
            self.assertEqual(row["task"], "large-scale-text-editing")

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

    def test_pi_windows_use_native_steps_and_report_its_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "grid"
            trial = root / "trials/pi-qwen"
            agent = trial / "agent"
            agent.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_pi:ExternalPi",
                            "model_name": "qwen",
                            "kwargs": {
                                "task_key": "polyglot-rust-c",
                                "seed": 19550,
                                "budget_seconds": 900,
                                "worker_profile": "qwen38-test",
                            },
                        }
                    }
                )
            )
            catalog = HarborCatalog([root])
            (row,) = catalog.run("grid")["trials"]
            self.assertEqual(
                (row["runner"], row["model"], row["task"]),
                ("pi", "qwen", "polyglot-rust-c"),
            )
            self.assertEqual(row["configuration"]["agent_wall_seconds"], 900)
            self.assertEqual(row["configuration"]["reasoning_budget_tokens"], 2048)
            config_path = trial / "config.json"
            config = json.loads(config_path.read_bytes())
            self.assertIsNone(row["configuration"]["pi_keep_recent_tokens"])
            self.assertFalse(row["configuration"]["pi_bash_preview"])
            variants = dict(
                pi_keep_recent_tokens=8192,
                pi_bash_preview=True,
                pi_skip_final_compaction=True,
                pi_continue_on_length=True,
                pi_image_hint=True,
            )
            config["agent"]["kwargs"].update(variants)
            for override in (0, 1024):
                with self.subTest(pi_reasoning_tokens=override):
                    config["agent"]["kwargs"].update(
                        worker_profile="inkling-test", pi_reasoning_tokens=override
                    )
                    config_path.write_text(json.dumps(config))
                    (updated,) = catalog.run("grid")["trials"]
                    for key, value in variants.items():
                        self.assertEqual(updated["configuration"][key], value)
                    self.assertEqual(
                        updated["configuration"]["reasoning_budget_tokens"], override
                    )
            self.assertEqual(row["agent_limit_seconds"], 900)
            self.assertIsNone(row["verifier_limit_seconds"])
            (trial / "timing.json").write_text(
                json.dumps({"agent_limit_seconds": 840, "verifier_limit_seconds": 120})
            )
            (recorded,) = catalog.run("grid")["trials"]
            self.assertEqual(
                (recorded["agent_limit_seconds"], recorded["verifier_limit_seconds"]),
                (840, 120),
            )
            self.assertIn(
                "pi trajectory", catalog.trace("grid", trial.name)["trace_note"]
            )
            (agent / "trajectory.json").write_text(
                json.dumps({"steps": [{"source": "agent", "message": "done"}]})
            )
            trace = catalog.trace("grid", trial.name)
            self.assertEqual(
                (trace["runner"], trace["events"][0]["step"]["message"]), ("pi", "done")
            )

    def test_cut_trace_loads_recorded_reasoning_only_through_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "cuts"
            trial = source / "trials/run-a"
            worker = trial / "agent/worker"
            worker.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_worker:Worker",
                            "kwargs": {"task_key": "t", "control": False},
                        }
                    }
                )
            )
            prefix = worker / "request-007"
            prefix.with_suffix(".request.json").write_text('{"messages":[]}')
            trace = "think 🧪\n\n<script>"
            position = len(trace.encode())
            prefix.with_suffix(".repetition.json").write_text(
                json.dumps(
                    {
                        "event": "reasoning_repetition_interrupted",
                        "detection": {"reasoning_position_bytes": position},
                    }
                )
            )

            def frame(delta):
                return (
                    "data: "
                    + json.dumps({"choices": [{"delta": delta}]}, ensure_ascii=False)
                    + "\r\n\r\n"
                )

            stream = prefix.with_suffix(".stream.sse")
            stream.write_text(
                frame({"role": "assistant"})
                + frame({"reasoning_content": "think 🧪"})
                + frame({"reasoning_content": "\n\n<script>unseen read-ahead"})
                + frame({"tool_calls": [{"function": {"arguments": "hidden"}}]})
            )
            catalog = HarborCatalog([source])
            event = catalog.trace("cuts", "run-a")["events"][0]
            self.assertTrue(event["interrupted_reasoning"])
            self.assertFalse(event["reasoning"])

            def read(identifier):
                return catalog.interrupted_reasoning("cuts", "run-a", identifier)

            self.assertEqual(read("request-007"), {"bytes": position, "text": trace})
            for identifier in (
                "../request-007",
                "missing/request-007",
                "tool-007",
                "request-001",
            ):
                with self.assertRaises(ValueError):
                    read(identifier)
            stream.write_text(
                frame({"reasoning_content": "short"}) + frame({"content": "visible"})
            )
            with self.assertRaises(ValueError):
                read("request-007")
            stream.unlink()
            stream.symlink_to(trial / "config.json")
            with self.assertRaises(ValueError):
                read("request-007")

    def test_maintainer_stop_keeps_partial_stream_and_independent_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "panel"
            trial = source / "trials/trial"
            worker = trial / "agent/worker"
            worker.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_worker:Worker",
                            "model_name": "test",
                            "kwargs": {"task_key": "t", "control": False},
                        }
                    }
                )
            )
            (worker / "request-001.request.json").write_text('{"messages":[]}')
            (worker / "request-001.stream.sse").write_bytes(
                b'data: {"choices":[{"index":0,"delta":{"reasoning_content":"partial"}}]}\n\n'
            )
            catalog = HarborCatalog([source])
            info = {"attempt": "a" * 32, "trial": "trial", "started_at": "start"}
            (worker / "maintainer.json").write_text(json.dumps(info))
            decision = info | {
                "by": "test",
                "reason": "no progress",
                "requested_at": "now",
            }
            request = worker / ("maintainer-request-" + "a" * 32 + ".json")
            request.write_text(json.dumps(decision | {"trial": "another-trial"}))
            self.assertIsNone(catalog.trace("panel", "trial")["stop_request"])
            request.write_text(json.dumps(decision))
            pending = catalog.trace("panel", "trial")
            self.assertEqual(pending["stop_request"], decision)
            self.assertEqual(pending["events"][0]["state"], "awaiting response")
            stop = {
                "unfinished_request": "request-001",
                "reason": "no progress",
                "accounting": {"basis": "full_reservation", "charge": 400},
            }
            (worker / "outcome.json").write_text(
                json.dumps(
                    {
                        "exit_status": "MaintainerStopped",
                        "reason": "Tool-call budget exhausted",
                        "maintainer_stop": stop,
                    }
                )
            )
            self.assertNotIn("stop_request", catalog.trace("panel", "trial"))
            row = catalog.run("panel")["trials"][0]
            self.assertIn("awaiting verifier", row["state"])
            self.assertEqual(row["stop_kind"], "maintainer")
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "reward_valid": True,
                        "verifier_result": {"rewards": {"reward": 1}},
                    }
                )
            )
            panel = catalog.run("panel")
            self.assertIn("1 Maintainer stop", panel["state"])
            self.assertEqual(panel["trials"][0]["reward"], 1)
            (trial / "artifacts").mkdir()
            (trial / "artifacts/manifest.json").write_text(
                json.dumps(
                    [
                        {"source": "/app/polyglot", "status": "failed"},
                        {"source": "/logs/artifacts", "status": "ok"},
                    ]
                )
            )
            trace = catalog.trace("panel", "trial")
            self.assertEqual(trace["summary"]["failed_exports"], ["/app/polyglot"])
            event = trace["events"][0]
            self.assertEqual(event["interrupted_reasoning"], "maintainer")
            self.assertEqual(
                event["request_end"]["cancellation_accounting"]["charge"], 400
            )
            self.assertEqual(
                catalog.interrupted_reasoning("panel", "trial", "request-001")["text"],
                "partial",
            )
            self.assertIsNone(event["usage"])
            (trial / "result.json").write_text(
                json.dumps(
                    {"exception_info": {"exception_type": "VerifierTimeoutError"}}
                )
            )
            self.assertEqual(
                catalog.run("panel")["trials"][0]["state"], "verifier deadline reached"
            )
            self.assertEqual(
                catalog.trace("panel", "trial")["summary"]["maintainer_stop"], stop
            )

    def test_deadline_archive_is_lazy_and_only_for_the_final_worker_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "panel"
            trial = source / "trials/trial"
            worker = trial / "agent/worker"
            worker.mkdir(parents=True)
            (trial / "config.json").write_text(
                json.dumps(
                    {
                        "agent": {
                            "import_path": "harbor_worker:Worker",
                            "model_name": "test",
                            "kwargs": {"task_key": "t", "control": False},
                        }
                    }
                )
            )
            body = b'data: {"choices":[{"index":0,"delta":{"reasoning_content":"archive"}}],"created":123}\n\ndata: {'
            for event in ("request-001", "request-002"):
                (worker / (event + ".request.json")).write_text('{"messages":[]}')
                (worker / (event + ".stream.sse")).write_bytes(body)
            catalog = HarborCatalog([source])

            def read(event="request-002"):
                return catalog.interrupted_reasoning("panel", "trial", event)

            def events():
                return catalog.trace("panel", "trial")["events"]

            self.assertFalse(any(e.get("interrupted_reasoning") for e in events()))
            with self.assertRaises(ValueError):
                read()
            end = "2026-12-05T13:54:06Z"
            (trial / "result.json").write_text(
                json.dumps(
                    {
                        "agent_execution": {"finished_at": end},
                        "exception_info": {"exception_type": "AgentTimeoutError"},
                    }
                )
            )
            original_open = Path.open

            def no_stream_io(path, *args, **kwargs):
                self.assertNotEqual(
                    path.suffix, ".sse", "Idle refresh opened a model stream"
                )
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", no_stream_io):
                catalog.runs()
                older, latest = events()
            self.assertFalse(older.get("interrupted_reasoning"))
            self.assertEqual(latest["interrupted_reasoning"], "deadline")
            self.assertIsNone(latest["usage"])
            self.assertFalse(latest["reasoning"])
            with self.assertRaises(ValueError):
                read("request-001")
            self.assertEqual(
                read(),
                {
                    "text": "archive",
                    "frames": 1,
                    "last_frame_created": 123,
                    "incomplete_tail": True,
                    "agent_finished_at": end,
                },
            )
            response = worker / "request-002.response.bin"
            response.write_text('{"choices":[{"message":{"content":"finished"}}]}')
            self.assertFalse(events()[-1].get("interrupted_reasoning"))
            with self.assertRaises(ValueError):
                read()
            response.unlink()
            stream = worker / "request-002.stream.sse"
            stream.unlink()
            stream.symlink_to(trial / "config.json")
            self.assertFalse(events()[-1].get("interrupted_reasoning"))
            with self.assertRaises(ValueError):
                read()

    def test_starter_status_at_each_turn_is_distinct_from_teardown(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "smoke"
            trial = source / "trials/run-a"
            worker = trial / "agent/worker"
            worker.mkdir(parents=True)
            agent = {
                "import_path": "harbor_worker:Worker",
                "kwargs": {"control": False, "task_key": "query-optimize", "starter_bash": "async"},
                "model_name": "inkling",
            }
            (trial / "config.json").write_text(json.dumps({"agent": agent}))

            def put(filename, value):
                (worker / filename).write_text(json.dumps(value))

            start = {"handle": "starter-1", "state": "running", "age_seconds": 0.01}
            end = {"handle": "starter-1", "state": "finished", "age_seconds": 3}
            put(
                "tool-001.request.json",
                {
                    "mode": "starter",
                    "name": "starter_bash",
                    "arguments": {"command": "echo first"},
                },
            )
            put(
                "tool-001.result.json",
                {"starter_job": start, "wall_seconds": 0.01, "output": ""},
            )
            put(
                "tool-002.request.json",
                {"mode": "execute", "arguments": {"command": "pwd"}},
            )
            put("tool-002.result.json", {"returncode": 0, "wall_seconds": 0.1})
            put("outcome.json", {"exit_status": "Submitted"})
            put("starter-terminal.json", {"job": end, "stdout": "unseen"})
            data = HarborCatalog([source])
            trace = data.trace("smoke", "run-a")
            events = {e["id"]: e for e in trace["events"]}
            self.assertEqual(events["tool-001"]["starter_job"], start)
            self.assertNotIn("starter_job", events["tool-002"])
            self.assertEqual(trace["summary"]["starter_terminal"], end)
            self.assertNotIn("unseen", json.dumps(trace))
            put("tool-002.starter.json", end)
            self.assertEqual(
                data.trace("smoke", "run-a")["events"][-1]["starter_job"], end
            )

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
                        "command_budget": {"requested_seconds": 120, "effective_seconds": 90},
                        "interface": {"tool": "run_checks", "arguments": {"cwd": "."}},
                        "arguments": {"command": "true"},
                    }
                )
            )
            cut = worker / "request-000.request.json"
            cut.write_text('{"messages":[]}')
            cut.with_name("request-000.repetition.json").write_text(
                json.dumps(
                    {
                        "event": "reasoning_repetition_interrupted",
                        "reserved_completion_tokens": 240,
                        "detection": {"copies": 6},
                        "executed_tool_calls": 0,
                    }
                )
            )
            recovered = next(
                e
                for e in data.trace("smoke", "run-a")["events"]
                if e["id"] == "request-000"
            )
            self.assertEqual(recovered["state"], "reasoning loop interrupted")
            self.assertEqual(
                recovered["request_end"]["reserved_completion_tokens"], 240
            )
            self.assertIsNone(recovered["usage"])
            receipt = cut.with_name("request-000.repetition.json")
            bounded = json.loads(receipt.read_bytes()) | {
                "request_completion_cap": 500,
                "cancellation_accounting": {"basis": "owned_metrics_upper_bound"},
            }
            receipt.write_text(json.dumps(bounded))
            event = next(
                e
                for e in data.trace("smoke", "run-a")["events"]
                if e["id"] == "request-000"
            )
            self.assertIn("upper bound", event["request_end"]["accounting"])
            self.assertEqual(event["request_end"]["request_completion_cap"], 500)
            self.assertIsNone(event["usage"])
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
            pending = next(e for e in events if e["kind"] == "tool")
            self.assertEqual(pending["command_budget"]["effective_seconds"], 90)
            self.assertIsNone(pending["result"])
            self.assertEqual(
                next(e for e in events if e["id"] == "request-001")["state"],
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
                ("agent deadline reached", 0, None),
            )
            trace = data.trace("smoke", "run-a")
            self.assertEqual(trace["cost_breakdown"]["task_seconds"], 60)
            self.assertEqual(trace["cost_breakdown"]["status"], "recorded Harbor trial")
            self.assertEqual(
                next(e for e in trace["events"] if e["id"] == "request-001")["state"],
                "attempt deadline reached",
            )
            saved = json.loads((trial / "result.json").read_text())
            saved.update(verifier_result=None, reward_valid=False)
            saved["exception_info"]["exception_type"] = "VerifierTimeoutError"
            (trial / "result.json").write_text(json.dumps(saved))
            row = data.run("smoke")["trials"][0]
            self.assertEqual(
                (row["state"], row["reward"], row["whole_trial_seconds"]),
                ("verifier deadline reached", None, 60),
            )
            trace = data.trace("smoke", "run-a")
            self.assertIsNone(trace["summary"]["agent_error"])
            self.assertEqual(
                trace["summary"]["trial_error"]["type"], "VerifierTimeoutError"
            )
            self.assertEqual(
                next(e for e in trace["events"] if e["id"] == "request-001")["state"],
                "attempt ended / response unavailable",
            )
            with self.assertRaises(ValueError):
                data.artifact("smoke", "run-a", "../../result.json")
            agent["kwargs"]["control"] = True
            (trial / "config.json").write_text(json.dumps({"agent": agent}))
            self.assertEqual(data.run("smoke")["trials"], [])
            with self.assertRaises(ValueError):
                data.trace("smoke", "run-a")


class AlternativeExports(unittest.TestCase):
    def test_group_is_bound_to_trial_and_absence_needs_the_engine_diagnostic(self):
        from harness_lab.observatory.exports import CLIMATE, export_review

        required, a, b = CLIMATE["paths"]
        result = dict(
            task_name=CLIMATE["task"],
            task_checksum=CLIMATE["checksum"],
            config={"artifacts": CLIMATE["paths"]},
        )

        def review(ok, unknown=(), contract=None):
            rows = [
                {"source": p, "status": "ok" if p in ok else "failed"}
                for p in CLIMATE["paths"]
            ]
            log = "\n".join(
                f"RuntimeError: Engine cp failed ('012345abcdef:{p}' -> '/tmp/out'): "
                f"Error response from daemon: Could not find the file {p} in container 012345abcdef"
                for p in CLIMATE["paths"]
                if p not in ok and p not in unknown
            )
            before = json.dumps(rows)
            report = export_review(result, rows, contract, log)
            self.assertEqual(json.dumps(rows), before)
            return report

        for supplied in ([a], [b], [a, b], []):
            report = review([required, *supplied])
            group = report["export_choice"]
            self.assertEqual(group["received"], supplied)
            self.assertEqual(group["state"], "satisfied" if supplied else "missing")
            self.assertEqual(
                group["absent_alternatives"],
                [p for p in (a, b) if p not in supplied and supplied],
            )
            self.assertFalse(report["failed_exports"])
        self.assertEqual(review([a])["export_choice"]["missing_required"], [required])
        for supplied in ([a], []):
            report = review([required, *supplied], [b])
            self.assertEqual(report["failed_exports"], [b])
            self.assertEqual(report["export_choice"]["unresolved"], [b])
            self.assertEqual(
                report["export_choice"]["state"], "satisfied" if supplied else "unknown"
            )
        result["task_checksum"] = "a" * 64
        self.assertNotIn("export_choice", review([a]))
        contract = CLIMATE | {"checksum": result["task_checksum"]}
        self.assertIn("export_choice", review([a], contract=contract))
        result["config"] = {"artifacts": [a, b]}
        self.assertNotIn("export_choice", review([a], contract=contract))

    def test_transfer_failure_cannot_be_explained_by_another_container(self):
        from harness_lab.observatory.exports import absent

        prefix = "RuntimeError: Engine cp failed ('012345abcdef:/app/a' -> '/tmp/a'): "
        detail = (
            "Error response from daemon: Could not find the file /app/a in container "
        )
        for message in (
            prefix + "permission denied",
            prefix + detail + "abcdef123456",
            detail + "012345abcdef",
            prefix + detail + "012345abcdef\n" + prefix + "I/O error",
        ):
            self.assertFalse(absent("/app/a", message))
