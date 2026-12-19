"""Decode JSON tool arguments with unique keys and finite numbers."""

import json
import math


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("Nonfinite JSON constant")


def load_arguments(raw):
    overflow = False

    def parse_float(token):
        nonlocal overflow
        number = float(token)
        if not math.isfinite(number):
            overflow = True
        return number

    # A later syntax error or duplicate key still takes precedence. Record
    # overflow during parsing to avoid a second traversal of the decoded tree.
    value = json.loads(
        raw,
        object_pairs_hook=_object,
        parse_constant=_constant,
        parse_float=parse_float,
    )
    if overflow:
        raise ValueError("Nonfinite JSON number")
    return value
