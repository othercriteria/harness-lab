import unittest

from harness_lab.verification.plan import validate_plan

PYTHON = "/bin/python3"


def entry(argv, name="check", timeout=30):
    return {"name": name, "argv": argv, "timeout": timeout}


def plan(argv, name="check", timeout=30):
    return {"version": 1, "checks": [entry(argv, name, timeout)]}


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


class ValidatePlanShapeTest(unittest.TestCase):
    def test_plan_shape_and_version(self):
        with self.assertRaises(ValueError):
            validate_plan(None)
        with self.assertRaises(ValueError):
            validate_plan({"version": 1})
        with self.assertRaises(ValueError):
            validate_plan({"version": 1, "checks": [], "extra": 1})
        for bad in (True, 1.0, "1", 2):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_plan({"version": bad, "checks": []})

    def test_check_shape(self):
        with self.assertRaises(ValueError):
            validate_plan({"version": 1, "checks": "nope"})
        check = entry([PYTHON])
        for bad in ("nope", {"name": "a", "argv": [PYTHON]}, check | {"x": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_plan({"version": 1, "checks": [bad]})

    def test_check_count_boundaries(self):
        checks = [entry([PYTHON], name=f"c{i}") for i in range(17)]
        for count in (0, 16):
            valid = {"version": 1, "checks": checks[:count]}
            self.assertEqual(validate_plan(valid), valid)
        with self.assertRaises(ValueError):
            validate_plan({"version": 1, "checks": checks})

    def test_duplicate_names(self):
        checks = [entry([exe]) for exe in (PYTHON, "/bin/bash")]
        with self.assertRaises(ValueError):
            validate_plan({"version": 1, "checks": checks})

    def test_executable_allowlist(self):
        for exe in (PYTHON, "/bin/bash"):
            with self.subTest(exe=exe):
                validate_plan(plan([exe]))
        for exe in ("/bin/sh", "/bin/python", "python3", ""):
            with self.subTest(exe=exe), self.assertRaises(ValueError):
                validate_plan(plan([exe]))


if __name__ == "__main__":
    unittest.main()
