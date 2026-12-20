import unittest

from switchyard import walk


class RouteTests(unittest.TestCase):
    def test_no_moves(self):
        self.assertEqual(walk("F", ""), "F")
        self.assertEqual(walk("D", "u|u"), "DDDD")

    def test_history(self):
        self.assertEqual(walk("A", "ruub|u"), "AEAADDD")
