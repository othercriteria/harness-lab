"""From the Footsteps checkout, run this file with python3 -I -S."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from experiments.efficiency_audit import decisions
from footsteps.record import new_record, read, replay


class OwedChoices(unittest.TestCase):
    def final(self, goal, events, winner):
        record = new_record(
            {"roles": ["blue"], "hands": [[]], "store": [0], "goal": goal}
        )
        record["events"] = [{"kind": "final_attempt"}, *events]
        self.assertEqual(replay(record).winner, winner)
        return list(decisions(record))

    def test_blocked(self):
        self.assertEqual(self.final([2, 0], [], "red"), [])

    def test_adjacent(self):
        events = [
            {"kind": "propose", "to": [1, 0]},
            {"kind": "move_vote", "votes": [True]},
        ]
        self.assertEqual(
            self.final([1, 0], events, "blue"),
            [(1, 1, "propose", 0, False), (2, 1, "move_vote", 0, False)],
        )

    def test_legacy(self):
        record = read(Path("examples/crossing.json"))
        single = next(
            i
            for i, event in enumerate(record["events"])
            if event["kind"] == "draw" and len(event["tiles"]) == 1
        )
        rows = list(decisions(record))
        self.assertTrue(any(row[0] == single + 1 and row[2] == "place" for row in rows))
        self.assertFalse(any(row[2] == "draw" for row in rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
