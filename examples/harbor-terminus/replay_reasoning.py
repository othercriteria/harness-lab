"""Locate the first exact repetition trigger in saved Worker chat responses."""

import argparse
import json
from collections import deque
from pathlib import Path

MAX_PARAGRAPHS = 12
MIN_COPIES = 6
MIN_BLOCK_BYTES = 256
MIN_REPEATED_BYTES = 8192


def first_repeat(text, max_paragraphs=MAX_PARAGRAPHS):
    """Return the earliest trigger observable at a complete paragraph boundary."""
    if max_paragraphs < 1:
        raise ValueError("Cycle length must be positive")
    previous = deque(maxlen=max_paragraphs)
    matched_paragraphs = [0] * (max_paragraphs + 1)
    consumed = 0
    for paragraph in text.encode().split(b"\n\n")[:-1]:
        unit = paragraph + b"\n\n"
        consumed += len(unit)
        for period in range(1, len(previous) + 1):
            if paragraph.strip() and previous[-period] == unit:
                matched_paragraphs[period] += 1
            else:
                matched_paragraphs[period] = 0
            copies = 1 + matched_paragraphs[period] // period
            if copies < MIN_COPIES:
                continue
            size = len(unit) + sum(len(previous[-i]) for i in range(1, period))
            if size >= MIN_BLOCK_BYTES and copies * size >= MIN_REPEATED_BYTES:
                return dict(
                    period_paragraphs=period,
                    copies=copies,
                    block_bytes=size,
                    reasoning_position_bytes=consumed,
                )
        previous.append(unit)
    return None


def inspect(path, max_paragraphs=MAX_PARAGRAPHS):
    choice = json.loads(path.read_bytes())["choices"][0]
    message = choice["message"]
    return {
        "response": str(path),
        "finish_reason": choice["finish_reason"],
        "eventual_tool_calls": len(message.get("tool_calls") or []),
        "trigger": first_repeat(message.get("reasoning_content") or "", max_paragraphs),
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
    args = parser.parse_args()
    if args.max_paragraphs < 1:
        parser.error("--max-paragraphs must be positive")
    for response in args.responses:
        print(json.dumps(inspect(response, args.max_paragraphs)))
