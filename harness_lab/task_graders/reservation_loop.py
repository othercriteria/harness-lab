"""Rebuild the loop task from trusted declarations and bounded proof blocks."""

import re

_SIGNATURE = re.compile(
    r"(lemma|other|extra) : \(([a-rt-y](?: [a-rt-y]){0,4}) : Count\) → Same (.+)"
)
_NAMES = {
    "Count",
    "Same",
    "grant",
    "loop",
    "same",
    "lift",
    "flip",
    "chain",
    "lemma",
    "other",
    "extra",
    "certify",
}


def _expression(text):
    if not re.fullmatch(r"[a-zA-Z ()]+", text):
        raise ValueError("Use only names, spaces and parentheses in a proof term")
    for name in re.findall("[A-Za-z]+", text):
        if name not in _NAMES and not re.fullmatch("[a-z]", name):
            raise ValueError(f"Unexpected proof name {name}")


def _equations(block, *, helpers):
    """Only the checker decides coverage, binding, termination and typing."""
    seen = set()
    current = None if helpers else "certify"
    needs_clause = not helpers
    for raw in block.split(b"\n"):
        line = raw.decode()
        if not line:
            continue
        signature = _SIGNATURE.fullmatch(line) if helpers else None
        if signature:
            name, binders, result = signature.groups()
            if needs_clause or name in seen:
                raise ValueError(
                    "Each helper needs one signature followed by equations"
                )
            if len(set(binders.split())) != len(binders.split()):
                raise ValueError("Use distinct helper binders")
            _expression(result)
            seen.add(name)
            current = name
            needs_clause = True
            continue
        lhs, sep, rhs = line.partition(" = ")
        if not current or not sep or not lhs.startswith(current + " "):
            raise ValueError(
                f"Expected {current or 'a helper signature'} in proof block"
            )
        _expression(lhs)
        _expression(rhs)
        needs_clause = False
    if needs_clause:
        raise ValueError(f"Missing equations for {current}")


def reconstruct_loop(template, candidate):
    if len(candidate) > 4096 or any(len(row) > 400 for row in candidate.split(b"\n")):
        raise ValueError("Limit Lib.antt to 4096 bytes and each line to 400 bytes")
    before, rest = template.split(b"-- helpers\n")
    theorem, end = rest.split(b"-- proof")
    if end != b"\n" or not candidate.endswith(end):
        raise ValueError("Keep the final newline")
    # Show only public bytes. After a whole-file rewrite the model may no
    # longer have an accurate copy of a fixed declaration to diff against.
    prefix = []
    terms = []
    remaining = candidate
    for number, expected in enumerate(before.splitlines(keepends=True), 1):
        line, newline, remaining = remaining.partition(b"\n")
        if expected.endswith(b"= ?\n"):
            head = expected[:-2]
            term = line[len(head) :]
            if not (
                newline and line.startswith(head) and re.fullmatch(rb"[a-z ()]+", term)
            ):
                raise ValueError(
                    f"Fill the grant hole on line {number}: {expected.decode().rstrip()}"
                )
            if set(re.findall(rb"[a-z]+", term)) - {b"grant", b"s", b"z", b"f", b"q"}:
                raise ValueError(
                    f"Line {number}: use only constructors, variables and grant"
                )
            terms.append(term)
            prefix.append(head + term + newline)
        elif line + newline != expected:
            raise ValueError(
                f"Line {number} is fixed. Expected {expected[:-1].decode()!r}"
            )
        else:
            prefix.append(expected)
    if len(terms) != 3:
        raise RuntimeError("Unexpected loop fixture")
    helpers, marker, proof = remaining[:-1].partition(b"\n" + theorem)
    if not marker:
        raise ValueError("Keep the exact certify signature and preceding blank line")
    _equations(helpers, helpers=True)
    _equations(proof, helpers=False)
    return b"".join(prefix) + helpers + b"\n" + theorem + proof + end, [
        t.decode() for t in terms
    ]
