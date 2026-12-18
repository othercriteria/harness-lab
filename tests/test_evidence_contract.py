import unittest

from harness_lab.evidence.contract import bounded_text, require_fields


class BoundedTextTest(unittest.TestCase):
    def test_utf8_byte_limit(self):
        bounded_text("é" * 5, 10, "f")  # 10 bytes exactly
        with self.assertRaises(ValueError) as ctx:
            bounded_text("é" * 6, 10, "f")
        self.assertIn("12 UTF-8 bytes", str(ctx.exception))

    def test_nonempty_and_type(self):
        for bad in ("", "   ", "\n\t ", None, 1, ["x"]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    bounded_text(bad, 100, "f")

    def test_controls_and_newline_tab_allowed(self):
        bounded_text("a\nb\tc", 100, "f")
        for bad in ("a\x00b", "a\x1fb", "a\rb"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    bounded_text(bad, 100, "f")

    def test_message_does_not_reflect_text(self):
        secret = "SECRET_MARKER_123"
        with self.assertRaises(ValueError) as ctx:
            bounded_text(secret + "é" * 100, 10, "f")
        self.assertNotIn(secret, str(ctx.exception))


class RequireFieldsTest(unittest.TestCase):
    def test_object_and_exact_fields(self):
        require_fields({"a": 1, "b": 2}, ["a", "b"], "L")
        with self.assertRaises(ValueError):
            require_fields(["a", "b"], ["a", "b"], "L")
        with self.assertRaises(ValueError):
            require_fields({"a": 1}, ["a", "b"], "L")
        with self.assertRaises(ValueError):
            require_fields({"a": 1, "b": 2, "c": 3}, ["a", "b"], "L")

    def test_diagnostics_sorted_missing_and_count_only_extra(self):
        with self.assertRaises(ValueError) as ctx:
            require_fields({"private_key": 1, "other_key": 2}, ["b", "a", "c"], "L")
        msg = str(ctx.exception)
        self.assertIn("missing: a, b, c", msg)
        self.assertIn("unexpected fields: 2", msg)
        self.assertNotIn("private_key", msg)
        self.assertNotIn("other_key", msg)
        self.assertIn("Required fields: b, a, c", msg)


if __name__ == "__main__":
    unittest.main()
