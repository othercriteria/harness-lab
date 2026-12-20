import unittest

from board import render


class BoardTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(render([]), [])

    def test_two_states(self):
        self.assertEqual(render([("idle", "mail"), ("busy", "web")]),
                         [("triangle", "web"), ("plus", "mail")])
