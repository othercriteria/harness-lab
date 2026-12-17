"""Check maintained Markdown prose for accidentally joined words and numbers."""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LITERALS = re.compile(r"`+[^`\n]+`+|\]\([^)]+\)|https?://\S+")
JOIN = re.compile(
    r"(?<![\w./-])(?:and|across|after|all|at|below|completed|from|median|of|"
    r"only|passed|reached|retained|returned|took|to|was|were|with|tested|test)"
    r"(?=\d)|(?<=\d)(?:tokens|resets|tests|trials|seconds|layers)\b|"
    r"(?<=\d)(?:ms|s|min|MiB|KiB)(?=remaining\b)",
    re.IGNORECASE,
)


def prose_lines(path):
    """Yield numbered lines outside Markdown fenced code blocks."""
    fence = ""
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if fence:
            if stripped.rstrip(fence[0]) == "" and len(stripped) >= len(fence):
                fence = ""
            continue
        opening = re.match(r"(`{3,}|~{3,})", stripped)
        if opening:
            fence = opening[1]
            continue
        yield number, line


def findings(path):
    for number, line in prose_lines(path):
        if JOIN.search(LITERALS.sub(" ", line)):
            yield f"{path.relative_to(ROOT)}:{number}: check spacing: {line.strip()}"


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    paths = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
    errors = [
        message
        for path in sorted(paths)
        if "archive" not in path.relative_to(ROOT).parts
        for message in findings(path)
    ]
    for message in errors:
        print(message, file=sys.stderr)
    sys.exit(bool(errors))
