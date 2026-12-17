"""One retained native Inkling history turn, fitted to the measured next request."""

import argparse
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

    def test_resolved_defaults_and_comparison_flags_survive_forwarding(self):
        p = import_module("examples.harbor-terminus.worker_profile")
        parser = argparse.ArgumentParser()
        p.add_budget_arguments(parser)

        def resolve(profile, flags):
            opts = parser.parse_args(flags)
            return p.loop_policy(
                "worker",
                profile,
                opts.worker_reasoning_loop,
                opts.worker_preloop_recovery,
                opts.worker_paragraph_copies,
                direct_checkpoint_repair=opts.worker_direct_checkpoint_repair,
            )

        daisy = "daisyrose-27b-q4kxl-32k-medium-b13171-mtp2"
        flag = ["--worker-direct-checkpoint-repair"]
        direct = resolve(daisy, flag)
        self.assertTrue(direct["direct_checkpoint_repair"])
        self.assertEqual(resolve(daisy, p.loop_flags(**direct)), direct)
        self.assertNotIn("direct_checkpoint_repair", resolve(daisy, []))
        with self.assertRaisesRegex(ValueError, "DaisyRose"):
            resolve(p.INKLING_PROFILE, flag)
        with self.assertRaisesRegex(ValueError, "DaisyRose"):
            p.loop_policy("pi", daisy, direct_checkpoint_repair=True)
        off = {"reasoning_loop": False, "preloop_recovery": False}
        defaults = {
            *p.ACCELERATED_INKLING,
            "inkling-iq4nl-b13171-32k-dspark-n7",
            "inkling-iq4nl-b13171-64k-dspark-n7",
            "swift-inkling-iq4nl-b13171-32k-dspark-n7",
            "swift-inkling-iq4nl-b13171-64k-dspark-n7",
        }
        self.assertCountEqual(p.RECOVERY_PROFILES, defaults)
        self.assertEqual(len(p.MODEL_PROFILES), len(set(p.MODEL_PROFILES)))
        for profile in sorted(defaults):
            for flags, expected in [
                (
                    [],
                    {
                        "reasoning_loop": True,
                        "preloop_recovery": True,
                        "paragraph_copies": 3,
                    },
                ),
                (["--no-worker-reasoning-loop"], off),
                (
                    ["--worker-paragraph-copies", "6", "--no-worker-preloop-recovery"],
                    {
                        "reasoning_loop": True,
                        "preloop_recovery": False,
                        "paragraph_copies": 6,
                    },
                ),
            ]:
                with self.subTest(profile=profile, flags=flags):
                    self.assertEqual(resolve(profile, flags), expected)
                    self.assertEqual(
                        resolve(profile, p.loop_flags(**expected)), expected
                    )
        for profile in sorted(set(p.MODEL_PROFILES) - set(p.RECOVERY_PROFILES)):
            self.assertEqual(resolve(profile, []), off)
            self.assertEqual(
                resolve(profile, ["--worker-reasoning-loop"]),
                {
                    "reasoning_loop": True,
                    "preloop_recovery": False,
                    "paragraph_copies": 6,
                },
            )
        with self.assertRaises(ValueError):
            resolve(
                p.INKLING_LOW_PROFILE,
                ["--no-worker-reasoning-loop", "--worker-paragraph-copies", "3"],
            )

    def test_nonworker_and_incompatible_recovery(self):
        p = import_module("examples.harbor-terminus.worker_profile")
        for runner in ("pi", "terminus-2", "worker-control", "warm"):
            self.assertEqual(p.loop_policy(runner, p.INKLING_LOW_PROFILE), {})
            with self.assertRaises(ValueError):
                p.loop_policy(runner, p.INKLING_LOW_PROFILE, reasoning_loop=True)
        with self.assertRaises(ValueError):
            p.loop_policy("worker", p.QWEN_PROFILE, True, True)
        with self.assertRaises(ValueError):
            p.loop_policy("worker", p.INKLING_LOW_PROFILE, False, True)
