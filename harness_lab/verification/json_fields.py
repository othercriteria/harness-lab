"""Standalone public check for one bounded, flat JSON deliverable."""

import json
import os
import stat
import sys
from pathlib import Path

MAX_BYTES = 16_384


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate field name")
    return dict(pairs)


def text(value):
    if not isinstance(value, str) or not value.strip():
        return False
    value.encode("utf-8")
    return True


def validate(data, fields):
    if len(data) > MAX_BYTES:
        raise ValueError(f"maximum {MAX_BYTES} bytes")
    try:
        row = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"invalid JSON at line {exc.lineno}, column {exc.colno}"
        ) from exc
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("expected a shallow UTF-8 JSON object") from exc
    if not isinstance(row, dict):
        raise ValueError("expected a JSON object")
    for name, rule in fields.items():
        if name not in row:
            raise ValueError(f"missing field {name}")
        value = row[name]
        if "enum" in rule:
            if value not in rule["enum"]:
                raise ValueError(f"{name} must be one of {', '.join(rule['enum'])}")
        elif "max_chars" in rule:
            if not text(value) or len(value) > rule["max_chars"]:
                raise ValueError(
                    f"{name} must be nonblank text, maximum {rule['max_chars']} characters"
                )
        else:
            if not isinstance(value, list):
                raise ValueError(f"{name} must be an array of strings")
            if len(value) < rule["min_items"]:
                raise ValueError(
                    f"{name} has {len(value)} entries, minimum {rule['min_items']}"
                )
            if len(value) > rule["max_items"]:
                raise ValueError(
                    f"{name} has {len(value)} entries, maximum {rule['max_items']}"
                )
            if not all(map(text, value)) or len(set(value)) != len(value):
                raise ValueError(f"{name} must contain distinct nonblank strings")
            if "item_enum" in rule:
                for index, item in enumerate(value):
                    if item not in rule["item_enum"]:
                        raise ValueError(
                            f"{name}[{index}] must be one of {', '.join(rule['item_enum'])}"
                        )
    if row.keys() != fields.keys():
        raise ValueError(f"unexpected fields, use only {', '.join(fields)}")


def check(path, fields):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("expected a regular file")
            validate(stream.read(MAX_BYTES + 1), fields)
    except FileNotFoundError:
        print(f"FAIL json-fields: {path} is missing")
        return 1
    except (OSError, ValueError) as exc:
        print(f"FAIL json-fields: {path}: {exc}")
        return 1
    print(f"PASS json-fields: {path} matches the declared structure only")
    return 0


if __name__ == "__main__":
    rules = json.loads(Path(__file__).with_suffix(".json").read_bytes())
    sys.exit(check("/workspace/" + rules["path"], rules["fields"]))
