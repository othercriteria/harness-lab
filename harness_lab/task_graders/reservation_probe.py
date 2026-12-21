"""Isolated second reading of the three grant expressions. No AnTT or eval."""

import json
import re
from functools import lru_cache
from pathlib import Path


def parse(body):
    tokens = iter(re.findall(r"[a-z]+|[()]", body))

    def application(nested=False):
        parts = []
        for token in tokens:
            if token == ")":
                if not nested:
                    raise ValueError("unexpected closing parenthesis")
                break
            parts.append(application(True) if token == "(" else token)
        else:
            if nested:
                raise ValueError("unclosed application")
        if not parts:
            raise ValueError("empty application")
        while parts and isinstance(parts[0], list):
            parts = parts[0] + parts[1:]
        return parts[0] if len(parts) == 1 else parts

    return application()


def make_grant(expressions):
    clauses = [parse(expr) for expr in expressions]

    @lru_cache(maxsize=4096)
    def grant(free, want):
        def value(term):
            if isinstance(term, str):
                if term == "z":
                    return 0
                if term == "f" and free:
                    return free - 1
                if term == "q" and (not free or want):
                    return want - 1 if free else want
                raise ValueError("unbound name")
            op, *args = term
            if len(args) != (1 if op == "s" else 2):
                raise ValueError("wrong arity")
            a = value(args[0])
            if op == "s":
                return a + 1
            b = value(args[1])
            if op == "plus":
                return a + b
            if op == "minus":
                return max(0, a - b)
            if op == "grant":
                return grant(a, b)
            raise ValueError("unknown operation")

        return value(clauses[0 if not free else 1 if not want else 2])

    return grant


if __name__ == "__main__":
    grant = make_grant(json.loads(Path("/evaluation/grant.json").read_bytes()))
    maximum = 2**64 - 1
    for space in range(17):
        for used in (0, 7, maximum - space):
            cap = used + space
            for request in (*range(18), maximum):
                given = grant(cap - used, request)
                end = min(cap, used + request)
                if (given, used + given) != (end - used, end):
                    raise SystemExit(f"mismatch at {cap=} {used=} {request=}")
        for first in range(18):
            for second in range(18):
                given = grant(space, first)
                if given + grant(space - given, second) != min(space, first + second):
                    raise SystemExit(f"batch mismatch at {space=} {first=} {second=}")
    print("matched")
