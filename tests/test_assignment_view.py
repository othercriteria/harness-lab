import copy
import unittest

from harness_lab.evidence.assignment_view import render


def _report(**over):
    r = {
        "objective": "Repair tests",
        "disposition": "rejected",
        "dispatch_seconds": 32.4,
        "reserved_seconds": 180,
        "remaining_seconds": 0,
        "steps": [
            {
                "purpose": "review change",
                "job_id": "a" * 32,
                "state": "closed",
                "parent": None,
                "input": "b" * 64,
                "artifact": "c" * 64,
                "reserved_seconds": 180,
                "dispatch_seconds": 32.4,
                "advice": "repair",
                "review": "accepted",
                "checks": [{"name": "integration", "passed": False}],
            },
            {
                "purpose": "rerun suite",
                "job_id": "d" * 32,
                "state": "pending",
                "parent": "e" * 32,
                "input": "f" * 64,
                "artifact": None,
                "reserved_seconds": None,
                "dispatch_seconds": None,
                "advice": None,
                "review": None,
                "checks": [{"name": "unit", "passed": None}],
            },
        ],
        "integrations": [
            {
                "name": "joined suite",
                "passed": True,
                "sandbox_seconds": 1.25,
                "files": 2,
            },
        ],
    }
    r.update(over)
    return r


class RenderTests(unittest.TestCase):
    def test_closed_and_pending_steps(self):
        out = render(_report())
        self.assertIn('"Repair tests"', out)
        self.assertIn('Receiver decision  "rejected"', out)
        self.assertIn("Dispatch 32.40 s  Reserved 180.00 s  Remaining 0.00 s", out)
        self.assertIn('["closed"]', out)
        self.assertIn('["pending"]', out)
        for letter in "abcdef":
            self.assertIn('"' + letter * 12 + '"', out)
        self.assertIn('Verifier "integration"  fail', out)
        self.assertIn('Verifier "unit"  unknown', out)
        self.assertIn('Integration "joined suite"  pass  Sandbox 1.25 s  Files 2', out)

    def test_null_handling_and_omissions(self):
        closed, pending = render(_report()).split('"rerun suite"')
        self.assertNotIn("Parent", closed)
        self.assertIn('Parent "eeeeeeeeeeee"', pending)
        self.assertIn("Artifact unknown", pending)
        self.assertIn("Dispatch unknown  Reserved unknown", pending)
        self.assertIn("Receiver review  unknown", pending)
        self.assertNotIn("Local advice", pending)
        self.assertIn('Local advice  "repair"', closed)

    def test_escaping_and_single_line_strings(self):
        r = _report(objective="a\nb\x1b\u202e")
        r["steps"][0]["purpose"] = "x\ny"
        out = render(r)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\u202e", out)
        self.assertIn('"a\\nb\\u001b\\u202e"', out)
        self.assertIn('"x\\ny"', out)

    def test_no_mutation(self):
        r = _report()
        snapshot = copy.deepcopy(r)
        render(r)
        self.assertEqual(r, snapshot)


if __name__ == "__main__":
    unittest.main()
