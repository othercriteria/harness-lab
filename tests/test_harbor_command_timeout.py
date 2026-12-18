import json
import unittest

from harness_lab.tools.command_timeout import (
    command_timeouts,
    effective_timeout,
    long_command_cpu,
    with_timeout,
)


class CommandTimeoutTests(unittest.TestCase):
    def test_only_report_measured_cpu_over_long_waits(self):
        self.assertEqual(long_command_cpu({"wall_seconds": 60}), {})
        self.assertEqual(
            long_command_cpu({"wall_seconds": 4.99, "reaped_cpu_seconds": 1}), {}
        )
        for cpu in (0, 0.00123, 12.5):
            self.assertEqual(
                long_command_cpu({"wall_seconds": 5, "reaped_cpu_seconds": cpu}),
                {"reaped_cpu_seconds": round(cpu, 3)},
            )

    def test_batch_preserves_model_input_and_only_extracts_command_budgets(self):
        def call(name, args):
            return {
                "id": name,
                "function": {"name": name, "arguments": json.dumps(args)},
            }

        calls = [
            call("bash", {"command": "pwd", "timeout_seconds": 60}),
            call("run_checks", {"command": "true", "cwd": ".", "timeout_seconds": 1}),
            call("finish_attempt", {"timeout_seconds": 0}),
        ]
        normalized, limits = command_timeouts(calls, 60)
        self.assertEqual(limits, {"bash": 60, "run_checks": 1})
        self.assertEqual(
            json.loads(normalized[1]["function"]["arguments"]),
            {"cwd": ".", "command": "true"},
        )
        self.assertEqual(normalized[2], calls[2])
        self.assertIn("timeout_seconds", calls[0]["function"]["arguments"])
        for invalid in [0, 61, True, 1.5, "5", None]:
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                command_timeouts(
                    [calls[0], call("run_checks", {"timeout_seconds": invalid})], 60
                )

    def test_long_explicit_wait_respects_time_reserved_for_handoff(self):
        self.assertEqual(effective_timeout(120, 10, 120, 900, reserve=5), 120)
        self.assertEqual(effective_timeout(120, 10, 120, 69, reserve=5), 64)
        self.assertEqual(effective_timeout(None, 10, 120, 900, reserve=5), 10)

    def test_short_save_can_still_start_but_cannot_borrow_cleanup_time(self):
        def timeout(requested, default, remaining):
            return effective_timeout(
                requested, default, 120, remaining, reserve=5, handoff=8
            )

        for requested, remaining, expected in [
            (None, None, 10),
            (None, 27, 10),
            (90, 34.7, 21),
            (120, 500, 120),
            (1, 500, 1),
            (None, 15, 2),
            (None, 11.6, 1),
            (90, 6, 1),
            (1, 5.99, 0),
            (None, 0, 0),
        ]:
            with self.subTest(requested=requested, remaining=remaining):
                self.assertEqual(timeout(requested, 10, remaining), expected)
        with self.assertRaises(ValueError):
            timeout(121, 10, 0)
        with self.assertRaises(ValueError):
            effective_timeout(120, 10, 120, 6, reserve=5, handoff=-1)

    def test_bounds_and_legacy_schemas(self):
        schema = {
            "function": {"parameters": {"properties": {"command": {"type": "string"}}}}
        }
        self.assertIs(with_timeout(schema, None), schema)
        self.assertEqual(
            with_timeout(schema, 60)["function"]["parameters"]["properties"][
                "timeout_seconds"
            ]["maximum"],
            60,
        )
        self.assertNotIn(
            "timeout_seconds", schema["function"]["parameters"]["properties"]
        )
        for requested, remaining, expected in [
            (None, 100, 10),
            (60, 100, 60),
            (1, 40, 1),
            (60, 15.2, 10),
            (4, 4, 0),
        ]:
            self.assertEqual(
                effective_timeout(requested, 10, 60, remaining, reserve=5), expected
            )
