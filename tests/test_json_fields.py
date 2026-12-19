"""The public JSON checker reads bounded data and never decides acceptance."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from harness_lab.delegation.conditions import parse_conditions
from harness_lab.verification import json_fields

FIELDS = {
    "action": {"enum": ["read", "repair"]},
    "summary": {"max_chars": 5},
    "evidence": {"min_items": 1, "max_items": 2},
}
VALID = {"action": "read", "summary": "café!", "evidence": ["x", "y"]}


class JSONFieldsTests(unittest.TestCase):
    def test_array_choices_restrict_only_that_field(self):
        rule = {"min_items": 0, "max_items": 2, "item_enum": ["A", "b.2", "c"]}
        fields = FIELDS | {"keys": rule}

        def validate(keys):
            json_fields.validate(json.dumps(VALID | {"keys": keys}).encode(), fields)

        for keys in ([], ["b.2"], ["c", "A"]):
            validate(keys)
        for keys, error in (
            (["A", "a"], r"keys\[1\] must be one of A, b.2, c"),
            (["b.2 "], "must be one of"),
            (["A", "A"], "distinct"),
            (["A", "b.2", "c"], "maximum 2"),
            ("A", "array of strings"),
            ([[]], "nonblank"),
        ):
            with self.subTest(keys=keys), self.assertRaisesRegex(ValueError, error):
                validate(keys)

    def test_array_choices_share_scalar_identifier_and_size_limits(self):
        def declare(rule):
            return parse_conditions(
                {"json-fields": {"path": "out.json", "fields": {"keys": rule}}}
            )

        bounds = {"min_items": 0, "max_items": 1}
        for values in (
            None,
            [],
            "x",
            ["x", "x"],
            ["a/b"],
            ["x" * 81],
            [1],
            [str(i) for i in range(33)],
        ):
            for rule in ({"enum": values}, bounds | {"item_enum": values}):
                with self.subTest(rule=rule), self.assertRaises(ValueError):
                    declare(rule)
        menu = {"item_enum": ["x"]}
        for change in (
            {},
            {"max_items": 1},
            bounds | {"max_items": 2},
            bounds | {"min_items": True},
            bounds | {"enum": ["x"]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                declare(menu | change)
        rule = bounds | {"item_enum": [str(i).zfill(80) for i in range(32)]}
        declare(rule)
        with self.assertRaisesRegex(ValueError, "4096 bytes"):
            parse_conditions(
                {"json-fields": {"path": "out.json", "fields": {"a": rule, "b": rule}}}
            )

    def test_only_exact_declared_fields_and_types(self):
        def validate(row):
            json_fields.validate(json.dumps(row).encode(), FIELDS)

        validate(VALID)
        validate(VALID | {"evidence": ["one"]})
        for change, diagnostic in [
            ({"action": "run"}, "action must be one of"),
            ({"action": True}, "action must be one of"),
            ({"summary": "      "}, "nonblank text"),
            ({"summary": "123456"}, "maximum 5"),
            ({"summary": 23}, "nonblank text"),
            ({"evidence": "x"}, "array of strings"),
            ({"evidence": []}, "minimum 1"),
            ({"evidence": ["x", "y", "z"]}, "3 entries, maximum 2"),
            ({"evidence": ["x", "x"]}, "distinct nonblank"),
            ({"evidence": [" "]}, "distinct nonblank"),
            ({"evidence": [{}]}, "distinct nonblank"),
            ({"unexpected": "extra"}, "unexpected fields"),
        ]:
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, diagnostic),
            ):
                validate(VALID | change)
        for raw, diagnostic in [
            (b"{}", "missing field action"),
            (b"[]", "JSON object"),
            (b'{"action":"repair","action":"read"}', "duplicate field"),
            (b"{", "invalid JSON"),
            (b"\xff", "UTF-8"),
            (b"[" * 8000 + b"]" * 8000, "JSON object"),
            (b" " * (json_fields.MAX_BYTES + 1), "maximum 16384"),
        ]:
            with (
                self.subTest(diagnostic=diagnostic),
                self.assertRaisesRegex(ValueError, diagnostic),
            ):
                json_fields.validate(raw, FIELDS)
        json_fields.validate(
            json.dumps(VALID).encode().ljust(json_fields.MAX_BYTES), FIELDS
        )

    def test_missing_nonregular_and_changed_after_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"

            def check(expected, message):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(json_fields.check(path, FIELDS), expected)
                self.assertIn(message, output.getvalue())

            check(1, "is missing")
            path.write_text(json.dumps(VALID))
            check(0, "structure only")
            path.write_text(json.dumps(VALID | {"evidence": []}))
            check(1, "minimum 1")
            path.unlink()
            os.mkfifo(path)
            check(1, "regular file")
            path.unlink()
            path.symlink_to("another")
            check(1, "FAIL json-fields")

    def test_rule_is_bounded_data_and_frozen_on_admission(self):
        def declare(fields):
            return parse_conditions(
                {"json-fields": {"path": "report.json", "fields": fields}}
            )

        for rule in [
            None,
            {},
            {"enum": []},
            {"enum": ["x", "x"]},
            {"enum": [["x"]]},
            {"enum": ["value\nmore"]},
            {"max_chars": True},
            {"max_chars": 0},
            {"max_chars": 16385},
            {"min_items": 3, "max_items": 2},
            {"min_items": 0, "max_items": False},
            {"min_items": -1, "max_items": 2},
            {"min_items": 1, "max_items": 257},
            {"max_items": 2},
            {"command": "echo"},
            {"enum": ["x"], "max_chars": 1},
        ]:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                declare({"field": rule})
        for fields in [
            {},
            [],
            {"bad key": FIELDS["action"]},
            {str(i): FIELDS["summary"] for i in range(33)},
            {str(i): {"enum": ["x" * 80, "y" * 80]} for i in range(32)},
        ]:
            with self.assertRaises(ValueError):
                declare(fields)
        rule = {"action": {"enum": ["one"]}}
        admitted = declare(rule)
        rule["action"]["enum"].append("two")
        self.assertEqual(
            admitted.contract()["json-fields"]["fields"]["action"]["enum"], ["one"]
        )
