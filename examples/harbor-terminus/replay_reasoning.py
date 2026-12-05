"""Locate the first exact repetition trigger in saved Worker chat responses."""

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness_lab.inference.repetition import ReasoningRepetition

# Keep the published offline command's original default for prior receipts.
MAX_PARAGRAPHS = 12


def first_repeat(text, max_paragraphs=MAX_PARAGRAPHS, *, inline=False, min_copies=6):
    return ReasoningRepetition(
        max_paragraphs, inline=inline, min_copies=min_copies
    ).feed(text)


def inspect(path, max_paragraphs=MAX_PARAGRAPHS, *, inline=False, min_copies=6):
    choice = json.loads(path.read_bytes())["choices"][0]
    message = choice["message"]
    return {
        "response": str(path),
        "finish_reason": choice["finish_reason"],
        "eventual_tool_calls": len(message.get("tool_calls") or []),
        "trigger": first_repeat(
            message.get("reasoning_content") or "",
            max_paragraphs,
            inline=inline,
            min_copies=min_copies,
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path, nargs="+", metavar="RESPONSE")
    parser.add_argument(
        "--max-paragraphs",
        type=int,
        default=MAX_PARAGRAPHS,
        help="Maximum paragraph cycle length for retrospective replay (default 12)",
    )
    parser.add_argument(
        "--inline",
        action="store_true",
        help="Also test exact short cycles inside a line of reasoning",
    )
    parser.add_argument("--min-copies", type=int, choices=(3, 6), default=6)
    args = parser.parse_args()
    if args.max_paragraphs < 1:
        parser.error("--max-paragraphs must be positive")
    for response in args.responses:
        print(
            json.dumps(
                inspect(
                    response,
                    args.max_paragraphs,
                    inline=args.inline,
                    min_copies=args.min_copies,
                )
            )
        )
