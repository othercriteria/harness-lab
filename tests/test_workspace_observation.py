import copy
import unittest

from harness_lab.tools.menu import TOOL_OUTPUT_CHARS
from harness_lab.tools.observation import workspace_observation

MARKER = "\n[... check output middle omitted ...]\n"
REVIEW_NOTE = "\nPASS json-fields: review.json matches the declared structure only"


class WorkspaceObservationTests(unittest.TestCase):
    def test_ordinary_stdout_then_stderr(self):
        result = {"returncode": 0, "stdout": "out\n", "stderr": "err\n"}
        self.assertEqual(
            workspace_observation(result),
            {
                "returncode": 0,
                "output": "out\nerr\n",
                "truncated": False,
                "exception_info": "",
            },
        )

    def test_fallbacks_and_stop_reason(self):
        self.assertEqual(
            workspace_observation({}),
            {"returncode": -1, "output": "", "truncated": False, "exception_info": ""},
        )
        result = {"error": "boom"}
        self.assertEqual(workspace_observation(result)["exception_info"], "boom")
        result["stopped_by"] = "tool_wall_limit"
        self.assertEqual(
            workspace_observation(result)["exception_info"], "tool_wall_limit"
        )

    def test_shared_bound_and_check_window(self):
        text = "α" * TOOL_OUTPUT_CHARS
        self.assertFalse(workspace_observation({"stdout": text})["truncated"])
        result = {"returncode": 1, "stdout": text, "stderr": "last error"}
        ordinary = workspace_observation(result)
        self.assertTrue(ordinary["truncated"])
        self.assertEqual(ordinary["output"], text)
        self.assertNotIn("output_window", ordinary)

        check = workspace_observation(result, record_check=True)
        self.assertTrue(check["truncated"])
        self.assertEqual(len(check["output"]), TOOL_OUTPUT_CHARS)
        self.assertIn(MARKER, check["output"])
        self.assertTrue(check["output"].endswith("last error"))
        self.assertEqual(check["output_window"]["mode"], "head_tail")
        self.assertEqual(
            check["output_window"]["captured_characters"],
            len(text) + len(result["stderr"]),
        )

    def test_check_window_complete(self):
        out = workspace_observation(
            {"returncode": 0, "stdout": "ok\n", "stderr": "warn\n"},
            record_check=True,
        )
        self.assertEqual(out["output"], "ok\nwarn\n")
        self.assertFalse(out["truncated"])
        self.assertEqual(
            out["output_window"], {"mode": "complete_capture", "captured_characters": 8}
        )

    def test_review_note_only_on_success(self):
        ok = workspace_observation({"returncode": 0, "stdout": "done"}, review=True)
        self.assertEqual(ok["output"], "done" + REVIEW_NOTE)
        fail = workspace_observation({"returncode": 1, "stdout": "done"}, review=True)
        self.assertEqual(fail["output"], "done")

    def test_review_and_record_check_mutually_exclusive(self):
        with self.assertRaises(ValueError):
            workspace_observation({}, record_check=True, review=True)

    def test_process_cleanup(self):
        base = {
            "returncode": 0,
            "quiescence": {"verified": True, "reaped_descendants": 2},
        }
        self.assertEqual(
            workspace_observation(base)["process_cleanup"],
            {
                "reaped_descendants": 2,
                "detail": "Background processes from this command have ended.",
            },
        )
        for quiescence in (
            {"verified": False, "reaped_descendants": 2},
            {"verified": True, "reaped_descendants": 0},
            {"verified": 1, "reaped_descendants": 2},
            {},
        ):
            with self.subTest(quiescence=quiescence):
                self.assertNotIn(
                    "process_cleanup",
                    workspace_observation({"quiescence": quiescence}),
                )

    def test_cpu_wall_and_budget_metadata(self):
        # Below the CPU threshold: no wall/cpu unless a budget is present.
        out = workspace_observation(
            {"returncode": 0, "wall_seconds": 4.9999, "reaped_cpu_seconds": 1.23456}
        )
        self.assertNotIn("wall_seconds", out)
        self.assertNotIn("reaped_cpu_seconds", out)
        # At/above threshold: both rounded to 3 decimals.
        out = workspace_observation(
            {"returncode": 0, "wall_seconds": 5.0, "reaped_cpu_seconds": 1.23456}
        )
        self.assertEqual(out["wall_seconds"], 5.0)
        self.assertEqual(out["reaped_cpu_seconds"], 1.235)
        # A budget alone exposes wall_seconds (but not CPU below threshold).
        out = workspace_observation(
            {
                "returncode": 0,
                "wall_seconds": 1.23456,
                "command_budget": {"effective_seconds": 10},
            }
        )
        self.assertEqual(out["wall_seconds"], 1.235)
        self.assertEqual(out["command_budget"], {"effective_seconds": 10})
        self.assertNotIn("reaped_cpu_seconds", out)
        # Budget without wall_seconds: budget only.
        out = workspace_observation({"returncode": 0, "command_budget": {"x": 1}})
        self.assertNotIn("wall_seconds", out)
        self.assertEqual(out["command_budget"], {"x": 1})

    def test_no_mutation_and_no_caller_fields(self):
        result = {
            "returncode": 0,
            "stdout": "hi",
            "check_record": "untrusted",
            "rejected_draft": "untrusted",
            "command_recovery": "untrusted",
            "remaining_agent_seconds": 900,
            "wall_seconds": 6.0,
            "reaped_cpu_seconds": 2.0,
            "command_budget": {"effective_seconds": 10},
            "quiescence": {"verified": True, "reaped_descendants": 1},
        }
        snapshot = copy.deepcopy(result)
        out = workspace_observation(result, record_check=True)
        self.assertEqual(result, snapshot)
        for field in (
            "rejected_draft",
            "remaining_agent_seconds",
            "check_record",
            "command_recovery",
        ):
            self.assertNotIn(field, out)
