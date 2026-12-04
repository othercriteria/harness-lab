"""JSON equality helpers for Harness Lab."""

import json


def json_equal(actual, expected):
    """JSON equality without Python's True == 1 or 1.0 == 1 coercions."""
    try:
        return json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(
            expected, sort_keys=True, allow_nan=False
        )
    except (TypeError, ValueError):
        return False
