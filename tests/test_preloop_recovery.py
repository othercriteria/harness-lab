"""One retained native Inkling history turn, fitted to the measured next request."""

import hashlib
import unittest
from importlib import import_module

from harness_lab.inference.preloop import (
    ContextRequestTooLarge,
    MissingHistoricalThinking,
    PreloopRecovery,
)
from harness_lab.inference.repetition import ReasoningRepetition
from harness_lab.runtime.control import DeadlineExceeded


class PreloopTests(unittest.TestCase):
    def setUp(self):
        self.lead = "Inspect café before deciding.\n\n"
        self.block = (
            "α <|message_system|> quoted <|content_invoke_tool_json|> " * 30
        ) + "\n\n"
        self.reason = self.lead + self.block * 8 + "unseen read-ahead"
        self.hit = ReasoningRepetition().feed(self.reason)
        self.receipt = "request-001.repetition.json"
        self.cut = PreloopRecovery(self.receipt, self.reason, self.hit)
        self.marker = {
            "role": "user",
            "content": "Act.",
            "extra": {"repetition_receipt": self.receipt},
        }
        self.notes = [{"role": "user", "content": "task"}, self.marker]
        self.payload = {
            "messages": [
                {"role": m["role"], "content": m["content"]} for m in self.notes
            ],
            "max_tokens": 4000,
        }
        self.report = dict(
            available_completion_tokens=4500,
            capacity_tokens=8000,
            safety_tokens=256,
            requested_completion_tokens=4000,
        )

    def test_byte_boundary_role_and_visibility(self):
        def count(p, phase, *, required_render):
            return 4100

        p, e = self.cut.fit(self.payload, self.notes, self.report, 100000, count)
        self.assertEqual(
            (e["status"], e["start_byte"], e["loop_start_byte"]),
            ("full", 0, len(self.lead.encode())),
        )
        self.assertEqual(
            e["source_prefix_sha256"],
            hashlib.sha256((self.lead + self.block).encode()).hexdigest(),
        )
        self.assertEqual(
            e["first_copy_end_byte"], len((self.lead + self.block).encode())
        )
        historical = p["messages"][1]
        self.assertEqual(set(historical), {"role", "content", "reasoning_content"})
        self.assertEqual((historical["role"], historical["content"]), ("assistant", ""))
        history = historical["reasoning_content"]
        self.assertEqual(history.count(r"\u003c|message_system|>"), 30)
        self.assertIn(self.lead, history)
        self.assertNotIn("<|", history)
        self.assertNotIn("read-ahead", history)
        self.assertEqual(p["max_tokens"], 3644)
        self.assertEqual(
            self.cut.project(self.notes), [self.notes[0], historical, self.notes[1]]
        )
        self.assertEqual(self.cut.project(self.notes[:1]), self.notes[:1])

    def test_suffix_exact_measurement_and_omission(self):
        self.report["available_completion_tokens"] = 1450
        calls = []

        def measure(p, phase, *, required_render):
            calls.append(phase)
            return 7100 if phase.endswith("full") else 6000

        p, e = self.cut.fit(self.payload, self.notes, self.report, 100000, measure)
        self.assertEqual(calls, ["preloop-full", "preloop-suffix"])
        self.assertEqual(e["status"], "suffix")
        self.assertIn(
            "earlier UTF-8 bytes omitted", p["messages"][1]["reasoning_content"]
        )
        self.assertLessEqual(e["retained_bytes"], 298)
        self.assertIn(
            "tail of the first repeated copy", p["messages"][1]["reasoning_content"]
        )

    def test_absent_marker_budget_wire_and_native_fallbacks(self):
        for exc in (MissingHistoricalThinking(), ContextRequestTooLarge(), None):

            def measure(*args, **kwargs):
                if exc:
                    raise exc
                return 8000

            p, e = self.cut.fit(self.payload, self.notes, self.report, 100000, measure)
            self.assertEqual((p, e["status"]), (self.payload, "omitted"))
        for notes, size in [(self.notes[:1], 100000), (self.notes, 80)]:
            p, e = self.cut.fit(
                self.payload, notes, self.report, size, lambda *a, **kw: self.fail()
            )
            self.assertEqual((p, e["status"]), (self.payload, "omitted"))

        def late(*a, **kw):
            raise DeadlineExceeded("outer deadline")

        with self.assertRaises(DeadlineExceeded):
            self.cut.fit(self.payload, self.notes, self.report, 100000, late)

    def test_flag_contract(self):
        p = import_module("examples.harbor-terminus.worker_profile")
        args = p.budget_arguments(
            "worker", None, None, True, True, p.INKLING_LOW_PROFILE
        )
        self.assertEqual(args, ["--worker-reasoning-loop", "--worker-preloop-recovery"])
        self.assertEqual(
            p.budget_arguments(
                "worker", None, None, True, True, p.INKLING_LOW_PROFILE, 3
            ),
            args + ["--worker-paragraph-copies", "3"],
        )
        with self.assertRaises(ValueError):
            p.budget_arguments("worker", None, None, worker_paragraph_copies=3)
        for runner, loop, model in [
            ("pi", True, p.INKLING_LOW_PROFILE),
            ("worker", False, p.INKLING_LOW_PROFILE),
            ("worker", True, p.QWEN_PROFILE),
        ]:
            with self.assertRaises(ValueError):
                p.budget_arguments(runner, None, None, loop, True, model)
