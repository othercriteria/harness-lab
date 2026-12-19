"""Admit named public conditions and freeze the same checks for both sandboxes."""

import re
import shlex
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded, relative_path
from harness_lab.verification import json_fields, memo_length


def validate_enum(name, values):
    if (
        not isinstance(values, list)
        or not 1 <= len(values) <= 32
        or not all(
            isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", v)
            for v in values
        )
        or len(set(values)) != len(values)
    ):
        raise ValueError(f"Expected distinct enum identifiers for {name}")


def validate_fields(fields):
    if not isinstance(fields, dict) or not 1 <= len(fields) <= 32:
        raise ValueError("json-fields requires 1 to 32 fields")
    for name, rule in fields.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name):
            raise ValueError("Invalid JSON field name")
        if not isinstance(rule, dict):
            raise ValueError(f"Invalid rule for {name}")
        if rule.keys() == {"enum"}:
            validate_enum(name, rule["enum"])
        elif rule.keys() == {"max_chars"}:
            limit = rule["max_chars"]
            if type(limit) is not int or not 1 <= limit <= json_fields.MAX_BYTES:
                raise ValueError(f"Invalid max_chars for {name}")
        elif rule.keys() in (
            {"min_items", "max_items"},
            {"min_items", "max_items", "item_enum"},
        ):
            low, high = rule["min_items"], rule["max_items"]
            limit = 256
            if "item_enum" in rule:
                validate_enum(name, rule["item_enum"])
                limit = len(rule["item_enum"])
            if (
                type(low) is not int
                or type(high) is not int
                or not 0 <= low <= high <= limit
            ):
                raise ValueError(
                    f"Invalid array bounds for {name}, expected 0 <= min_items <= max_items <= {limit}"
                )
        else:
            raise ValueError(f"Unknown JSON field rule for {name}")
    if len(encoded(fields)) > 4096:
        raise ValueError("JSON field rules exceed 4096 bytes")


@dataclass(frozen=True)
class Condition:
    name: str
    rule: dict
    script: bytes

    @property
    def filename(self):
        return self.name.replace("-", "_") + ".py"

    def argv(self, directory):
        argv = ["/bin/python3", "-I", "-S", directory + "/" + self.filename]
        if self.name == "memo-length":
            argv.extend(
                ["/workspace/" + self.rule["path"], str(self.rule["max_words"])]
            )
        return argv

    def description(self):
        if self.name == "memo-length":
            return f"valid UTF-8 with at most {self.rule['max_words']} whitespace-separated words (Python Unicode whitespace)"
        description = (
            f"a UTF-8 JSON object of at most {json_fields.MAX_BYTES} bytes with exactly these fields: "
            + encoded(self.rule["fields"]).decode()
            + ". Use nonblank strings for max_chars, one listed string for enum, and distinct nonblank strings in arrays"
        )
        if any("item_enum" in rule for rule in self.rule["fields"].values()):
            description += ". For arrays with item_enum, use only the exact identifiers listed for that field"
        return description

    def verifier_check(self):
        return {
            "name": self.name,
            "argv": self.argv("/evaluation/public-conditions"),
            "timeout": 5,
        }


class PublicConditions:
    def __init__(self, conditions):
        if not isinstance(conditions, dict) or conditions.keys() - {
            "memo-length",
            "json-fields",
        }:
            raise ValueError("Unknown public conditions")
        self.checks = []
        for name, module in (
            ("memo-length", memo_length),
            ("json-fields", json_fields),
        ):
            if name not in conditions:
                continue
            rule = conditions[name]
            key = "max_words" if name == "memo-length" else "fields"
            if not isinstance(rule, dict) or rule.keys() != {"path", key}:
                raise ValueError(f"{name} requires path and {key}")
            relative_path(rule["path"])
            if name == "memo-length":
                if type(rule[key]) is not int or rule[key] < 0:
                    raise ValueError("max_words must be a nonnegative integer")
            else:
                validate_fields(rule[key])
            self.checks.append(
                Condition(name, deepcopy(rule), Path(module.__file__).read_bytes())
            )

    def contract(self):
        return {
            check.name: {**check.rule, "checker_sha256": digest(check.script)}
            for check in self.checks
        }

    def brief_lines(self):
        lines = ["", "## Public acceptance conditions", ""]
        for check in self.checks:
            command = shlex.join(check.argv("/conditions"))
            lines += [
                f"- {check.name}: `{check.rule['path']}` must be {check.description()}.",
                f"  Check from /workspace: `{command}`.",
                "  Use run_checks when available to record the result. The Verifier checks the submitted file again.",
            ]
        if any(check.name == "json-fields" for check in self.checks):
            lines.append(
                "Before submitting, run the JSON check on your final file and fix reported errors."
                " If a checkpoint interrupts a required write, save a continuation and finish the file after resuming."
            )
        return lines

    def install(self, task):
        for directory in (
            task / "public-conditions",
            task / "private/public-conditions",
        ):
            directory.mkdir()
            for check in self.checks:
                (directory / check.filename).write_bytes(check.script)
                if check.name == "json-fields":
                    (directory / "json_fields.json").write_bytes(encoded(check.rule))


def parse_conditions(conditions):
    result = PublicConditions(conditions)
    return result if result.checks else None
