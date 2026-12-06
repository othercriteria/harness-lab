"""Freeze the optional public memo-length condition at package registration."""

import shlex
from dataclasses import dataclass
from pathlib import Path

from harness_lab.delegation.artifacts import digest, relative_path
from harness_lab.verification import memo_length


@dataclass(frozen=True)
class MemoLength:
    path: str
    max_words: int
    script: bytes

    @classmethod
    def from_conditions(cls, conditions):
        if not isinstance(conditions, dict) or conditions.keys() - {"memo-length"}:
            raise ValueError("Expected public_conditions with only memo-length")
        if not conditions:
            return None
        rule = conditions["memo-length"]
        if not isinstance(rule, dict) or set(rule) != {"path", "max_words"}:
            raise ValueError("memo-length requires path and max_words")
        maximum = rule["max_words"]
        if type(maximum) is not int or maximum < 0:
            raise ValueError("max_words must be a nonnegative integer")
        return cls(
            relative_path(rule["path"]),
            maximum,
            Path(memo_length.__file__).read_bytes(),
        )

    def contract(self):
        return {
            "memo-length": {
                "path": self.path,
                "max_words": self.max_words,
                "checker_sha256": digest(self.script),
            }
        }

    def argv(self, script):
        return [
            "/bin/python3",
            "-I",
            "-S",
            script,
            "/workspace/" + self.path,
            str(self.max_words),
        ]

    def brief_lines(self):
        command = shlex.join(self.argv("/conditions/memo_length.py"))
        return [
            "",
            "## Public acceptance conditions",
            "",
            f"- memo-length: `{self.path}` must be valid UTF-8 with at most "
            f"{self.max_words} whitespace-separated words (Python Unicode whitespace).",
            f"  Check from /workspace: `{command}`.",
            "  Use run_checks when available to record the result. The Verifier checks the submitted file again.",
        ]

    def install(self, task):
        for directory in (
            task / "public-conditions",
            task / "private/public-conditions",
        ):
            directory.mkdir()
            (directory / "memo_length.py").write_bytes(self.script)

    def verifier_check(self):
        return {
            "name": "memo-length",
            "argv": self.argv("/evaluation/public-conditions/memo_length.py"),
            "timeout": 5,
        }
