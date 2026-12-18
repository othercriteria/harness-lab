import unittest

from harness_lab.verification.plan import validate_plan

PYTHON = "/bin/python3"


def plan(argv, name="check", timeout=30):
    return {"version": 1, "checks": [{"name": name, "argv": argv, "timeout": timeout}]}


class ValidatePlanTest(unittest.TestCase):
    def test_utf8_byte_limit_exact_and_over(self):
        for exe in (PYTHON, "/bin/bash"):
            with self.subTest(exe=exe):
                budget = 32768 - len(exe.encode())
                arg = "é" * (budget // 2) + "x" * (budget % 2)
                valid = plan([exe, arg])
                self.assertEqual(validate_plan(valid), valid)
                with self.assertRaises(ValueError):
                    validate_plan(plan([exe, arg + "x"]))

    def test_argument_count(self):
        for count in (1, 128):
            with self.subTest(count=count):
                validate_plan(plan([PYTHON] + ["a"] * (count - 1)))
        with self.assertRaises(ValueError):
            validate_plan(plan([]))
        with self.assertRaises(ValueError):
            validate_plan(plan([PYTHON] + ["a"] * 128))

    def test_nul_and_nonstring_args(self):
        for bad in ("a\0b", 1, None, ["x"]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_plan(plan([PYTHON, bad]))

    def test_name_lengths(self):
        for name in ("a", "n" * 100):
            with self.subTest(name=name):
                validate_plan(plan([PYTHON], name=name))
        for bad in ("", "n" * 101):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_plan(plan([PYTHON], name=bad))

    def test_timeout_bounds_and_bool(self):
        for ok in (1, 120):
            with self.subTest(ok=ok):
                validate_plan(plan([PYTHON], timeout=ok))
        for bad in (0, 121, True, False, 1.5, "30"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_plan(plan([PYTHON], timeout=bad))


if __name__ == "__main__":
    unittest.main()
