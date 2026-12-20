import unittest

from board import render


class SelectionTests(unittest.TestCase):
    def test_changed_selection(self):
        entries = [("offline", ""), ("ready", "β"), ("paused", "sync")]
        self.assertEqual(render(entries), [("diamond", "sync"), ("square", "β"), ("circle", "")])

    def test_stable_with_duplicates(self):
        entries = [("idle", "z"), ("busy", "y"), ("idle", "A"), ("idle", "z")]
        before = entries.copy()
        result = render(entries)
        self.assertEqual(entries, before)
        self.assertEqual(result, [("triangle", "y"), ("plus", "z"), ("plus", "A"), ("plus", "z")])

    def test_fresh_lists(self):
        entries = [("ready", "busy")]
        output = render(entries)
        self.assertIsNot(output, entries)
        self.assertIsNot(render(entries), output)
        self.assertIsNot(render([]), render([]))
