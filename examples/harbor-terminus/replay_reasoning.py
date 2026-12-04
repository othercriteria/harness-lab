"""Locate the first exact repetition trigger in saved Worker chat responses."""

import argparse
import json
from collections import deque
from pathlib import Path

MAX_PARAGRAPHS = 12
MIN_COPIES = 6
MIN_BLOCK_BYTES = 256
MIN_REPEATED_BYTES = 8192


def first_repeat(text):
    """Return the earliest trigger observable at a complete paragraph boundary."""
    previous = deque(maxlen=MAX_PARAGRAPHS)
    matched_paragraphs = [0] * (MAX_PARAGRAPHS + 1)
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


def inspect(path):
    choice = json.loads(path.read_bytes())["choices"][0]
    message = choice["message"]
    return {
        "response": str(path),
        "finish_reason": choice["finish_reason"],
        "eventual_tool_calls": len(message.get("tool_calls") or []),
        "trigger": first_repeat(message.get("reasoning_content") or ""),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path, nargs="+", metavar="RESPONSE")
    for response in parser.parse_args().responses:
        print(json.dumps(inspect(response)))
