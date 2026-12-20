import unittest

from switchyard import walk


class SwitchyardTests(unittest.TestCase):
    def test_each_transition(self):
        for color, destinations in (("r", "EABAFB"), ("b", "DDFECE")):
            for start, end in zip("ABCDEF", destinations):
                with self.subTest(start=start, color=color):
                    self.assertEqual(walk(start, color), start + end)

    def test_backtrack_through_converging_arrows(self):
        self.assertEqual(walk("A", "rbuu"), "AECEA")
        self.assertEqual(walk("B", "bbuuu"), "BDEDBB")
        self.assertEqual(walk("A", "bbuuu"), "ADEDAA")

    def test_clear_and_start_again(self):
        self.assertEqual(walk("C", "rbbru|u"), "CBDEFEEE")
        self.assertEqual(walk("D", "rr||buur"), "DAEEECEEF")
        self.assertEqual(walk("B", "u"), "BB")
