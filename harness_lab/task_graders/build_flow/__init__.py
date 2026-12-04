"""Build-flow behavioral graders."""

import json


def json_bytes(value):
    return json.dumps(value, sort_keys=True).encode()
