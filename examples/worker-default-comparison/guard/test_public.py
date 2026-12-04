import unittest
from harness_lab.observatory.guard_evidence import startup_swap_stop

class Public(unittest.TestCase):
    def test_no_report(self):
        self.assertIsNone(startup_swap_stop({}, []))
