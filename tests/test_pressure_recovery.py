"""Repeated recovery through the actual agent loop; fake backend, inert tool stub."""

import io
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from harness_lab.context.history import validate_history_archive
from harness_lab.context.recovery import FreshContext
from harness_lab.evidence.checkpoint import verify_checkpoint_evidence
from harness_lab.evidence.pressure_recovery import verify_pressure_recovery
from harness_lab.runtime.mini_bootstrap import DefaultAgent
from tests import test_context_checkpoint as checkpoint
from tests.test_context_checkpoint import call


class PressureRecoveryTests(unittest.TestCase):
    setUp = checkpoint.CheckpointTests.setUp
    read = checkpoint.CheckpointTests.read

    input_tokens_for_headroom = checkpoint.CheckpointTests.input_tokens_for_headroom

    def pressure(self, *, max_resets=2):
        policy = dict(
            trigger="context_headroom",
            headroom_tokens=8192,
            max_resets=max_resets,
            min_remaining_agent_seconds=30,
            summary_checkpoint=True,
        )
        self.limits["fresh_context"] = policy
        self.controller = FreshContext(self.root, policy, self.env, model=self.model)
        self.model.fresh_context = self.env.fresh_context = self.controller
        self.controller.start(self.env.agent_deadline, 705)

    def sequence(
        self,
        *,
        fallback=False,
        pressure_input_tokens=25000,
        finish_at=5,
        reasoning=False,
        after_checkpoint=None,
        skip_after=(),
        reject_second=False,
        edit_after_first=False,
        write_status=None,
    ):
        self.pressure(max_resets=3 if skip_after else 2)
        if reasoning:
            self.limits["reasoning_deadline"] = dict(
                decode_tokens_per_second=80,
                reasoning_fraction=0.75,
                response_reserve_seconds=15,
            )
            self.model.agent_deadline = self.env.agent_deadline
        self.limits.update(agent_wall_seconds=705, tool_call_limit=8)

        def count_tokens(payload, phase):
            if fallback:
                pressured = self.model.calls == 1 and (
                    self.controller.boundary is None or phase == "reset-before"
                )
            else:
                pressured = self.model.calls in (1, 3, 5) or phase == "reset-before"
            value = pressure_input_tokens if pressured else 100
            if self.model.calls in skip_after and (
                phase == "reset-before"
                or self.controller.last_reset_cycle != self.controller.cycles
            ):
                value = self.input_tokens_for_headroom(2559)

            path = (
                self.root
                / f"context-{self.model.calls + 1:03d}.{phase}.tokenize.response.json"
            )
            path.write_text(json.dumps({"tokens": [1] * value}))
            return value

        self.model.count_tokens = count_tokens

        def response(request, **kwargs):
            self.requests.append(json.loads(request.data))
            n = len(self.requests)
            if n == 2 and after_checkpoint is not None:
                after_checkpoint()
            if (fallback and n == 2) or n == finish_at:
                message = call(
                    "finish_attempt",
                    dict(
                        disposition="submitted",
                        summary="Ready",
                        evidence=[],
                        unverified=["Unchecked"],
                        blocker=None,
                    ),
                    f"c{n}",
                )
            elif n == 1 and write_status is not None:
                message = call(
                    "write_file", {"path": "vm.js", "content": "a" * 27588}, "c1"
                )
            elif reject_second and n in (4, 5):
                message = call("checkpoint_context", {"summary": ""}, f"c{n}")
            elif n == 2 or (n == 4 and 3 not in skip_after):
                message = call(
                    "checkpoint_context",
                    {"summary": f"Memory {n}; unfinished check."},
                    f"c{n}",
                )
            else:
                message = call("bash", {"command": "echo inert"}, f"c{n}")
            return io.BytesIO(
                json.dumps(
                    dict(
                        usage=dict(
                            prompt_tokens=self.read(f"context-{n:03d}.json")[
                                "input_tokens_after"
                            ],
                            completion_tokens=5,
                        ),
                        choices=[dict(finish_reason="tool_calls", message=message)],
                    )
                ).encode()
            )

        self.model.opener = SimpleNamespace(open=response)

        def perform(runtime, workspace, name, arguments, timeout, prefix, **options):
            self.perform_options.append(options)
            if edit_after_first and len(self.perform_options) == 2:
                (workspace / "after.txt").write_text("changed since checkpoint")
            prefix.with_suffix(".cleanup.json").write_text(
                json.dumps({"verified": True})
            )
            status = write_status if name == "write_file" else 0
            return {"ok": True, "returncode": status, "stdout": "inert"}, workspace

        agent = DefaultAgent(
            self.model,
            self.env,
            context={"context_class": "full"},
            system_template="SYSTEM",
            instance_template="TASK {{task}}",
            step_limit=8,
            wall_time_limit_seconds=10000,
            output_path=self.root / "trajectory.json",
        )
        with patch("harness_lab.runtime.coding_agent.perform_tool", side_effect=perform):
            agent.run(task="same task")
        return agent

    def test_repeated_measured_recovery_preserves_budgets_and_history(self):
        deadline = self.env.agent_deadline
        self.sequence(pressure_input_tokens=self.input_tokens_for_headroom(2560))
        self.assertEqual(self.env.agent_deadline, deadline)
        self.assertEqual(
            (self.model.calls, self.model.completion_tokens, self.env.calls), (5, 25, 5)
        )
        self.assertEqual(len(self.perform_options), 2)
        self.assertEqual(len(list(self.root.glob("fresh-context-reset-*.json"))), 2)
        for n in (1, 2):
            reset = self.read(f"fresh-context-reset-{n:03d}.json")
            self.assertEqual(
                reset["timing"]["original_agent_deadline_monotonic"], deadline
            )
            self.assertEqual(
                reset["context_pressure"]["available_completion_tokens"], 2560
            )
            self.assertGreater(
                self.read(f"fresh-context-measurement-{n:03d}.json")[
                    "rendered_tokens_reclaimed"
                ],
                0,
            )
        view = self.requests[4]["messages"]
        self.assertEqual(view[:2], self.requests[0]["messages"][:2])
        self.assertIn("Memory 4", view[2]["content"])
        self.assertNotIn("Memory 2", view[2]["content"])
        self.assertEqual(len(view), 3)
        for name in ("history", "history-002"):
            validate_history_archive(self.root / name, self.root / "tool-005")
        self.assertIn(
            "Memory 2", (self.root / "history-002" / "m0006.json").read_text()
        )
        self.assertTrue(
            all(r["tools"] == self.requests[0]["tools"] for r in self.requests)
        )
        reset_evidence = verify_pressure_recovery(
            self.root,
            self.limits,
            {"usage": self.model.serialize()["info"]["local_model"]},
        )
        self.assertEqual(len(reset_evidence["resets"]), 2)
        evidence = verify_checkpoint_evidence(self.root, self.limits)
        self.assertEqual(evidence["checkpoint_requests"], [2, 4])
        self.assertEqual(evidence["known_completion_tokens"], 25)
        receipt = self.root / "context-checkpoint-response-002.json"
        bad = json.loads(receipt.read_text())
        bad["completion_tokens"] = 0
        receipt.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            verify_checkpoint_evidence(self.root, self.limits)

    def late_checkpoint(self, seconds, *, publication_seconds=0):
        clock = [time.monotonic()]

        def spend_checkpoint_time():
            clock[0] = self.env.agent_deadline - seconds

        def publish(*args):
            archive = validate_history_archive(*args)
            clock[0] += publication_seconds
            return archive

        with (
            patch("harness_lab.context.recovery.time.monotonic", side_effect=lambda: clock[0]),
            patch("harness_lab.context.recovery.validate_history_archive", side_effect=publish),
        ):
            self.sequence(finish_at=3, after_checkpoint=spend_checkpoint_time)

    def test_saved_pressure_checkpoint_applies_at_continuation_floor(self):
        self.late_checkpoint(15)
        reset = self.read("fresh-context-reset-001.json")
        self.assertEqual(reset["reset_time_floor_seconds"], 15)
        self.assertEqual(reset["timing"]["minimum_remaining_agent_seconds"], 30)
        self.assertEqual(reset["remaining_at_notice"]["agent_seconds"], 15)
        raw = {"usage": self.model.serialize()["info"]["local_model"]}
        verify_pressure_recovery(self.root, self.limits, raw)
        del reset["reset_time_floor_seconds"]
        (self.root / "fresh-context-reset-001.json").write_text(json.dumps(reset))
        with self.assertRaisesRegex(ValueError, "Reset time floor"):
            verify_pressure_recovery(self.root, self.limits, raw)

    def test_saved_pressure_checkpoint_bypasses_below_continuation_floor(self):
        self.late_checkpoint(14.9)
        self.assertEqual(self.read("context-003.json")["reset_bypassed"], "minimum remaining time")
        self.assertEqual(
            self.read("fresh-context-bypassed-001.json")["phase"], "query_boundary"
        )
        self.assertFalse((self.root / "history").exists())

    def test_publication_can_still_cross_saved_checkpoint_floor(self):
        self.late_checkpoint(16, publication_seconds=2)
        self.assertEqual(
            self.read("fresh-context-bypassed-001.json")["phase"], "after_archive_publication"
        )
        self.assertFalse((self.root / "history").exists())
        self.assertIsNone(self.controller.boundary)

    def test_large_observation_skips_summary_but_recovers(self):
        self.sequence(
            fallback=True, pressure_input_tokens=self.input_tokens_for_headroom(2559)
        )
        self.assertEqual(self.model.calls, 2)
        reset = self.read("fresh-context-reset-001.json")
        self.assertEqual(reset["context_pressure"]["available_completion_tokens"], 2559)
        self.assertTrue(reset["summary_skipped_insufficient_headroom"])
        self.assertNotIn("prior_checkpoint", reset)
        self.assertNotIn("skipped_result", reset)
        evidence = verify_pressure_recovery(
            self.root,
            self.limits,
            {"usage": self.model.serialize()["info"]["local_model"]},
        )
        self.assertEqual(len(evidence["resets"]), 1)
        self.assertEqual(
            reset["summary_checkpoint"]["status"], "fallback_without_summary"
        )
        self.assertFalse(list(self.root.glob("context-checkpoint-request-*.json")))
        self.assertTrue((self.root / "fresh-context-measurement-001.json").exists())

    def skipped_write(self, status):
        self.limits.update(shared_evidence=True, whole_file_write=True)
        self.env.whole_file_write = True
        self.env.initial_workspace = None
        self.sequence(
            fallback=True,
            pressure_input_tokens=self.input_tokens_for_headroom(2559),
            write_status=status,
        )
        return self.read("fresh-context-reset-001.json")["resumption_digest"]

    def test_large_write_on_skipped_summary_retains_only_historical_metadata(self):
        facts = self.skipped_write(0)
        self.assertEqual(facts["file_comparison"], "unavailable")
        self.assertEqual(facts["recent_edit_calls"], [
            dict(tool="write_file", observation_id="o0001", path="vm.js", clipped=False)
        ])
        self.assertNotIn("a" * 50, self.requests[1]["messages"][2]["content"])
        self.assertIn("vm.js", self.requests[1]["messages"][2]["content"])

    def test_failed_write_is_not_reported_as_successful(self):
        self.assertNotIn("recent_edit_calls", self.skipped_write(1))

    def test_first_skip_points_at_the_archived_tool_result(self):
        self.limits["shared_evidence"] = True
        self.env.initial_workspace = self.root / "initial"
        self.env.initial_workspace.mkdir()
        self.env.workspace = self.root / "current"
        self.env.workspace.mkdir()
        self.sequence(
            fallback=True, pressure_input_tokens=self.input_tokens_for_headroom(2559)
        )
        event = self.read("fresh-context-reset-001.json")
        self.assertNotIn("prior_checkpoint", event)
        ref = event["skipped_result"]
        path = ref["message"] + ".json"
        content = self.requests[1]["messages"][2]["content"]
        self.assertIn("last tool result (o0001)", content)
        self.assertIn("/history/" + path, content)
        self.assertNotIn("using bash to read the manifest", content)
        self.assertEqual(
            self.read("history/" + path)["content"],
            self.model.history.visible_messages["o0001"],
        )
        raw = {"usage": self.model.serialize()["info"]["local_model"]}
        verify_pressure_recovery(self.root, self.limits, raw)
        for bad in (None, dict(ref, observation_id="o0002"), dict(ref, message="m0002")):
            with self.subTest(bad=bad):
                if bad is None:
                    event.pop("skipped_result")
                else:
                    event["skipped_result"] = bad
                (self.root / "fresh-context-reset-001.json").write_text(json.dumps(event))
                with self.assertRaisesRegex(ValueError, "Skipped result pointer"):
                    verify_pressure_recovery(self.root, self.limits, raw)

    def test_consecutive_skips_refer_to_last_saved_notice_in_current_archive(self):
        self.limits["shared_evidence"] = True
        self.env.initial_workspace = self.root / "initial"
        self.env.initial_workspace.mkdir()
        self.env.workspace = self.root / "current"
        self.env.workspace.mkdir()
        self.sequence(skip_after=(3, 4), edit_after_first=True)
        first = self.read("fresh-context-reset-001.json")
        self.assertNotIn("prior_checkpoint", first)
        self.assertNotIn("skipped_result", first)
        for n in (2, 3):
            event = self.read(f"fresh-context-reset-{n:03d}.json")
            ref = event["prior_checkpoint"]
            self.assertEqual(ref["reset"], 1)
            self.assertEqual(ref["later_tool_results"], n - 1)
            self.assertEqual(
                event["summary_checkpoint"]["status"], "fallback_without_summary"
            )
            path = ref["message"] + ".json"
            self.assertEqual(
                self.read(event["archive_directory"] + "/" + path), first["notice"]
            )
            text = self.requests[n + 1]["messages"][2]["content"]
            self.assertIn("/history/" + path, text)
            self.assertIn("potentially stale", text)
            latest = event["skipped_result"]
            self.assertEqual(latest["observation_id"], f"o{event['tool_calls']:04d}")
            self.assertIn("/history/" + latest["message"] + ".json", text)
            self.assertNotEqual(ref["message"], latest["message"])
            self.assertLess(
                text.index("/history/" + path), text.index("/history/manifest.json")
            )
            self.assertNotIn("Memory 2", text)
            self.assertIn("after.txt", text)
            self.assertEqual(event["resumption_digest"]["changed_files_total"], 1)
        raw = {"usage": self.model.serialize()["info"]["local_model"]}
        verify_pressure_recovery(self.root, self.limits, raw)
        event.pop("prior_checkpoint")
        path = self.root / "fresh-context-reset-003.json"
        path.write_text(json.dumps(event))
        with self.assertRaisesRegex(ValueError, "Prior checkpoint pointer"):
            verify_pressure_recovery(self.root, self.limits, raw)
        event["prior_checkpoint"] = ref
        ref["message"] = "m0001"
        path.write_text(json.dumps(event))
        with self.assertRaisesRegex(ValueError, "Prior checkpoint pointer"):
            verify_pressure_recovery(self.root, self.limits, raw)

    def test_later_summary_supersedes_first_and_archive_must_match(self):
        self.sequence(skip_after=(5,), finish_at=6)
        event = self.read("fresh-context-reset-003.json")
        ref = event["prior_checkpoint"]
        self.assertEqual(ref["reset"], 2)
        saved = self.controller.last_saved_notice
        records = self.read("history-003/manifest.json")["messages"]
        records[saved.index]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Saved checkpoint notice changed"):
            saved.reference(records)
        with self.assertRaisesRegex(ValueError, "Saved checkpoint notice changed"):
            saved.reference(records[: saved.index])

    def test_rejected_repair_preserves_pointer_without_promoting_old_memory(self):
        self.sequence(reject_second=True, finish_at=6)
        event = self.read("fresh-context-reset-002.json")
        self.assertEqual(event["prior_checkpoint"]["reset"], 1)
        self.assertIsNone(event["summary_checkpoint"]["summary_sha256"])
        self.assertFalse(event["summary_skipped_insufficient_headroom"])
        self.assertTrue(
            (self.root / "context-checkpoint-repair-request-002.json").exists()
        )
        verify_pressure_recovery(
            self.root,
            self.limits,
            {"usage": self.model.serialize()["info"]["local_model"]},
        )

    def test_reset_limit_does_not_replenish_or_loop(self):
        self.sequence(finish_at=7)
        self.assertEqual(self.model.calls, 7)
        self.assertEqual(len(list(self.root.glob("fresh-context-reset-*.json"))), 2)
        self.assertEqual(self.read("context-006.json")["input_tokens_after"], 25000)

    def test_rebuilding_pressure_request_preserves_unsent_reasoning_allocation(self):
        self.sequence(reasoning=True)
        self.assertEqual(self.model.calls, 5)
        for index in (2, 4):
            original = self.read(f"context-{index:03d}.pressure.reasoning-budget.json")
            sent = self.read(f"request-{index:03d}.reasoning-budget.json")
            self.assertEqual(original["configured_reasoning_cap"], 4096)
            self.assertEqual(sent["configured_reasoning_cap"], 256)
            self.assertEqual(
                original["agent_deadline_monotonic"], sent["agent_deadline_monotonic"]
            )
        verify_pressure_recovery(
            self.root,
            self.limits,
            {"usage": self.model.serialize()["info"]["local_model"]},
        )
