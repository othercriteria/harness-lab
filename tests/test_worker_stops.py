import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.call_budget import MAX_CALLS
from harness_lab.observatory.stops import delegated_stop

LOOP, FALLBACK, LENGTH = (
    "reasoning loop interruptions exhausted retries",
    "format retries exhausted",
    "repeated reply length stops",
)


class DelegatedStopTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, payload):
        (self.root / name).write_text(
            payload if isinstance(payload, str) else json.dumps(payload)
        )

    @staticmethod
    def read(path):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return None

    def interruption(self, n):
        self.write(f"request-{n:03d}.request.json", {"max_tokens": 100})
        self.write(
            f"request-{n:03d}.repetition.json",
            {"event": "reasoning_repetition_interrupted"},
        )

    def length_response(self, n):
        self.write(f"request-{n:03d}.request.json", {"max_tokens": 100})
        self.write(
            f"request-{n:03d}.response.bin",
            {"choices": [{"finish_reason": "length"}], "usage": {}},
        )

    def repeated(self, end, retries, reader=None):
        self.write("agent-config.json", {"max_consecutive_format_errors": retries})
        summary = {
            "agent_outcome": {"exit_status": "RepeatedFormatError"},
            "usage": {"calls": end},
        }
        return delegated_stop(self.root, summary, reader or self.read)

    def test_last_window_loop_interruptions_explain_error(self):
        self.interruption(2)
        self.interruption(3)
        self.assertEqual(
            self.repeated(3, 2), {"status": "RepeatedFormatError", "reason": LOOP}
        )

    def test_missing_evidence_falls_back(self):
        self.interruption(2)
        self.write("request-003.request.json", {"max_tokens": 100})
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)

    def test_earlier_interruption_does_not_override_final_length_stops(self):
        self.interruption(2)
        self.length_response(3)
        self.length_response(4)
        self.assertEqual(self.repeated(4, 2)["reason"], LENGTH)

    def test_mixed_evidence_falls_back(self):
        self.interruption(2)
        self.length_response(3)
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)

    def test_malformed_receipt_falls_back(self):
        self.interruption(2)
        self.write("request-003.request.json", {"max_tokens": 100})
        self.write("request-003.repetition.json", "{not json")
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)

    def test_whole_stage_deadline_is_agent_deadline(self):
        summary = {
            "agent_error": {
                "type": "DeadlineExceeded",
                "message": "Whole-stage wall deadline expired",
            }
        }
        self.assertEqual(
            delegated_stop(self.root, summary, self.read),
            {"status": "DeadlineExceeded", "reason": "agent deadline reached"},
        )

    def test_unrelated_deadline_has_no_reason(self):
        summary = {
            "agent_error": {"type": "DeadlineExceeded", "message": "some other timeout"}
        }
        self.assertEqual(
            delegated_stop(self.root, summary, self.read),
            {"status": "DeadlineExceeded", "reason": None},
        )

    def test_live_summary_without_outcome_has_no_classification(self):
        self.assertIsNone(delegated_stop(self.root, {"usage": {"calls": 1}}, self.read))
        self.assertIsNone(delegated_stop(self.root, {}, self.read))

    def test_clean_submission_ignores_old_interruption_evidence(self):
        self.interruption(1)
        self.interruption(2)
        summary = {"agent_outcome": {"exit_status": "Submitted"}, "usage": {"calls": 2}}
        self.assertEqual(
            delegated_stop(self.root, summary, self.read),
            {"status": "Submitted", "reason": None},
        )

    def test_conflicting_or_stale_terminal_window_falls_back(self):
        self.interruption(2)
        self.interruption(3)
        self.write("request-004.request.json", {})
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)
        (self.root / "request-004.request.json").unlink()
        self.length_response(3)
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)

    def test_valid_boundary_windows_are_loop_interruptions(self):
        for n in range(1, 9):
            self.interruption(n)
        self.assertEqual(self.repeated(8, 8)["reason"], LOOP)
        self.interruption(MAX_CALLS - 1)
        self.interruption(MAX_CALLS)
        self.assertEqual(self.repeated(MAX_CALLS, 2)["reason"], LOOP)

    def test_different_event_receipt_falls_back(self):
        self.interruption(2)
        self.write("request-003.request.json", {"max_tokens": 100})
        self.write("request-003.repetition.json", {"event": "other_interruption"})
        self.assertEqual(self.repeated(3, 2)["reason"], FALLBACK)

    def test_invalid_limits_read_only_config(self):
        # Use a complete terminal window per case. A later request from a
        # previous case would independently force the stale-window fallback.
        # (3, 4) deliberately supplies request zero to expose retries > calls.
        parent = self.root
        for end, retries in [(3, 1), (3, 4), (9, 9), (MAX_CALLS + 1, 2)]:
            with self.subTest(end=end, retries=retries):
                self.root = parent / f"{end}-{retries}"
                self.root.mkdir()
                for n in range(end - retries + 1, end + 1):
                    self.interruption(n)
                reads = []

                def tracking_read(path):
                    reads.append(path.name)
                    return self.read(path)

                result = self.repeated(end, retries, tracking_read)
                self.assertEqual(result["reason"], FALLBACK)
                self.assertEqual(reads, ["agent-config.json"])


if __name__ == "__main__":
    unittest.main()
